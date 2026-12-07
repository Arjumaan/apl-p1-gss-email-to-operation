from collections.abc import Mapping
from typing import Any

from app.schemas import AIResult, ClassificationResult
from app.services.llm import LLMClient
from app.services.llm.service import run


def classify(
    email: Mapping[str, Any],
    client: LLMClient | None = None,
    known_threads: Mapping[str, str] | None = None,
) -> AIResult:
    return run("classify", email, ClassificationResult, None, client, known_threads)
