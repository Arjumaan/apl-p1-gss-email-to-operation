from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import audit, link_execution
from app.db import get_db
from app.models import AuditLog, Draft, Email
from app.routers.pipeline import require_api_key
from app.services.mail import map_email
from app.services.reply import reply_payload

router = APIRouter(
    prefix="/pipeline", tags=["automation"], dependencies=[Depends(require_api_key)]
)
Database = Annotated[Session, Depends(get_db)]


class MapEmailRequest(BaseModel):
    raw: dict[str, Any]
    mailbox: str
    attachment_names: list[str] = Field(default_factory=list)


class SendRequest(BaseModel):
    draft_id: int = Field(gt=0)
    execution_id: str | None = None


class FailureRequest(BaseModel):
    execution_id: str
    workflow_id: str = ""
    workflow_name: str = ""
    node: str = ""
    message: str
    email_id: int | None = None
    draft_id: int | None = None


@router.post("/map-email")
def normalize(body: MapEmailRequest) -> dict[str, Any]:
    return map_email(body.raw, body.mailbox, body.attachment_names).model_dump(
        mode="json", by_alias=False
    )


@router.post("/send-approved")
def approved_reply(body: SendRequest, session: Database) -> dict[str, Any]:
    email_id = session.scalar(select(Draft.email_id).where(Draft.id == body.draft_id))
    if email_id is None:
        raise HTTPException(404, "Draft not found")
    email = session.scalar(select(Email).where(Email.id == email_id).with_for_update())
    draft = session.get(Draft, body.draft_id)
    if draft.status == "sent":
        return {"send": False, "draft_id": draft.id}
    if draft.status != "approved":
        raise HTTPException(409, "Only approved drafts may be sent")
    # Persist before returning SMTP content. Even if delivery or its callback
    # times out, another workflow must never get a second permission to send.
    claim = session.scalar(
        select(AuditLog.id).where(
            AuditLog.action == "draft.delivery_claimed",
            AuditLog.target_type == "drafts",
            AuditLog.target_id == str(draft.id),
        )
    )
    if claim is not None:
        return {
            "send": False,
            "draft_id": draft.id,
            "reason": "delivery_already_claimed",
        }
    payload = reply_payload(session, draft)
    audit(
        "system",
        "draft.delivery_claimed",
        "drafts",
        str(draft.id),
        {"execution_id": body.execution_id},
        session=session,
    )
    if draft.subject != payload["subject"]:
        draft.subject = payload["subject"]
        audit(
            "system",
            "draft.subject_normalized",
            "drafts",
            str(draft.id),
            {},
            session=session,
        )
    if body.execution_id:
        link_execution(session, body.execution_id, email.id)
    session.commit()
    return {"send": True, **payload}


@router.post("/error")
def report_failure(body: FailureRequest, session: Database) -> dict[str, Any]:
    session.execute(
        select(
            func.pg_advisory_xact_lock(
                func.hashtextextended("n8n-error/" + body.execution_id, 0)
            )
        )
    )
    existing = session.scalar(
        select(AuditLog.id).where(
            AuditLog.action == "n8n.failure",
            AuditLog.target_id == body.execution_id,
            AuditLog.target_type == "n8n_execution",
        )
    )
    if existing is not None:
        return {"logged": True, "duplicate": True}
    email_id = body.email_id
    if email_id is None and body.draft_id:
        email_id = session.scalar(
            select(Draft.email_id).where(Draft.id == body.draft_id)
        )
    if email_id is None:
        link = session.scalar(
            select(AuditLog).where(
                AuditLog.target_type == "n8n_execution",
                AuditLog.target_id == body.execution_id,
                AuditLog.action == "n8n.email_linked",
            )
        )
        if link is not None:
            email_id = (link.detail or {}).get("email_id")
    if email_id is not None:
        email = session.scalar(
            select(Email).where(Email.id == email_id).with_for_update()
        )
        if email is not None and email.status != "done":
            email.status = "error"
            email.error_detail = (
                f"n8n {body.workflow_name}/{body.node}: {body.message}"[:2000]
            )
    audit(
        "system",
        "n8n.failure",
        "n8n_execution",
        body.execution_id,
        {
            **body.model_dump(),
            "email_id": email_id,
            "reported_at": datetime.now(UTC).isoformat(),
        },
        session=session,
    )
    session.commit()
    return {"logged": True, "duplicate": False, "email_id": email_id}
