#!/usr/bin/env python3
"""Send synthetic fixture emails through GreenMail SMTP, preserving thread headers."""

import argparse
import json
import os
import smtplib
import sys
import time
from email.message import EmailMessage
from email.utils import formatdate
from pathlib import Path
from typing import Any

DATA = Path(__file__).resolve().parents[1] / "data" / "sample_emails.json"
MAILBOXES = ("sales@gss.test", "ops@gss.test", "docs@gss.test")
CATEGORIES = (
    "quotation",
    "operations",
    "documentation",
    "finance",
    "customs",
    "exception",
    "information",
)


def category(row: dict[str, Any]) -> str:
    labels = row.get("labels", {})
    return str(labels.get("classification", labels).get("category", ""))


def positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def nonnegative(value: str) -> float:
    number = float(value)
    if not 0 <= number < float("inf"):
        raise argparse.ArgumentTypeError("must be a finite non-negative number")
    return number


def select_samples(
    rows: list[dict[str, Any]], args: argparse.Namespace
) -> list[dict[str, Any]]:
    selected = [
        row
        for row in rows
        if (not args.category or category(row) == args.category)
        and (
            not args.only_id
            or args.only_id in (str(row.get("id", "")), str(row.get("message_id", "")))
        )
    ]
    return selected[: args.count] if args.count else selected


def build_message(row: dict[str, Any], mailbox: str | None = None) -> EmailMessage:
    destination = (
        mailbox
        or row.get("mailbox")
        or {"quotation": "sales@gss.test", "documentation": "docs@gss.test"}.get(
            category(row), "ops@gss.test"
        )
    )
    if destination not in MAILBOXES:
        raise ValueError(f"Not a configured GreenMail demo mailbox: {destination}")
    message_id = row.get("message_id") or row.get("id")
    if (
        not isinstance(message_id, str)
        or not message_id.startswith("<")
        or not message_id.endswith(">")
    ):
        raise ValueError("Each sample needs an RFC Message-ID in message_id or id")
    message = EmailMessage()
    message["Message-ID"] = message_id
    message["From"] = row.get("from", row.get("from_addr", "customer@gss.test"))
    message["To"] = destination
    message["Subject"] = row["subject"]
    message["Date"] = formatdate(localtime=False)
    if row.get("in_reply_to"):
        message["In-Reply-To"] = row["in_reply_to"]
    references = row.get("references", row.get("references_header"))
    if references:
        message["References"] = (
            " ".join(references) if isinstance(references, list) else references
        )
    elif row.get("in_reply_to"):
        message["References"] = row["in_reply_to"]
    message.set_content(row.get("body", row.get("body_text", "")))
    return message


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=positive)
    parser.add_argument("--category", choices=CATEGORIES)
    parser.add_argument(
        "--delay",
        type=nonnegative,
        default=0,
        help="Seconds between emails, including batch boundaries",
    )
    parser.add_argument(
        "--batch-size", type=positive, default=10, help="Emails per SMTP connection"
    )
    parser.add_argument(
        "--mailbox",
        choices=MAILBOXES,
        help="Override the destination mailbox for selected emails",
    )
    parser.add_argument("--only-id", help="Match fixture id or exact Message-ID")
    args = parser.parse_args()
    try:
        rows = json.loads(DATA.read_text(encoding="utf-8"))
        selected = select_samples(rows, args)
        if not selected:
            parser.error("No samples match the selected filters")
        # Validate the whole selection before sending anything.
        messages = [build_message(row, args.mailbox) for row in selected]
        host = os.environ.get("SMTP_HOST", "localhost")
        port = int(os.environ.get("SMTP_PORT", "3025"))
        sent = 0
        for start in range(0, len(messages), args.batch_size):
            with smtplib.SMTP(host, port, timeout=10) as smtp:
                for message in messages[start : start + args.batch_size]:
                    if sent:
                        time.sleep(args.delay)
                    smtp.send_message(message)
                    sent += 1
                    print(
                        f"Sent {sent}/{len(messages)} {message['Message-ID']} -> {message['To']}",
                        flush=True,
                    )
        print(f"Sent {sent} synthetic emails via {host}:{port}.")
        return 0
    except (OSError, ValueError, smtplib.SMTPException) as exc:
        print(f"Sample delivery failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
