from datetime import UTC, datetime
from email.utils import getaddresses, parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any

from fastapi import HTTPException

from app.schemas import IngestRequest


class PlainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def map_email(
    raw: dict[str, Any], mailbox: str, attachment_names: list[str]
) -> IngestRequest:
    metadata = {
        key.lower(): value for key, value in (raw.get("metadata") or {}).items()
    }
    headers = {**metadata, **{key.lower(): value for key, value in raw.items()}}

    def header(name: str) -> str:
        value = headers.get(name, "")
        if isinstance(value, list):
            value = " ".join(str(item) for item in value)
        return str(value or "")

    message_id = header("message-id") or header("messageid")
    if not message_id:
        raise HTTPException(422, "Email has no Message-ID")
    sender = getaddresses([header("from")])
    recipients = [address for _, address in getaddresses([header("to")]) if address]
    body = raw.get("textPlain") or raw.get("text") or ""
    if not body and raw.get("textHtml"):
        parser = PlainText()
        parser.feed(str(raw["textHtml"]))
        body = " ".join(parser.parts)
    received_at = datetime.now(UTC)
    if header("date"):
        try:
            received_at = parsedate_to_datetime(header("date"))
            if received_at.tzinfo is None:
                received_at = received_at.replace(tzinfo=UTC)
        except (ValueError, TypeError, OverflowError):
            pass
    return IngestRequest(
        message_id=message_id,
        mailbox_address=mailbox,
        from_addr=sender[0][1] if sender else "",
        from_name=sender[0][0] if sender else "",
        to_addrs=recipients,
        subject=header("subject"),
        body_text=body,
        in_reply_to=header("in-reply-to") or None,
        references_header=header("references") or None,
        received_at=received_at,
        attachment_names=attachment_names,
    )
