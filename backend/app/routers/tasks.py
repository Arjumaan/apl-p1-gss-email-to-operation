from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.audit import audit
from app.dashboard_schemas import TaskView
from app.models import Task, User
from app.routers.drafts import CurrentUser, Database
from app.services.dashboard import task_list, task_view
from app.services.routing import DEPARTMENTS

router = APIRouter(prefix="/tasks", tags=["tasks"])


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["open", "in_progress", "done"] | None = None
    owner_user_id: int | None = None


@router.get("", response_model=list[TaskView])
def list_tasks(
    session: Database,
    user: CurrentUser,
    department: str | None = None,
    status: Literal["open", "in_progress", "done"] | None = None,
    overdue: bool = False,
) -> list[TaskView]:
    query = select(Task).order_by(Task.due_at.asc().nullslast(), Task.id)
    if department:
        if department not in DEPARTMENTS.values():
            raise HTTPException(422, "Unknown department")
        query = query.where(Task.department == department)
    if status:
        query = query.where(Task.status == status)
    if overdue:
        query = query.where(Task.status != "done", Task.due_at < datetime.now(UTC))
    return task_list(session, query)


@router.patch("/{task_id}", response_model=TaskView)
def update_task(
    task_id: int, body: TaskUpdate, session: Database, user: CurrentUser
) -> TaskView:
    task = session.scalar(select(Task).where(Task.id == task_id).with_for_update())
    if task is None:
        raise HTTPException(404, "Task not found")
    changes = body.model_dump(exclude_unset=True)
    if "status" in changes and body.status is None:
        raise HTTPException(422, "Task status cannot be null")
    if body.owner_user_id is not None and session.get(User, body.owner_user_id) is None:
        raise HTTPException(422, "Owner user not found")
    changed = {}
    for key, value in changes.items():
        if getattr(task, key) != value:
            changed[key] = value
            setattr(task, key, value)
    if "status" in changed:
        task.completed_at = datetime.now(UTC) if body.status == "done" else None
    if changed:
        audit(
            str(user.id),
            "task.updated",
            "tasks",
            str(task.id),
            changed,
            session=session,
        )
    session.commit()
    return task_view(session, task)
