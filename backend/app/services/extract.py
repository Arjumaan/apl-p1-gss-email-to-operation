from collections.abc import Mapping
from typing import Any

from app.schemas import AIResult, Category, QuotationFields
from app.services.llm import LLMClient
from app.services.llm.service import run


def extract(email: Mapping[str, Any], client: LLMClient | None = None) -> AIResult:
    result = run(
        "extract_quotation", email, QuotationFields, Category.quotation, client
    )
    if (
        isinstance(result.result, QuotationFields)
        and result.rule_hits["container_types"]
    ):
        rule_type = result.rule_hits["container_types"][0]
        # A generic reefer hit must not erase an already validated specific code.
        if not (rule_type == "reefer" and result.result.container_type == "40RH"):
            result.result.container_type = rule_type
    return result
