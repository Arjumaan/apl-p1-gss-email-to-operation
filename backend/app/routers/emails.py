from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select

from app.dashboard_schemas import EmailDetail, EmailView
from app.models import Classification, Email
from app.routers.drafts import CurrentUser, Database
from app.routers.pipeline import Client, execute
from app.schemas import Category
from app.services.correction import resume, save_correction
from app.services.dashboard import email_detail, email_view

router = APIRouter(prefix="/emails", tags=["emails"])


class CategoryCorrection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Category


@router.get("", response_model=list[EmailView])
def list_emails(
    session: Database,
    user: CurrentUser,
    status: str | None = None,
    category: Category | None = None,
    mailbox_id: int | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
) -> list[EmailView]:
    if status and status not in {
        "new",
        "understood",
        "routed",
        "drafted",
        "needs_review",
        "done",
        "error",
    }:
        raise HTTPException(422, "Unknown email status")
    query = select(Email).outerjoin(Classification, Classification.email_id == Email.id)
    if status:
        query = query.where(Email.status == status)
    if category:
        query = query.where(
            func.coalesce(Classification.corrected_category, Classification.category)
            == category
        )
    if mailbox_id:
        query = query.where(Email.mailbox_id == mailbox_id)
    return [
        email_view(session, email)
        for email in session.scalars(query.order_by(Email.id.desc()).limit(limit))
    ]


@router.get("/{email_id}", response_model=EmailDetail)
def get_email(email_id: int, session: Database, user: CurrentUser) -> EmailDetail:
    email = session.get(Email, email_id)
    if email is None:
        raise HTTPException(404, "Email not found")
    return email_detail(session, email)


@router.patch("/{email_id}/category", response_model=EmailDetail)
def correct_category(
    email_id: int,
    body: CategoryCorrection,
    session: Database,
    user: CurrentUser,
    client: Client,
) -> EmailDetail | JSONResponse:
    actor = str(user.id)

    def operation(email: Email) -> dict[str, int]:
        if save_correction(session, email, body.category, actor):
            resume(session, email, client)
        return {"email_id": email.id}

    result = execute(session, email_id, "human_resume", operation)
    if isinstance(result, JSONResponse):
        return result
    email = session.get(Email, email_id)
    return email_detail(session, email)
