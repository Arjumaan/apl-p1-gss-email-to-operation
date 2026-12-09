"""Human classification overrides and idempotent resumption of downstream steps."""

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import audit
from app.models import Classification, Draft, Email, Job, Task
from app.schemas import Category, DraftResult, QuotationFields
from app.services import pipeline
from app.services.draft import draft
from app.services.extract import extract
from app.services.llm import LLMClient
from app.services.reply import reply_subject
from app.services.routing import DEPARTMENTS, DRAFT_CATEGORIES
from app.services.rules import apply_rules
from app.services.sla import due_at


def save_correction(
    session: Session, email: Email, category: Category, actor: str
) -> bool:
    row = session.scalar(
        select(Classification).where(Classification.email_id == email.id)
    )
    existing = session.scalar(select(Draft).where(Draft.email_id == email.id))
    if existing and existing.status in {"approved", "sent"}:
        raise HTTPException(409, "Approved or sent replies cannot be reclassified")
    changed = row is None or (row.corrected_category or row.category) != category
    if not changed and email.status not in {"needs_review", "error"}:
        return False
    if row is None:
        row = Classification(
            email_id=email.id,
            urgency="normal",
            extracted={},
            rule_hits=apply_rules(pipeline.email_data(email)),
        )
        session.add(row)
    row.corrected_category = category.value
    row.urgency = row.urgency or "normal"
    if existing and existing.status == "pending":
        existing.status = "rejected"
        audit(
            actor,
            "draft.invalidated",
            "drafts",
            str(existing.id),
            {"reason": "category correction requires a new draft"},
            session=session,
        )
    pipeline.transition(email, "understood")
    audit(
        actor,
        "email.category_corrected",
        "emails",
        str(email.id),
        {"category": category.value},
        session=session,
    )
    session.flush()
    return True


def resume(session: Session, email: Email, client: LLMClient) -> None:
    row = pipeline.classification(session, email)
    category = row.corrected_category or row.category
    if category == "quotation" and not row.extracted:
        result = extract(pipeline.email_data(email), client)
        if result.category is None or not isinstance(result.result, QuotationFields):
            pipeline.transition(email, "needs_review")
            pipeline.record(
                session, email, "correction_extract", {"status": "needs_review"}
            )
            return
        row.extracted = result.result.model_dump(mode="json")
        pipeline.record(
            session, email, "correction_extract", {"extracted": row.extracted}
        )
    pipeline.reference(session, email)
    job = session.get(Job, email.job_id)
    if (
        job
        and job.type != category
        and session.scalar(
            select(func.count()).select_from(Email).where(Email.job_id == job.id)
        )
        == 1
    ):
        job.type, job.dept_code = category, DEPARTMENTS[category]
        pipeline.record(
            session,
            email,
            "job_corrected",
            {"job_id": job.id, "category": category},
        )
    task = session.scalar(select(Task).where(Task.email_id == email.id))
    existing = session.scalar(select(Draft).where(Draft.email_id == email.id))
    if existing and existing.status in {"approved", "sent"}:
        raise HTTPException(
            409, "Reply was approved while category correction was running"
        )
    if category == "information":
        if task:
            session.delete(task)
            pipeline.record(session, email, "task_removed", {"task_id": task.id})
        if existing:
            session.delete(existing)
            pipeline.record(session, email, "draft_removed", {"draft_id": existing.id})
        session.flush()
        pipeline.route(session, email)
        return
    if task:
        task.department = DEPARTMENTS[category]
        task.priority = row.urgency
        task.due_at = due_at(session, category, row.urgency, email.received_at)
        pipeline.record(
            session,
            email,
            "task_corrected",
            {"task_id": task.id, "department": task.department},
        )
    else:
        pipeline.route(session, email)
    if existing and category in DRAFT_CATEGORIES:
        result = draft(
            pipeline.email_data(email),
            client,
            department=DEPARTMENTS[category],
            category=Category(category),
        )
        if result.category is None or not isinstance(result.result, DraftResult):
            pipeline.transition(email, "needs_review")
            pipeline.record(
                session, email, "correction_draft", {"status": "needs_review"}
            )
            return
        existing.body, existing.edited_body = result.result.body, None
        existing.status = "pending"
        existing.subject = reply_subject(email.subject, job.reference_no)
        pipeline.transition(email, "drafted")
        pipeline.record(session, email, "draft_regenerated", {"draft_id": existing.id})
    else:
        pipeline.create_draft(session, email, client)
