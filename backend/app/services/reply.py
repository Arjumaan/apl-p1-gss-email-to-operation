import re
from email.utils import parseaddr
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Draft, Email, Job, Mailbox


def reply_subject(original_subject: str | None, reference: str) -> str:
    original = re.sub(r"[\r\n]+", " ", original_subject or "").strip()
    original = re.sub(r"^(?:re:\s*)+", "", original, flags=re.IGNORECASE).strip()
    subject = f"Re: {original}".rstrip()
    if reference.casefold() not in original.casefold():
        subject += f" [{reference}]"
    return subject


def reply_payload(session: Session, draft: Draft) -> dict[str, Any]:
    email = session.get(Email, draft.email_id)
    if email is None:
        raise HTTPException(409, "Draft has no original email")
    job = session.get(Job, email.job_id) if email.job_id is not None else None
    mailbox = (
        session.get(Mailbox, email.mailbox_id) if email.mailbox_id is not None else None
    )
    recipient = parseaddr(email.from_addr or "")[1]
    if job is None or not job.reference_no:
        raise HTTPException(409, "Draft has no job reference")
    if mailbox is None or not mailbox.active or not recipient:
        raise HTTPException(409, "Draft has no valid sender mailbox or recipient")
    body = draft.edited_body or draft.body
    if not body:
        raise HTTPException(409, "Draft has no reply body")
    return {
        "draft_id": draft.id,
        "from": mailbox.address,
        "to": recipient,
        "subject": reply_subject(email.subject, job.reference_no),
        "body": body,
    }
