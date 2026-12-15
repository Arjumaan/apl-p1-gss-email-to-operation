"""Evaluation tracing only; never enabled for the application or health probes."""

import sys
from typing import Any

if sys.argv and sys.argv[0].endswith("eval.py"):
    import json
    import os
    from pathlib import Path

    import app.services.classify as classifier
    import app.services.extract as extractor

    folder = Path("docs/verification/2026-12-15")
    prefix = os.environ.get("EVAL_TRACE_NAME", "baseline")
    corpus = json.loads(Path("data/sample_emails.json").read_text())
    keys = {str(row["message_id"]): row.get("key", row["id"]) for row in corpus}
    classified_path = folder / f"{prefix}-classifications.jsonl"
    extracted_path = folder / f"{prefix}-extractions.jsonl"
    classified_path.write_text("")
    extracted_path.write_text("")
    original_classify = classifier.classify
    original_extract = extractor.extract

    def traced_classify(email: dict[str, Any], *args: Any, **kwargs: Any) -> Any:
        result = original_classify(email, *args, **kwargs)
        proposed = getattr(result, "model_category", None)
        confidence = getattr(result, "model_confidence", None)
        record = {
            "key": keys.get(str(email["message_id"]), email["message_id"]),
            "message_id": email["message_id"],
            "predicted": result.category.value if result.category else None,
            "confidence": getattr(result.result, "confidence", None),
            "model_category": proposed.value if proposed else None,
            "model_confidence": confidence,
            "latency_ms": result.latency_ms,
            "error": result.error,
        }
        with classified_path.open("a") as handle:
            handle.write(json.dumps(record) + "\n")
        print("EVAL_PROGRESS " + json.dumps(record), flush=True)
        return result

    def traced_extract(email: dict[str, Any], *args: Any, **kwargs: Any) -> Any:
        result = original_extract(email, *args, **kwargs)
        record = {
            "key": keys.get(str(email["message_id"]), email["message_id"]),
            "fields": result.result.model_dump(mode="json") if result.result else None,
            "latency_ms": result.latency_ms,
            "error": result.error,
        }
        with extracted_path.open("a") as handle:
            handle.write(json.dumps(record) + "\n")
        return result

    classifier.classify = traced_classify
    extractor.extract = traced_extract
