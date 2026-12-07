from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.config import settings
from app.models import SlaRule


def due_at(
    session: Session, category: str, urgency: str, received_at: datetime | None
) -> datetime:
    # Low urgency uses the normal SLA until separate low-priority rules exist.
    priority = "high" if urgency == "high" else "normal"
    rule = session.get(SlaRule, (category, priority))
    if rule is None or rule.due_minutes is None:
        raise ValueError(f"Missing SLA rule for {category}/{priority}")
    return (received_at or datetime.now(UTC)) + timedelta(
        minutes=rule.due_minutes / settings.demo_time_scale,
    )
