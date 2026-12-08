from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import audit
from app.config import settings
from app.models import Classification, Draft, Email, Followup, Job, SlaRule, Task, User

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


def due_at(
    session: Session,
    category: str,
    urgency: str,
    received_at: datetime | None,
    *,
    now: Clock = utc_now,
) -> datetime:
    # Low urgency uses the normal SLA until separate low-priority rules exist.
    priority = "high" if urgency == "high" else "normal"
    rule = session.get(SlaRule, (category, priority))
    if rule is None or rule.due_minutes is None:
        raise ValueError(f"Missing SLA rule for {category}/{priority}")
    return (received_at or now()) + timedelta(
        minutes=rule.due_minutes / settings.demo_time_scale,
    )


def cancel_followups_for_reply(session: Session, job: Job) -> int:
    """The caller holds the job row lock, serializing replies and follow-up creation."""
    pending = session.scalars(
        select(Followup)
        .where(
            Followup.job_id == job.id,
            Followup.status == "scheduled",
        )
        .order_by(Followup.step)
        .with_for_update()
    ).all()
    if not pending:
        return 0
    sent = session.execute(
        select(Email.id, Draft.sent_at)
        .join(
            Draft,
            Draft.email_id == Email.id,
        )
        .where(
            Email.job_id == job.id,
            Draft.status == "sent",
            Draft.sent_at.is_not(None),
        )
        .order_by(Draft.sent_at, Draft.id)
        .limit(1)
    ).first()
    if sent is not None:
        origin_id, anchor = sent
    else:
        # Legacy/demo rows may predate a recorded sent draft.
        origin = session.scalar(
            select(Email).where(Email.job_id == job.id).order_by(Email.id).limit(1)
        )
        if origin is None:
            return 0
        origin_id, anchor = origin.id, origin.received_at or origin.created_at
    reply_query = select(Email.id).where(Email.job_id == job.id, Email.id > origin_id)
    if anchor is not None:
        reply_query = reply_query.where(
            func.coalesce(Email.received_at, Email.created_at) > anchor
        )
    reply_id = session.scalar(reply_query.order_by(Email.id).limit(1))
    if reply_id is None:
        return 0
    for followup in pending:
        followup.status = "cancelled"
        audit(
            "system",
            "scheduler.followup_cancelled",
            "followups",
            str(followup.id),
            {"job_id": job.id, "reply_email_id": reply_id},
            session=session,
        )
    return len(pending)


def escalate_tasks(session: Session, current: datetime) -> int:
    tasks = session.scalars(
        select(Task)
        .where(
            Task.status.in_(("open", "in_progress")),
            Task.escalated.is_not(True),
            Task.due_at <= current,
        )
        .order_by(Task.id)
        .with_for_update()
    ).all()
    escalated = 0
    for task in tasks:
        classification = (
            session.scalar(
                select(Classification).where(
                    Classification.email_id == task.email_id,
                )
            )
            if task.email_id is not None
            else None
        )
        job = session.get(Job, task.job_id) if task.job_id is not None else None
        category = (
            (classification.corrected_category or classification.category)
            if classification
            else None
        )
        category = category or (job.type if job is not None else None)
        if category is None:
            continue
        priority = "high" if task.priority == "high" else "normal"
        rule = session.get(SlaRule, (category, priority))
        if rule is None or rule.escalate_after_minutes is None:
            continue
        escalation_at = task.due_at + timedelta(
            minutes=rule.escalate_after_minutes / settings.demo_time_scale,
        )
        if current < escalation_at:
            continue
        previous_priority = task.priority
        task.escalated = True
        task.priority = "high"
        escalated += 1
        audit(
            "system",
            "scheduler.escalated",
            "tasks",
            str(task.id),
            {
                "previous_priority": previous_priority,
                "priority": "high",
                "escalation_at": escalation_at.isoformat(),
            },
            session=session,
        )
    return escalated


def create_followups(session: Session, current: datetime) -> int:
    job_ids = session.scalars(
        select(Followup.job_id)
        .where(
            Followup.status == "scheduled",
            Followup.job_id.is_not(None),
        )
        .distinct()
        .order_by(Followup.job_id)
    ).all()
    created = 0
    for job_id in job_ids:
        # Match reference and mark-sent lock ordering before inspecting replies.
        job = session.scalar(select(Job).where(Job.id == job_id).with_for_update())
        if cancel_followups_for_reply(session, job):
            continue
        followups = session.scalars(
            select(Followup)
            .where(
                Followup.job_id == job.id,
                Followup.status == "scheduled",
                Followup.due_at <= current,
            )
            .order_by(Followup.step)
            .with_for_update()
        ).all()
        for followup in followups:
            manager = None
            if followup.step == 3:
                manager = session.scalar(
                    select(User.id)
                    .where(
                        User.role == "manager",
                        User.department == "SALES",
                    )
                    .order_by(User.id)
                    .limit(1)
                )
                if manager is None:
                    # Keep it scheduled until a sales manager can own the task.
                    continue
            task = Task(
                job_id=job.id,
                department="SALES",
                title=f"Follow up on quotation {job.reference_no} (step {followup.step})",
                priority="high" if followup.step == 3 else "normal",
                owner_user_id=manager,
                due_at=followup.due_at,
                escalated=followup.step == 3,
            )
            session.add(task)
            session.flush()
            followup.status = "task_created"
            created += 1
            audit(
                "system",
                "scheduler.followup_task",
                "tasks",
                str(task.id),
                {"followup_id": followup.id, "step": followup.step},
                session=session,
            )
            audit(
                "system",
                "scheduler.followup_created",
                "followups",
                str(followup.id),
                {"task_id": task.id},
                session=session,
            )
    return created


def process_tick(session: Session, *, now: Clock = utc_now) -> dict[str, int]:
    session.execute(select(func.pg_advisory_xact_lock(17354003)))
    current = now()
    return {
        "escalated": escalate_tasks(session, current),
        "followups_created": create_followups(session, current),
    }
