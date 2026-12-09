"""Typed read models for the dashboard and restricted branch display."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.routers.drafts import DraftView
from app.schemas import Category


class ORMView(BaseModel):
    model_config = ConfigDict(from_attributes=True, validate_assignment=True)


class TaskView(ORMView):
    id: int
    job_id: int | None
    email_id: int | None
    department: str | None
    title: str | None
    priority: str | None
    owner_user_id: int | None
    status: Literal["open", "in_progress", "done"] | None
    due_at: datetime | None
    escalated: bool | None
    completed_at: datetime | None
    created_at: datetime | None
    reference_no: str | None = None
    customer_name: str | None = None


class ClassificationView(ORMView):
    category: Category | None
    corrected_category: Category | None
    urgency: str | None
    confidence: float | None
    summary: str | None
    intent: str | None
    customer_name: str | None
    extracted: dict[str, Any] | None
    rule_hits: dict[str, Any] | None
    model: str | None
    latency_ms: int | None


class JobView(ORMView):
    id: int
    reference_no: str
    dept_code: str | None
    type: str | None
    customer_name: str | None


class EmailView(ORMView):
    id: int
    mailbox_id: int | None
    mailbox_address: str | None = None
    message_id: str
    from_addr: str | None
    subject: str | None
    received_at: datetime | None
    status: str | None
    category: Category | None = None
    confidence: float | None = None
    reference_no: str | None = None


class EmailDetail(EmailView):
    body_text: str | None
    in_reply_to: str | None
    attachment_names: list[str] | None
    error_detail: str | None
    classification: ClassificationView | None
    job: JobView | None
    task: TaskView | None
    draft: DraftView | None


class Overview(BaseModel):
    emails_processed: int
    pending: int
    overdue: int
    needs_review: int
    average_response_minutes: float | None
    by_department: dict[str, int]
    overdue_tasks: list[TaskView]


class BranchTask(BaseModel):
    id: int
    reference_no: str | None
    title: str | None
    department: str | None
    priority: str | None
    due_at: datetime | None
    completed_at: datetime | None


class BranchFeed(BaseModel):
    as_of: datetime
    department: str | None
    urgent: list[BranchTask]
    pending: list[BranchTask]
    completed_today: list[BranchTask]
