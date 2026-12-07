"""Insert synthetic demo data in one idempotent transaction."""

from app.audit import audit
from app.auth import hash_password
from app.db import SessionLocal
from app.models import Department, Mailbox, SlaRule, User
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

DEMO_PASSWORD = "GssDemo123!"


def seed() -> None:
    with SessionLocal.begin() as session:
        session.execute(text("SELECT pg_advisory_xact_lock(17354001)"))
        for code, name in [
            ("SALES", "Sales"),
            ("OPS", "Operations"),
            ("DOCS", "Documentation"),
            ("FIN", "Finance"),
            ("CUS", "Customs"),
            ("EXC", "Exceptions"),
            ("INFO", "Information"),
        ]:
            result = session.execute(
                insert(Department)
                .values(code=code, name=name)
                .on_conflict_do_nothing()
                .returning(Department.code)
            )
            if result.scalar_one_or_none():
                audit(
                    "system", "seed.created", "departments", code, {}, session=session
                )
        for local, dept in [("sales", "SALES"), ("ops", "OPS"), ("docs", "DOCS")]:
            address = f"{local}@gss.test"
            result = session.execute(
                insert(Mailbox)
                .values(
                    address=address,
                    display_name=dept,
                    imap_host="greenmail",
                    imap_port=3143,
                    smtp_host="greenmail",
                    smtp_port=3025,
                    username=address,
                    department_hint=dept,
                )
                .on_conflict_do_nothing()
                .returning(Mailbox.id)
            )
            mailbox_id = result.scalar_one_or_none()
            if mailbox_id is not None:
                audit(
                    "system",
                    "seed.created",
                    "mailboxes",
                    str(mailbox_id),
                    {},
                    session=session,
                )
        for local, role, dept in [
            ("sales.staff", "staff", "SALES"),
            ("docs.staff", "staff", "DOCS"),
            ("ops.manager", "manager", "OPS"),
            ("sales.manager", "manager", "SALES"),
            ("admin", "admin", None),
            ("backup.admin", "admin", None),
        ]:
            email = f"{local}@gss.test"
            if session.scalar(select(User.id).where(User.email == email)) is None:
                user = User(
                    name=local.replace(".", " ").title(),
                    email=email,
                    role=role,
                    department=dept,
                    password_hash=hash_password(DEMO_PASSWORD),
                )
                session.add(user)
                session.flush()
                audit(
                    "system", "seed.created", "users", str(user.id), {}, session=session
                )
        rules = {
            "quotation": ((120, 30), (60, 15)),
            "operations": ((240, 60), (120, 30)),
            "documentation": ((240, 60), (90, 30)),
            "finance": ((480, 120), (240, 60)),
            "customs": ((240, 60), (120, 30)),
            "exception": ((60, 15), (30, 10)),
        }
        for category, values in rules.items():
            for priority, (due, escalation) in zip(("normal", "high"), values):
                result = session.execute(
                    insert(SlaRule)
                    .values(
                        category=category,
                        priority=priority,
                        due_minutes=due,
                        escalate_after_minutes=escalation,
                    )
                    .on_conflict_do_nothing()
                    .returning(SlaRule.category)
                )
                if result.scalar_one_or_none():
                    audit(
                        "system",
                        "seed.created",
                        "sla_rules",
                        f"{category}/{priority}",
                        {},
                        session=session,
                    )
    print("Seed complete: 7 departments, 3 mailboxes, 6 users, 12 SLA rules.")


if __name__ == "__main__":
    seed()
