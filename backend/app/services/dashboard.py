from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.dashboard_schemas import (
    ClassificationView,
    EmailDetail,
    EmailView,
    JobView,
    TaskView,
)
from app.models import Classification, Draft, Email, Job, Mailbox, Task
from app.routers.drafts import DraftView


def task_view(session: Session, task: Task) -> TaskView:
    view = TaskView.model_validate(task)
    job = session.get(Job, task.job_id) if task.job_id else None
    if job:
        view.reference_no = job.reference_no
        view.customer_name = job.customer_name
    if not view.customer_name and task.email_id:
        email = session.get(Email, task.email_id)
        view.customer_name = email.from_name or email.from_addr if email else None
    return view


def task_list(session: Session, statement: Select[tuple[Task]]) -> list[TaskView]:
    return [task_view(session, task) for task in session.scalars(statement)]


def email_view(session: Session, email: Email) -> EmailView:
    view = EmailView.model_validate(email)
    mailbox = session.get(Mailbox, email.mailbox_id) if email.mailbox_id else None
    row = session.scalar(
        select(Classification).where(Classification.email_id == email.id)
    )
    job = session.get(Job, email.job_id) if email.job_id else None
    view.mailbox_address = mailbox.address if mailbox else None
    view.category = (row.corrected_category or row.category) if row else None
    view.confidence = row.confidence if row else None
    view.reference_no = job.reference_no if job else None
    return view


def email_detail(session: Session, email: Email) -> EmailDetail:
    row = session.scalar(
        select(Classification).where(Classification.email_id == email.id)
    )
    job = session.get(Job, email.job_id) if email.job_id else None
    task = session.scalar(select(Task).where(Task.email_id == email.id))
    draft = session.scalar(select(Draft).where(Draft.email_id == email.id))
    return EmailDetail(
        **email_view(session, email).model_dump(),
        body_text=email.body_text,
        in_reply_to=email.in_reply_to,
        attachment_names=email.attachment_names,
        error_detail=email.error_detail,
        classification=ClassificationView.model_validate(row) if row else None,
        job=JobView.model_validate(job) if job else None,
        task=task_view(session, task) if task else None,
        draft=DraftView.model_validate(draft) if draft else None,
    )
