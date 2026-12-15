import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from app.config import settings

DATA_PATH = Path("/demo/data")
if not DATA_PATH.exists():
    DATA_PATH = Path(__file__).resolve().parents[3] / "data"


def find_reference(text: str) -> str | None:
    pattern = (
        rf"\b{re.escape(settings.reference_prefix)}-[A-Z]{{2,8}}-\d{{4}}-\d{{5}}\b"
    )
    match = re.search(pattern, text, re.IGNORECASE)
    return match.group().upper() if match else None


# Ordered alternatives share one mapping for email rules and model output.
_CONTAINER_PATTERNS = {
    "lcl": (r"\bLCL\b", "LCL"),
    "reefer40": (
        r"\b(?:40\s*(?:['’]\s*|(?:ft|feet|foot)\s*)?(?:RH|reefer(?:\s+HC)?)|reefer(?:\s+container)?\s*[,:(-]?\s*40(?:\s*(?:ft|feet|foot))?)\b",
        "40RH",
    ),
    "twenty": (r"\b20\s*['’]?\s*(?:GP|(?:ft|feet|foot)(?:\s+container)?)\b", "20GP"),
    "high40": (
        r"\b40\s*(?:['’]\s*|(?:ft|feet|foot)\s*)?(?:HC|HQ|high\s+cube)\b",
        "40HC",
    ),
    "standard40": (
        r"\b40\s*['’]?\s*(?:GP|standard|(?:ft|feet|foot)(?:\s+container)?)\b",
        "40GP",
    ),
    "high45": (r"\b45\s*['’]?\s*(?:HC|HQ|high\s+cube)\b", "45HC"),
    "reefer": (r"\breefer\b", "reefer"),
}
_CONTAINER_REGEX = re.compile(
    "|".join(
        f"(?P<{name}>{pattern})" for name, (pattern, _) in _CONTAINER_PATTERNS.items()
    ),
    re.IGNORECASE,
)


def container_types(text: str) -> list[str]:
    hits = []
    for match in _CONTAINER_REGEX.finditer(text):
        if match.lastgroup is None:
            continue
        code = _CONTAINER_PATTERNS[match.lastgroup][1]
        nearby = text[max(0, match.start() - 20) : match.end() + 20]
        # Bare reefer + a nearby size is still one equipment type. Do not
        # collapse alternatives such as "40 ft or reefer" into a single hit.
        bare_reefer = code == "reefer" and re.search(
            r"\b40(?!\s*(?:GP|HC|HQ|RH|standard|high|kg|tonnes?|MT|CBM)\b)(?:\s*(?:ft|feet|foot))?\b",
            nearby,
            re.IGNORECASE,
        )
        sized_reefer = (
            match.lastgroup == "standard40"
            and re.search(r"ft|feet|foot", match.group(), re.IGNORECASE)
            and re.search(r"\breefer\b", nearby, re.IGNORECASE)
        )
        if not re.search(r"\b(?:or|and)\b", nearby, re.IGNORECASE) and (
            bare_reefer or sized_reefer
        ):
            code = "40RH"
        hits.append(code)
    return list(dict.fromkeys(hits))


def normalize_container_type(value: str | None, context: str = "") -> str | None:
    """Return a single canonical code; do not choose among alternatives."""
    hits = container_types(value or "")
    if hits == ["reefer"] and "40RH" in container_types(context):
        return "40RH"
    return hits[0] if len(hits) == 1 else None


def classification_review_reason(
    email: Mapping[str, Any], hits: Mapping[str, Any]
) -> str | None:
    """Abstain on rate/tracking requests identifying neither a lane nor a shipment."""
    if any(
        hits.get(key)
        for key in (
            "existing_reference",
            "thread_message_ids",
            "ports",
            "container_types",
        )
    ):
        return None
    text = (
        str(email.get("subject") or "")
        + "\n"
        + str(email.get("body_text") or "")[:3000]
    )
    if re.search(
        r"\b(?:booking|shipment|container|BL|AWB|PO)\s*(?:no\.?|number|#|:)\s*[A-Z0-9-]+|\b[A-Z]{4}\d{7}\b|\bfrom\s+\w+(?:\s+\w+){0,2}\s+to\s+\w+",
        text,
        re.IGNORECASE,
    ):
        return None
    subject = str(email.get("subject") or "")
    vague_rate = re.search(r"\b(?:quote|quotation|rates?)\b", subject, re.IGNORECASE)
    vague_tracking = re.search(
        r"\b(?:status|tracking)\b", subject, re.IGNORECASE
    ) or re.search(
        r"\bwhere\s+(?:is|are)\s+(?:my|our|the)\s+(?:cargo|shipment|container)\b",
        text,
        re.IGNORECASE,
    )
    # Specific billing/document issues and notices are not vague tracking requests.
    specific = re.search(
        r"\b(?:invoice|payment|credit\s+note|customs|clearance|BL|certificate|complaint|damaged|webinar|holiday|advisory|general\s+rate\s+increase|out\s+of\s+office|surcharge|GRI)\b",
        text,
        re.IGNORECASE,
    )
    if (vague_rate or vague_tracking) and not specific:
        return "Insufficient shipment or lane context for rate/status request"
    return None


def thread_message_ids(in_reply_to: str = "", references: str = "") -> list[str]:
    return list(
        dict.fromkeys(re.findall(r"<[^<>\s]+>", in_reply_to + " " + references))
    )


def apply_rules(
    email: Mapping[str, Any], known_threads: Mapping[str, str] | None = None
) -> dict[str, Any]:
    text = str(email.get("subject") or "") + "\n" + str(email.get("body_text") or "")
    ports = json.loads((DATA_PATH / "ports.json").read_text(encoding="utf-8"))
    found_ports = [
        port["name"]
        for port in ports
        if any(
            re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", text, re.IGNORECASE)
            for alias in [port["name"], *port["aliases"]]
        )
    ]
    ids = thread_message_ids(
        str(email.get("in_reply_to") or ""),
        str(email.get("references_header") or email.get("references") or ""),
    )
    links = known_threads or {}
    linked_reference = next(
        (links[message_id] for message_id in ids if message_id in links), None
    )
    return {
        "existing_reference": linked_reference or find_reference(text),
        "container_types": container_types(text),
        "ports": found_ports,
        "thread_message_ids": ids,
        "thread_reference": linked_reference,
    }
