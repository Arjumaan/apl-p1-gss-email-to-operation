"""Targeted regression probe, not an independent model-quality benchmark."""

import json
import os
from pathlib import Path

from app.services.classify import classify

keys = {"S003", "S004", "S008", "S014", "S017", "S027", "S034", "S045", "S070", "S076", "S079", "S094"}
if os.environ.get("PROBE_KEYS"):
    keys = set(os.environ["PROBE_KEYS"].split(","))
rows = json.loads(Path("data/sample_emails.json").read_text())
for row in rows:
    if row["key"] not in keys and not row["labels"].get("expected_needs_review"):
        continue
    # Do not pass fixture labels or keys into the classifier.
    email = {name: row.get(name) for name in ("message_id", "subject", "body_text", "from_addr", "in_reply_to")}
    result = classify(email)
    print(json.dumps({
        "key": row["key"], "expected": row["labels"]["classification"]["category"],
        "predicted": result.category, "confidence": getattr(result.result, "confidence", None),
        "expected_review": row["labels"].get("expected_needs_review", False),
        "error": result.error, "latency_ms": result.latency_ms,
    }), flush=True)
