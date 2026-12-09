from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select

from app.dashboard_schemas import Overview
from app.models import Department, Draft, Email, Task
from app.routers.drafts import CurrentUser, Database
from app.services.dashboard import task_list

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/overview", response_model=Overview)
def overview(session: Database, user: CurrentUser) -> Overview:
    if user.role not in {"manager", "admin"}:
        raise HTTPException(403, "Manager or admin access required")
    now = datetime.now(UTC)
    active = Task.status.in_(["open", "in_progress"])
    overdue = select(Task).where(active, Task.due_at < now).order_by(Task.due_at)
    counts = dict(
        session.execute(
            select(Task.department, func.count())
            .where(active)
            .group_by(Task.department)
        ).all()
    )
    average = session.scalar(
        select(
            func.avg(
                func.extract(
                    "epoch",
                    Draft.sent_at - func.coalesce(Email.received_at, Email.created_at),
                )
                / 60
            )
        )
        .join(Email, Email.id == Draft.email_id)
        .where(Draft.status == "sent", Draft.sent_at.is_not(None))
    )
    return Overview(
        emails_processed=session.scalar(
            select(func.count())
            .select_from(Email)
            .where(Email.status.in_(["understood", "routed", "drafted", "done"]))
        )
        or 0,
        pending=session.scalar(select(func.count()).select_from(Task).where(active))
        or 0,
        overdue=session.scalar(
            select(func.count()).select_from(Task).where(active, Task.due_at < now)
        )
        or 0,
        needs_review=session.scalar(
            select(func.count())
            .select_from(Email)
            .where(Email.status == "needs_review")
        )
        or 0,
        average_response_minutes=round(float(average), 1)
        if average is not None
        else None,
        by_department={
            code: counts.get(code, 0)
            for code in session.scalars(
                select(Department.code).order_by(Department.code)
            )
        },
        overdue_tasks=task_list(session, overdue),
    )
