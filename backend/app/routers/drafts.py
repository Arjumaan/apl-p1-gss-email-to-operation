from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from time import sleep
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.audit import audit
from app.auth import get_current_user
from app.config import settings
from app.db import get_db
from app.models import AuditLog, Draft, Email, User
from app.services.reply import reply_payload

router = APIRouter(prefix="/drafts", tags=["drafts"])
Database = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
STATUSES = {"pending", "approved", "rejected", "sent"}


class DraftView(BaseModel):
    id: int
    email_id: int | None
    subject: str | None
    body: str | None
    edited_body: str | None
    status: str | None
    approved_by: int | None
    approved_at: datetime | None
    sent_at: datetime | None
    created_at: datetime | None
    model_config = ConfigDict(from_attributes=True)


class EditDraft(BaseModel):
    edited_body: str | None
    model_config = ConfigDict(extra="forbid")


def locked_draft(session: Session, draft_id: int) -> Draft:
    email_id = session.scalar(select(Draft.email_id).where(Draft.id == draft_id))
    if email_id is None:
        raise HTTPException(404, "Draft not found")
    # Use the same lock order as pipeline callbacks.
    session.scalar(select(Email).where(Email.id == email_id).with_for_update())
    return session.scalars(
        select(Draft)
        .where(Draft.id == draft_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()


@contextmanager
def dispatch_session(draft_id: int, engine: Engine) -> Generator[Session, None, None]:
    # A connection-level lock survives approval's commit while n8n callbacks use
    # separate connections. No email or draft row lock is held during HTTP.
    with engine.connect() as connection:
        key = func.hashtextextended(f"draft-dispatch/{draft_id}", 0)
        acquired = connection.scalar(select(func.pg_try_advisory_lock(key)))
        connection.commit()
        if not acquired:
            raise HTTPException(
                409, "A send request for this draft is already in progress"
            )
        try:
            with Session(bind=connection) as session:
                yield session
        finally:
            connection.execute(select(func.pg_advisory_unlock(key)))
            connection.commit()


@router.get("", response_model=list[DraftView])
def list_drafts(
    session: Database, user: CurrentUser, status: str | None = "pending"
) -> list[DraftView]:
    if status and status not in STATUSES:
        raise HTTPException(422, "Invalid draft status")
    statement = select(Draft).order_by(Draft.id)
    if status:
        statement = statement.where(Draft.status == status)
    return [DraftView.model_validate(row) for row in session.scalars(statement)]


@router.patch("/{draft_id}", response_model=DraftView)
def edit_draft(
    draft_id: int, body: EditDraft, session: Database, user: CurrentUser
) -> DraftView:
    draft = locked_draft(session, draft_id)
    if draft.status != "pending":
        raise HTTPException(409, "Only pending drafts can be edited")
    if draft.edited_body != body.edited_body:
        draft.edited_body = body.edited_body
        audit(
            str(user.id), "draft.edited", "drafts", str(draft.id), {}, session=session
        )
    session.commit()
    return DraftView.model_validate(draft)


def dispatch(
    session: Session, draft: Draft, payload: dict[str, Any], user_id: int
) -> DraftView:
    # Approval has already committed before this network call.
    try:
        for attempt in range(3):
            try:
                response = httpx.post(
                    settings.n8n_send_webhook_url,
                    json={
                        key: payload[key]
                        for key in ("draft_id", "to", "subject", "body")
                    },
                    headers={"X-API-Key": settings.api_key},
                    timeout=10,
                )
                response.raise_for_status()
                break
            except (httpx.ConnectError, httpx.ConnectTimeout):
                # Only connection failures are safe to repeat automatically.
                # A read timeout may already have delivered the email.
                if attempt == 2:
                    raise
                sleep(0.25 * 2**attempt)
    except httpx.HTTPError as error:
        audit(
            str(user_id),
            "draft.send_failed",
            "drafts",
            str(draft.id),
            {"error": type(error).__name__},
            session=session,
        )
        session.commit()
        raise HTTPException(
            502,
            "n8n send request failed or timed out. The draft remains approved unless delivery completed. Check delivery status before using retry-send.",
        ) from error
    session.refresh(draft)
    return DraftView.model_validate(draft)


def approve_or_retry(
    draft_id: int,
    request_session: Session,
    user: User,
    retry: bool,
) -> DraftView:
    user_id = user.id
    # Release the authentication read transaction before pinning a dispatch connection.
    request_session.rollback()
    with dispatch_session(draft_id, request_session.get_bind()) as session:
        draft = locked_draft(session, draft_id)
        if not retry and draft.status in {"approved", "sent"}:
            return DraftView.model_validate(draft)
        expected = "approved" if retry else "pending"
        if draft.status != expected:
            raise HTTPException(
                409,
                f"Only {expected} drafts can be {'retried' if retry else 'approved'}",
            )
        if (
            retry
            and session.scalar(
                select(AuditLog.id).where(
                    AuditLog.action == "draft.delivery_claimed",
                    AuditLog.target_type == "drafts",
                    AuditLog.target_id == str(draft.id),
                )
            )
            is not None
        ):
            raise HTTPException(
                409,
                "Delivery was already claimed. Inspect the recipient inbox and n8n execution; automatic resend is blocked to prevent duplicates.",
            )
        payload = reply_payload(session, draft)
        draft.subject = payload["subject"]
        if not retry:
            draft.status = "approved"
            draft.approved_by = user_id
            draft.approved_at = datetime.now(UTC)
        audit(
            str(user_id),
            "draft.retry_send" if retry else "draft.approved",
            "drafts",
            str(draft.id),
            {"subject": draft.subject},
            session=session,
        )
        session.commit()
        return dispatch(session, draft, payload, user_id)


@router.post("/{draft_id}/approve", response_model=DraftView)
def approve(draft_id: int, session: Database, user: CurrentUser) -> DraftView:
    return approve_or_retry(draft_id, session, user, retry=False)


@router.post("/{draft_id}/retry-send", response_model=DraftView)
def retry_send(draft_id: int, session: Database, user: CurrentUser) -> DraftView:
    return approve_or_retry(draft_id, session, user, retry=True)


@router.post("/{draft_id}/reject", response_model=DraftView)
def reject(draft_id: int, session: Database, user: CurrentUser) -> DraftView:
    draft = locked_draft(session, draft_id)
    if draft.status == "rejected":
        return DraftView.model_validate(draft)
    if draft.status != "pending":
        raise HTTPException(409, "Only pending drafts can be rejected")
    draft.status = "rejected"
    audit(str(user.id), "draft.rejected", "drafts", str(draft.id), {}, session=session)
    session.commit()
    return DraftView.model_validate(draft)
