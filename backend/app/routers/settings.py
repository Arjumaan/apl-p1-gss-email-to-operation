from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.config import settings
from app.models import Mailbox, SlaRule
from app.routers.drafts import CurrentUser, Database
from app.services.routing import DEPARTMENTS

router = APIRouter(prefix="/settings", tags=["settings"])


class MailboxView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    address: str
    display_name: str | None
    department_hint: str | None
    active: bool | None


class SlaView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    category: str
    priority: str
    due_minutes: int | None
    escalate_after_minutes: int | None


class SettingsView(BaseModel):
    mailboxes: list[MailboxView]
    categories: dict[str, str]
    reference_format: str
    sla_rules: list[SlaView]
    demo_time_scale: float


@router.get("", response_model=SettingsView)
def read_settings(session: Database, user: CurrentUser) -> SettingsView:
    return SettingsView(
        mailboxes=[
            MailboxView.model_validate(row)
            for row in session.scalars(select(Mailbox).order_by(Mailbox.id))
        ],
        categories=DEPARTMENTS,
        reference_format=settings.reference_prefix + "-<DEPT>-<YYYY>-<NNNNN>",
        sla_rules=[
            SlaView.model_validate(row)
            for row in session.scalars(
                select(SlaRule).order_by(SlaRule.category, SlaRule.priority)
            )
        ],
        demo_time_scale=settings.demo_time_scale,
    )
