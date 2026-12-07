"""Classify three synthetic emails when the configured Ollama endpoint is reachable."""

import json

import httpx

from app.config import settings
from app.services.classify import classify
from app.services.llm import get_client
from app.services.rules import DATA_PATH


def main() -> None:
    if settings.llm_mode != "ollama":
        print(f"Real-model check skipped: LLM_MODE={settings.llm_mode}")
        return
    client = get_client()
    try:
        response = httpx.get(
            settings.llm_base_url.rstrip("/") + "/api/tags",
            headers=client._headers(),
            timeout=5,
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        print(f"Real-model check skipped: Ollama unreachable ({type(error).__name__}).")
        return
    samples = json.loads((DATA_PATH / "sample_emails.json").read_text())
    for email in samples[:3]:
        result = classify(email, client)
        print(
            json.dumps(
                {
                    "message_id": email["message_id"],
                    "category": result.category,
                    "latency_ms": result.latency_ms,
                    "model": result.model,
                    "error": result.error,
                }
            )
        )


if __name__ == "__main__":
    main()
