import json
from collections.abc import Mapping
from pathlib import Path
from time import perf_counter
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from app.schemas import AIResult, Category, ClassificationResult
from app.services.llm import LLMClient, get_client
from app.services.llm.client import LLMValidationError
from app.services.rules import apply_rules, classification_review_reason

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
DEPARTMENT_NAMES = {
    "SALES": "Sales",
    "OPS": "Operations",
    "DOCS": "Documentation",
    "FIN": "Finance",
    "CUS": "Customs",
    "EXC": "Exceptions",
    "INFO": "Information",
}


def run(
    task: str,
    email: Mapping[str, Any],
    schema: type[BaseModel],
    category: Category | None,
    client: LLMClient | None = None,
    known_threads: Mapping[str, str] | None = None,
    department: str = "SALES",
) -> AIResult:
    started = perf_counter()
    client = client or get_client()
    hits = apply_rules(email, known_threads)
    reason = classification_review_reason(email, hits) if task == "classify" else None
    if reason:
        return AIResult(
            category=None,
            rule_hits={**hits, "needs_review_reason": reason},
            model=client.model,
            latency_ms=round((perf_counter() - started) * 1000),
            error=reason,
        )
    context = {key: email.get(key) for key in ("message_id", "subject", "from_name")}
    context["body_text"] = str(email.get("body_text") or "")[:3000]
    signature = f"GSS {DEPARTMENT_NAMES[department]} Team"
    payload = {"email": context, "rule_hits": hits, "signature": signature}
    examples = json.loads((PROMPTS / f"{task}.json").read_text(encoding="utf-8"))
    system = (PROMPTS / f"{task}.md").read_text(encoding="utf-8")
    system += "\nExamples:\n" + json.dumps(examples, separators=(",", ":"))
    try:
        raw = client.generate_json(system, json.dumps(payload), schema)
        result = schema.model_validate(raw)
        if isinstance(result, ClassificationResult):
            category = result.category
            if result.confidence < client.config.confidence_threshold:
                return AIResult(
                    category=None,
                    result=result,
                    rule_hits=hits,
                    model=client.model,
                    latency_ms=round((perf_counter() - started) * 1000),
                    error="Confidence below threshold",
                )
            result.existing_reference = (
                hits["existing_reference"] or result.existing_reference
            )
        return AIResult(
            category=category,
            result=result,
            rule_hits=hits,
            model=client.model,
            latency_ms=round((perf_counter() - started) * 1000),
        )
    except (LLMValidationError, ValidationError, httpx.HTTPError) as error:
        return AIResult(
            category=None,
            rule_hits=hits,
            model=client.model,
            latency_ms=round((perf_counter() - started) * 1000),
            error=type(error).__name__,
        )
