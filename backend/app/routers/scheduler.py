from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import audit
from app.config import settings
from app.db import get_db
from app.models import Classification, Followup, SlaRule, Task, User
from app.routers.pipeline import require_api_key

router = APIRouter(
    prefix="/scheduler", tags=["scheduler"], dependencies=[Depends(require_api_key)]
)


@router.post("/tick")
def tick(session: Annotated[Session, Depends(get_db)]) -> dict[str, int]:
    session.execute(select(func.pg_advisory_xact_lock(17354003)))
    now = datetime.now(UTC)
    escalated = 0
    followups_created = 0
    tasks = session.scalars(
        select(Task)
        .where(
            Task.status != "done",
            Task.escalated.is_(False),
            Task.due_at <= now,
        )
        .with_for_update()
    ).all()
    for task in tasks:
        classification = session.scalar(
            select(Classification).where(Classification.email_id == task.email_id)
        )
        if classification is None:
            continue
        category = classification.corrected_category or classification.category
        priority = "high" if task.priority == "high" else "normal"
        rule = session.get(SlaRule, (category, priority))
        if rule is None or rule.escalate_after_minutes is None:
            continue
        if now < task.due_at + timedelta(
            minutes=rule.escalate_after_minutes / settings.demo_time_scale
        ):
            continue
        task.escalated = True
        escalated += 1
        audit(
            "system", "scheduler.escalated", "tasks", str(task.id), {}, session=session
        )
    followups = session.scalars(
        select(Followup)
        .where(
            Followup.status == "scheduled",
            Followup.due_at <= now,
        )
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
        task = Task(
            job_id=followup.job_id,
            department="SALES",
            title=f"Quotation follow-up {followup.step}",
            priority="high" if followup.step == 3 else "normal",
            owner_user_id=manager,
            due_at=followup.due_at,
            escalated=followup.step == 3,
        )
        session.add(task)
        session.flush()
        followup.status = "task_created"
        followups_created += 1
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
    session.commit()
    return {"escalated": escalated, "followups_created": followups_created}
