from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.audit import audit
from app.config import settings
from app.dashboard_schemas import BranchFeed, BranchTask
from app.models import Task
from app.routers.drafts import CurrentUser, Database
from app.services.dashboard import task_list
from app.services.routing import DEPARTMENTS

router = APIRouter(prefix="/branch-screen", tags=["branch-screen"])


class DisplayTokenRequest(BaseModel):
    department: str | None = None
    hours: int = Field(default=24, ge=1, le=168)


class DisplayToken(BaseModel):
    token: str
    expires_at: datetime
    department: str | None


@router.post("/token", response_model=DisplayToken)
def issue_token(
    body: DisplayTokenRequest, session: Database, user: CurrentUser, response: Response
) -> DisplayToken:
    if user.role not in {"manager", "admin"}:
        raise HTTPException(403, "Manager or admin access required")
    if body.department is not None and body.department not in DEPARTMENTS.values():
        raise HTTPException(422, "Unknown department")
    now = datetime.now(UTC)
    expires = now + timedelta(hours=body.hours)
    token = jwt.encode(
        {
            "sub": "branch-display",
            "scope": "branch:read",
            "department": body.department,
            "iat": now,
            "exp": expires,
        },
        settings.jwt_secret,
        algorithm="HS256",
    )
    audit(
        str(user.id),
        "branch.token_issued",
        "branch_screen",
        body.department or "all",
        {"expires_at": expires.isoformat()},
        session=session,
    )
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return DisplayToken(token=token, expires_at=expires, department=body.department)


@router.get("", response_model=BranchFeed)
def feed(
    session: Database, response: Response, token: Annotated[str, Query(min_length=1)]
) -> BranchFeed:
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            options={"require": ["sub", "scope", "iat", "exp"]},
        )
        if (
            claims["scope"] != "branch:read"
            or claims["sub"] != "branch-display"
            or "department" not in claims
        ):
            raise jwt.InvalidTokenError()
        department = claims["department"]
        if department is not None and department not in DEPARTMENTS.values():
            raise jwt.InvalidTokenError()
    except (jwt.InvalidTokenError, TypeError):
        raise HTTPException(401, "Invalid or expired Branch Screen token") from None
    now = datetime.now(UTC)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    query = (
        select(Task)
        .where(
            Task.status.in_(["open", "in_progress"])
            | ((Task.status == "done") & (Task.completed_at >= today))
        )
        .order_by(Task.due_at.asc().nullslast(), Task.id)
    )
    if department:
        query = query.where(Task.department == department)
    groups: dict[str, list[BranchTask]] = {
        "urgent": [],
        "pending": [],
        "completed_today": [],
    }
    for task in task_list(session, query):
        key = (
            "completed_today"
            if task.status == "done"
            else (
                "urgent"
                if task.priority == "high"
                or task.escalated
                or (task.due_at and task.due_at < now)
                else "pending"
            )
        )
        groups[key].append(
            BranchTask(**task.model_dump(include=set(BranchTask.model_fields)))
        )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return BranchFeed(as_of=now, department=department, **groups)
