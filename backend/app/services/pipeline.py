from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.audit import audit
from app.config import settings
from app.models import Classification, Draft, Email, Followup, Job, Mailbox, Task
from app.schemas import (
    Category,
    ClassificationResult,
    DraftResult,
    IngestRequest,
    QuotationFields,
)
from app.services.classify import classify
from app.services.draft import draft
from app.services.extract import extract
from app.services.llm import LLMClient
from app.services.reference import next_reference
from app.services.reply import reply_subject
from app.services.routing import DEPARTMENTS, DRAFT_CATEGORIES
from app.services.rules import apply_rules, find_reference, thread_message_ids
from app.services.sla import Clock, cancel_followups_for_reply, due_at, utc_now


def record(session: Session, email: Email, step: str, detail: dict[str, Any]) -> None:
    audit(
        "system/ai" if step in {"understand", "draft"} else "system",
        f"pipeline.{step}",
        "emails",
        str(email.id),
        detail,
        session=session,
    )


def transition(email: Email, status: str) -> None:
    email.status = status
    email.error_detail = None


def ingest(session: Session, body: IngestRequest) -> dict[str, Any]:
    # Serialize identical messages before looking up a mailbox or inserting anything.
    session.execute(
        select(
            func.pg_advisory_xact_lock(
                func.hashtextextended(body.message_id, 0),
            )
        )
    )
    existing = session.scalar(select(Email).where(Email.message_id == body.message_id))
    if existing is not None:
        return {"email_id": existing.id, "duplicate": True}
    mailbox = session.scalar(
        select(Mailbox).where(
            Mailbox.address == body.mailbox_address,
            Mailbox.active.is_(True),
        )
    )
    if mailbox is None:
        raise HTTPException(404, "Unknown or inactive mailbox")
    email = Email(
        mailbox_id=mailbox.id,
        message_id=body.message_id,
        from_addr=body.from_addr,
        from_name=body.from_name,
        to_addrs=", ".join(body.to_addrs)
        if isinstance(body.to_addrs, list)
        else body.to_addrs,
        subject=body.subject,
        body_text=body.body_text,
        in_reply_to=body.in_reply_to,
        references_header=body.references_header,
        received_at=body.received_at,
        attachment_names=body.attachment_names,
        has_attachments=bool(body.attachment_names),
        status="new",
    )
    session.add(email)
    session.flush()
    record(session, email, "ingest", {"mailbox_id": mailbox.id})
    return {"email_id": email.id, "duplicate": False}


def email_data(email: Email) -> dict[str, Any]:
    return {
        key: getattr(email, key)
        for key in (
            "message_id",
            "subject",
            "body_text",
            "from_name",
            "in_reply_to",
            "references_header",
        )
    }


def classification(session: Session, email: Email) -> Classification:
    row = session.scalar(
        select(Classification).where(Classification.email_id == email.id)
    )
    if row is None:
        raise HTTPException(409, "Run understand first")
    return row


def review_result(email: Email) -> dict[str, Any]:
    return {"email_id": email.id, "status": email.status}


def understand(session: Session, email: Email, client: LLMClient) -> dict[str, Any]:
    existing = session.scalar(
        select(Classification).where(Classification.email_id == email.id)
    )
    if existing is not None:
        return {
            **review_result(email),
            "classification_id": existing.id,
            "category": existing.category,
        }
    data = email_data(email)
    result = classify(data, client)
    fields = (
        result.result.model_dump(mode="json")
        if isinstance(result.result, ClassificationResult)
        else {}
    )
    row = Classification(
        email_id=email.id,
        **fields,
        rule_hits=result.rule_hits,
        extracted={},
        model=result.model,
        latency_ms=result.latency_ms,
    )
    if result.category is None:
        row.category = None
    elif result.category == Category.quotation:
        extracted = extract(data, client)
        row.latency_ms += extracted.latency_ms
        if extracted.category is None:
            row.category = None
        elif isinstance(extracted.result, QuotationFields):
            row.extracted = extracted.result.model_dump(mode="json")
    session.add(row)
    session.flush()
    transition(email, "understood" if row.category else "needs_review")
    record(
        session,
        email,
        "understand",
        {"classification_id": row.id, "category": row.category, "status": email.status},
    )
    return {
        **review_result(email),
        "classification_id": row.id,
        "category": row.category,
    }


def reference(session: Session, email: Email) -> dict[str, Any]:
    if email.job_id is not None:
        job = session.scalar(
            select(Job).where(Job.id == email.job_id).with_for_update()
        )
        cancel_followups_for_reply(session, job)
        return {
            **review_result(email),
            "job_id": job.id,
            "reference_no": job.reference_no,
        }
    if email.status == "needs_review":
        return review_result(email)
    row = classification(session, email)
    category = row.corrected_category or row.category
    if category is None:
        return review_result(email)
    # Serialize reference lookup and allocation across concurrently processed emails.
    session.execute(select(func.pg_advisory_xact_lock(17354002)))
    hits = apply_rules(email_data(email))
    reference_no = (row.rule_hits or {}).get("existing_reference") or hits[
        "existing_reference"
    ]
    job = (
        session.scalar(select(Job).where(Job.reference_no == reference_no))
        if reference_no
        else None
    )
    # Reply subjects can contain an old external reference followed by the
    # allocated GSS reference. Do not stop at an unknown first reference.
    reference_text = f"{email.subject or ''}\n{email.body_text or ''}".upper()
    while job is None:
        candidate = find_reference(reference_text)
        if candidate is None:
            break
        if candidate != reference_no:
            job = session.scalar(select(Job).where(Job.reference_no == candidate))
        reference_text = reference_text.replace(candidate, "")
    ids = thread_message_ids(email.in_reply_to or "", email.references_header or "")
    for message_id in ids:
        if job is not None:
            break
        job = session.scalar(
            select(Job)
            .join(Email, Email.job_id == Job.id)
            .where(
                Email.message_id == message_id,
                Email.id != email.id,
            )
        )
    if job is None:
        department = DEPARTMENTS[category]
        year = (email.received_at or datetime.now(UTC)).year
        job = Job(
            reference_no=next_reference(department, year, session=session),
            dept_code=department,
            type=category,
            customer_name=row.customer_name,
        )
        session.add(job)
        session.flush()
        record(
            session,
            email,
            "job_created",
            {"job_id": job.id, "reference_no": job.reference_no},
        )
    session.execute(select(Job.id).where(Job.id == job.id).with_for_update())
    email.job_id = job.id
    email.thread_id = job.reference_no
    cancel_followups_for_reply(session, job)
    record(
        session,
        email,
        "reference",
        {"job_id": job.id, "reference_no": job.reference_no},
    )
    return {**review_result(email), "job_id": job.id, "reference_no": job.reference_no}


def route(session: Session, email: Email) -> dict[str, Any]:
    existing = session.scalar(select(Task).where(Task.email_id == email.id))
    if existing is not None:
        return {
            **review_result(email),
            "task_id": existing.id,
            "due_at": existing.due_at,
        }
    if email.status in {"needs_review", "done"}:
        return review_result(email)
    row = classification(session, email)
    category = row.corrected_category or row.category
    if category is None:
        return review_result(email)
    if email.job_id is None:
        raise HTTPException(409, "Run reference first")
    if category == "information":
        if email.status != "routed":
            transition(email, "routed")
            record(session, email, "route", {"task_id": None, "category": category})
        return {**review_result(email), "task_id": None}
    task = Task(
        email_id=email.id,
        job_id=email.job_id,
        department=DEPARTMENTS[category],
        title=row.summary or email.subject or "Email request",
        priority=row.urgency,
        due_at=due_at(session, category, row.urgency or "normal", email.received_at),
    )
    session.add(task)
    session.flush()
    transition(email, "routed")
    record(session, email, "route", {"task_id": task.id, "department": task.department})
    return {**review_result(email), "task_id": task.id, "due_at": task.due_at}


def create_draft(session: Session, email: Email, client: LLMClient) -> dict[str, Any]:
    existing = session.scalar(select(Draft).where(Draft.email_id == email.id))
    if existing is not None:
        return {
            **review_result(email),
            "draft_id": existing.id,
            "draft_status": existing.status,
        }
    if email.status in {"needs_review", "done"}:
        return review_result(email)
    row = classification(session, email)
    category = row.corrected_category or row.category
    if category not in DRAFT_CATEGORIES:
        return {**review_result(email), "draft_id": None}
    task = session.scalar(select(Task).where(Task.email_id == email.id))
    if task is None:
        raise HTTPException(409, "Run route first")
    result = draft(
        email_data(email),
        client,
        department=DEPARTMENTS[category],
        category=Category(category),
    )
    if result.category is None or not isinstance(result.result, DraftResult):
        transition(email, "needs_review")
        record(session, email, "draft", {"status": email.status, "error": result.error})
        return review_result(email)
    job = session.get(Job, email.job_id)
    row_draft = Draft(
        email_id=email.id,
        subject=reply_subject(email.subject, job.reference_no),
        body=result.result.body,
    )
    session.add(row_draft)
    session.flush()
    transition(email, "drafted")
    record(session, email, "draft", {"draft_id": row_draft.id})
    return {
        **review_result(email),
        "draft_id": row_draft.id,
        "draft_status": row_draft.status,
    }


def mark_sent(
    session: Session,
    email: Email,
    draft_id: int,
    *,
    now: Clock = utc_now,
) -> dict[str, Any]:
    row = session.scalar(select(Draft).where(Draft.id == draft_id).with_for_update())
    if row is None or row.email_id != email.id:
        raise HTTPException(404, "Draft not found")
    if row.status != "approved":
        raise HTTPException(409, "Only approved drafts can be marked sent")
    job = session.scalar(select(Job).where(Job.id == email.job_id).with_for_update())
    row.status = "sent"
    row.sent_at = now()
    transition(email, "done")
    if job is not None and job.type == "quotation":
        for step, days in enumerate((2, 5, 10), 1):
            followup_id = session.execute(
                insert(Followup)
                .values(
                    job_id=job.id,
                    step=step,
                    due_at=row.sent_at
                    + timedelta(days=days / settings.demo_time_scale),
                )
                .on_conflict_do_nothing(index_elements=["job_id", "step"])
                .returning(Followup.id)
            ).scalar_one_or_none()
            if followup_id is not None:
                record(
                    session,
                    email,
                    "followup_created",
                    {"followup_id": followup_id, "step": step},
                )
    record(
        session,
        email,
        "mark_sent",
        {"draft_id": row.id, "sent_at": row.sent_at.isoformat()},
    )
    return {
        **review_result(email),
        "draft_id": row.id,
        "draft_status": row.status,
        "sent_at": row.sent_at,
    }
