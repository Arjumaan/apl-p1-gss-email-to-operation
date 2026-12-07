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


def container_types(text: str) -> list[str]:
    return list(
        dict.fromkeys(
            re.sub(r"\s+", "", match.group()).upper()
            if match.group().lower() != "reefer"
            else "reefer"
            for match in re.finditer(
                r"\b(?:20\s*GP|40\s*GP|40\s*HC|45\s*HC|reefer)\b", text, re.IGNORECASE
            )
        )
    )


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
