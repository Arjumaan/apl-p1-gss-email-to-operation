from collections.abc import Mapping
from typing import Any

from app.schemas import AIResult, Category, QuotationFields
from app.services.llm import LLMClient
from app.services.llm.service import run
from app.services.rules import normalize_container_type


def extract(email: Mapping[str, Any], client: LLMClient | None = None) -> AIResult:
    result = run(
        "extract_quotation", email, QuotationFields, Category.quotation, client
    )
    if isinstance(result.result, QuotationFields):
        context = (
            str(email.get("subject") or "") + "\n" + str(email.get("body_text") or "")
        )
        normalized = normalize_container_type(result.result.container_type, context)
        hits = result.rule_hits["container_types"]
        if len(hits) == 1:
            normalized = hits[0]
        result.result = QuotationFields.model_validate(
            {
                **result.result.model_dump(),
                "container_type": normalized,
            }
        )
    return result
