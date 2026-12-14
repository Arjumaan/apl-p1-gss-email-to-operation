import sys
from typing import Any

if sys.argv and sys.argv[0].endswith("eval.py"):
    """Audit-only result tracing; activated solely by the audit PYTHONPATH."""
    import json
    import os
    from pathlib import Path

    import app.services.classify as classifier

    original = classifier.classify
    target = Path("docs/audit/2026-12-14") / (
        "predictions-" + os.environ["LLM_MODE"] + ".jsonl"
    )
    target.write_text("")

    def traced(email: dict[str, Any], *args: Any, **kwargs: Any) -> Any:
        result = original(email, *args, **kwargs)
        record = {
            "id": email["message_id"],
            "subject": email["subject"],
            "predicted": result.category.value if result.category else None,
            "confidence": getattr(result.result, "confidence", None),
            "latency_ms": result.latency_ms,
            "error": result.error,
        }
        with target.open("a") as handle:
            handle.write(json.dumps(record) + "\n")
        print("AUDIT_PROGRESS " + json.dumps(record), flush=True)
        return result

    classifier.classify = traced
