from enum import StrEnum
from typing import Any

from pydantic import AliasChoices, AwareDatetime, BaseModel, ConfigDict, Field


class Category(StrEnum):
    quotation = "quotation"
    operations = "operations"
    documentation = "documentation"
    finance = "finance"
    customs = "customs"
    exception = "exception"
    information = "information"


class Urgency(StrEnum):
    low = "low"
    normal = "normal"
    high = "high"


class LLMResult(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ClassificationResult(LLMResult):
    category: Category
    urgency: Urgency
    intent: str
    customer_name: str | None = None
    existing_reference: str | None = None
    summary: str
    confidence: float = Field(ge=0, le=1)


class QuotationFields(LLMResult):
    origin: str | None = None
    destination: str | None = None
    container_type: str | None = None
    quantity: int | None = Field(default=None, ge=1)
    cargo: str | None = None
    weight: str | None = None
    ready_date: str | None = None
    incoterm: str | None = None


class DraftResult(LLMResult):
    subject: str = Field(min_length=1)
    body: str = Field(min_length=1)


class AIResult(BaseModel):
    category: Category | None
    result: ClassificationResult | QuotationFields | DraftResult | None = None
    rule_hits: dict[str, Any]
    model: str
    latency_ms: int
    error: str | None = None


class IngestRequest(BaseModel):
    message_id: str = Field(min_length=1)
    mailbox_address: str = Field(
        validation_alias=AliasChoices("mailbox_address", "mailbox")
    )
    from_addr: str = Field(
        default="", validation_alias=AliasChoices("from", "from_addr")
    )
    from_name: str | None = None
    to_addrs: str | list[str] = Field(
        default="", validation_alias=AliasChoices("to", "to_addrs")
    )
    subject: str = ""
    body_text: str = ""
    in_reply_to: str | None = None
    references_header: str | None = Field(
        default=None, validation_alias=AliasChoices("references", "references_header")
    )
    received_at: AwareDatetime | None = None
    attachment_names: list[str] = Field(default_factory=list)


class EmailRequest(BaseModel):
    email_id: int = Field(gt=0)


class DraftRequest(BaseModel):
    draft_id: int = Field(gt=0)
