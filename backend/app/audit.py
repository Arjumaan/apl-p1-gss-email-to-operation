from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import AuditLog


def audit(
    actor: str,
    action: str,
    target_type: str,
    target_id: str,
    detail: dict[str, Any],
    *,
    session: Session | None = None,
) -> None:
    entry = AuditLog(
        actor=str(actor),
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        detail=detail,
    )
    if session is not None:
        session.add(entry)
        return
    with SessionLocal.begin() as transaction:
        transaction.add(entry)


def link_execution(session: Session, execution_id: str, email_id: int) -> None:
    existing = session.scalar(
        select(AuditLog.id).where(
            AuditLog.action == "n8n.email_linked",
            AuditLog.target_id == execution_id,
            AuditLog.target_type == "n8n_execution",
        )
    )
    if existing is None:
        audit(
            "system",
            "n8n.email_linked",
            "n8n_execution",
            execution_id,
            {"email_id": email_id},
            session=session,
        )
