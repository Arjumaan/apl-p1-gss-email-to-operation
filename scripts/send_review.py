#!/usr/bin/env python3
"""Send an ambiguous synthetic email; mock mode reliably sends it to Needs Review."""

import os
import smtplib
import uuid

from send_samples import build_message


def main() -> None:
    message = build_message(
        {
            "message_id": f"<demo-review-{uuid.uuid4().hex}@gss.test>",
            "mailbox": "ops@gss.test",
            "from": "review-customer@gss.test",
            "subject": "Please help: unclear request",
            "body_text": "Please help. I am not sure which team should handle this. Can someone review it?",
        }
    )
    with smtplib.SMTP(
        os.getenv("SMTP_HOST", "localhost"),
        int(os.getenv("SMTP_PORT", "3025")),
        timeout=10,
    ) as smtp:
        smtp.send_message(message)
    print(
        f"Sent ambiguous synthetic email {message['Message-ID']}. Mock confidence is 0.35."
    )


if __name__ == "__main__":
    main()
