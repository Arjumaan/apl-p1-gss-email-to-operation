import re
from collections.abc import Mapping
from typing import Any

from app.schemas import AIResult, Category, DraftResult
from app.services.llm import LLMClient
from app.services.llm.service import DEPARTMENT_NAMES, run


def draft(
    email: Mapping[str, Any],
    client: LLMClient | None = None,
    department: str = "SALES",
    category: Category = Category.quotation,
) -> AIResult:
    result = run(
        "draft_reply", email, DraftResult, category, client, department=department
    )
    if isinstance(result.result, DraftResult):
        body = re.sub(r"\n*GSS [^\n]+ Team\s*$", "", result.result.body).rstrip()
        result.result.body = body + f"\n\nGSS {DEPARTMENT_NAMES[department]} Team"
    return result
