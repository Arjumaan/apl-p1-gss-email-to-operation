from typing import Any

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
