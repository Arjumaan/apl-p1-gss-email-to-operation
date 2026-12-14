"""Audit-only SMTP outage/recovery probes; use after the full real evaluation."""

import argparse
import json
import smtplib
import time
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

from app.config import settings
from app.db import SessionLocal
from sqlalchemy import text

sample = next(
    r
    for r in json.loads(Path("/workspace/data/sample_emails.json").read_text())
    if r["id"] == "S005"
)


def send(kind: str) -> None:
    assert settings.llm_mode == "ollama"
    count = 3 if kind == "outage" else 1
    with smtplib.SMTP("greenmail", 3025, timeout=10) as smtp:
        for i in range(1, count + 1):
            msg = EmailMessage()
            msg["Message-ID"] = f"<audit-{kind}-{i}@gss.test>"
            msg["From"] = "outage-customer@gss.test"
            msg["To"] = "sales@gss.test"
            msg["Subject"] = f"Audit {kind} {i}: " + sample["subject"]
            msg["Date"] = format_datetime(datetime.now(UTC))
            msg.set_content(sample["body"])
            smtp.send_message(msg)
            print("SMTP_SENT " + str(msg["Message-ID"]), flush=True)


def check(kind: str) -> None:
    began = time.monotonic()
    maximum = 120 if kind == "outage" else 300
    expected = 3 if kind == "outage" else 1
    while time.monotonic() - began < maximum:
        with SessionLocal() as s:
            rows = [
                dict(r)
                for r in s.execute(
                    text(
                        "select e.message_id,e.status,e.error_detail,c.category,c.confidence,c.model,c.latency_ms,t.id as task_id,d.status as draft_status from emails e left join classifications c on c.email_id=e.id left join tasks t on t.email_id=e.id left join drafts d on d.email_id=e.id where e.message_id like :pattern order by e.id"
                    ),
                    {"pattern": f"<audit-{kind}-%"},
                ).mappings()
            ]
        finished = (
            {"needs_review", "error"}
            if kind == "outage"
            else {"drafted", "needs_review", "error", "done"}
        )
        if len(rows) == expected and all(r["status"] in finished for r in rows):
            break
        time.sleep(2)
    print(
        "MODEL_FAILURE_CHECK "
        + json.dumps(
            {
                "kind": kind,
                "llm_mode": settings.llm_mode,
                "observed_wait_seconds": round(time.monotonic() - began, 2),
                "rows": rows,
            },
            default=str,
        ),
        flush=True,
    )
    assert len(rows) == expected
    if kind == "outage":
        assert all(r["status"] in {"needs_review", "error"} for r in rows)
    else:
        assert (
            rows[0]["status"] == "drafted"
            and rows[0]["task_id"]
            and rows[0]["draft_status"] == "pending"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["send", "check"])
    parser.add_argument("kind", choices=["outage", "recovery", "recovery-repeat"])
    args = parser.parse_args()
    globals()[args.action](args.kind)
