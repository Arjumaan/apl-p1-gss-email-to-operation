#!/usr/bin/env python3
"""Live verification worker; run `make demo-test ARGS=--yes` on an idle stack.

No TestClient, dependency overrides, process-all fallback, or fake SMTP is used.
The shell controller performs the confirmed reset before this worker runs.
"""

import argparse
import imaplib
import json
import os
import smtplib
import subprocess
import sys
import time
import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from email import policy
from email.parser import BytesParser
from pathlib import Path
from typing import Any

import httpx
from app.config import settings
from app.db import SessionLocal
from app.models import AuditLog, Draft, Email, Job, Task
from sqlalchemy import func, select

DATA = Path(__file__).resolve().parents[1] / "data" / "sample_emails.json"
DEPARTMENTS = {
    "quotation": "SALES",
    "operations": "OPS",
    "documentation": "DOCS",
    "finance": "FIN",
    "customs": "CUS",
    "exception": "EXC",
    "information": "INFO",
}
BASE = "http://127.0.0.1:8000"


def request(
    method: str, path: str, token: str | None = None, body: dict[str, Any] | None = None
) -> httpx.Response:
    headers = (
        {"Authorization": f"Bearer {token}"}
        if token
        else {"X-API-Key": settings.api_key}
    )
    return httpx.request(method, BASE + path, json=body, headers=headers, timeout=20)


def inbox(address: str) -> list[Any]:
    with imaplib.IMAP4(
        os.getenv("IMAP_HOST", "greenmail"),
        int(os.getenv("IMAP_PORT", "3143")),
        timeout=5,
    ) as client:
        client.login(address, "unused")  # GreenMail authentication is disabled.
        assert client.select("INBOX", readonly=True)[0] == "OK"
        status, ids = client.search(None, "ALL")
        assert status == "OK"
        messages = []
        for identifier in ids[0].split():
            status, data = client.fetch(identifier, "(BODY.PEEK[])")
            assert status == "OK"
            raw = next(item[1] for item in data if isinstance(item, tuple))
            messages.append(BytesParser(policy=policy.default).parsebytes(raw))
        return messages


def preflight() -> None:
    assert os.getenv("SMTP_HOST", "greenmail") == "greenmail", (
        "Live rehearsal requires GreenMail SMTP"
    )
    assert os.getenv("IMAP_HOST", "greenmail") == "greenmail", (
        "Live rehearsal requires GreenMail IMAP"
    )
    request("GET", "/health").raise_for_status()
    httpx.get("http://n8n:5678/healthz/readiness", timeout=5).raise_for_status()
    with imaplib.IMAP4(
        os.getenv("IMAP_HOST", "greenmail"),
        int(os.getenv("IMAP_PORT", "3143")),
        timeout=5,
    ) as client:
        client.noop()
    with smtplib.SMTP(
        "greenmail", int(os.getenv("SMTP_PORT", "3025")), timeout=5
    ) as smtp:
        assert smtp.noop()[0] == 250
    print(
        f"Preflight PASS: backend, n8n, SMTP and IMAP reachable; LLM_MODE={settings.llm_mode}",
        flush=True,
    )


def verify(count: int = 10) -> None:
    started = time.monotonic()
    rows = json.loads(DATA.read_text())[:count]
    assert len(rows) == count and count > 0, "Requested sample count is unavailable"
    expected_tasks = sum(
        row["labels"].get("classification", row["labels"])["category"] != "information"
        and not row["labels"].get("expected_needs_review", False)
        for row in rows
    )
    approval_sample = next(
        row
        for row in rows
        if row["labels"].get("classification", row["labels"])["category"] == "quotation"
        and not row["labels"].get("expected_needs_review", False)
    )
    with SessionLocal() as session:
        for model in (Email, Task, Draft, Job):
            assert session.scalar(select(func.count()).select_from(model)) == 0, (
                "Reset was not clean"
            )
    login = request(
        "POST",
        "/auth/login",
        body={"email": "admin@gss.test", "password": "GssDemo123!"},
    )
    login.raise_for_status()
    token = login.json()["token"]
    senders = sorted({row["from"] for row in rows})
    assert all(not inbox(sender) for sender in senders), "Sender inboxes were not empty"
    subprocess.run(
        [
            sys.executable,
            str(Path(__file__).with_name("send_samples.py")),
            "--count",
            str(count),
            "--delay",
            "0.2",
            "--batch-size",
            "4",
        ],
        check=True,
    )
    deadline = time.monotonic() + (180 if settings.llm_mode == "mock" else 900)
    emails: list[dict[str, Any]] = []
    while time.monotonic() < deadline:
        response = request("GET", "/emails?limit=100", token)
        response.raise_for_status()
        emails = response.json()
        if len(emails) == count and all(
            item["status"] in {"drafted", "needs_review", "error"}
            or (item["status"] == "routed" and item.get("category") == "information")
            for item in emails
        ):
            break
        time.sleep(1)
    assert len(emails) == count, (
        f"IMAP ingestion incomplete: {[(e['message_id'], e['status']) for e in emails]}"
    )
    details = {
        item["message_id"]: request("GET", f"/emails/{item['id']}", token).json()
        for item in emails
    }
    departments: Counter[str] = Counter()
    for sample in rows:
        detail = details[sample["message_id"]]
        labels = sample["labels"].get("classification", sample["labels"])
        category = labels["category"]
        if sample["labels"].get("expected_needs_review", False):
            assert detail["status"] == "needs_review", detail
            assert detail["task"] is None and detail["draft"] is None
            continue
        assert detail["classification"]["category"] == category, detail
        if category == "information":
            assert detail["task"] is None and detail["draft"] is None
            assert detail["status"] == "routed"
        else:
            assert detail["status"] == "drafted", detail
            assert detail["task"]["department"] == DEPARTMENTS[category], detail
            assert detail["draft"]["status"] == "pending", detail
            departments[DEPARTMENTS[category]] += 1
    for sample in rows:
        parent = sample.get("in_reply_to")
        if parent and parent in details:
            assert (
                details[sample["message_id"]]["job"]["id"]
                == details[parent]["job"]["id"]
            ), "Thread did not reuse its reference"
    assert sum(departments.values()) == expected_tasks
    # Inspect actual recipient inboxes and the database, not just HTTP responses.
    assert sum(len(inbox(sender)) for sender in senders) == 0, (
        "Unapproved reply was delivered"
    )
    with SessionLocal() as session:
        assert (
            session.scalar(
                select(func.count()).select_from(Draft).where(Draft.status != "pending")
            )
            == 0
        )
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.action == "draft.delivery_claimed")
            )
            == 0
        )
    first = details[approval_sample["message_id"]]
    draft_id = first["draft"]["id"]
    assert (
        request("POST", "/pipeline/mark-sent", body={"draft_id": draft_id}).status_code
        == 409
    )
    assert (
        request(
            "POST", "/pipeline/send-approved", body={"draft_id": draft_id}
        ).status_code
        == 409
    )
    print(
        f"PASS: {count} ingested, departments={dict(sorted(departments.items()))}, {expected_tasks} pending drafts, 0 outgoing replies; pending send blocked",
        flush=True,
    )
    # Exercise SMTP deduplication through WF1, not a direct ingest shortcut.
    subprocess.run(
        [
            sys.executable,
            str(Path(__file__).with_name("send_samples.py")),
            "--only-id",
            rows[0]["id"],
        ],
        check=True,
    )
    time.sleep(3)
    assert len(request("GET", "/emails?limit=100", token).json()) == count
    reply_body = (
        "Thank you for your enquiry. We are reviewing your enquiry.\n\nGSS Sales Team"
    )
    request(
        "PATCH", f"/drafts/{draft_id}", token, {"edited_body": reply_body}
    ).raise_for_status()
    approved = request("POST", f"/drafts/{draft_id}/approve", token)
    assert approved.status_code == 200, approved.text
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        draft = request("GET", f"/emails/{first['id']}", token).json()["draft"]
        if draft["status"] == "sent" and len(inbox(approval_sample["from"])) == 1:
            break
        time.sleep(0.5)
    assert draft["status"] == "sent", draft
    message = inbox(approval_sample["from"])[0]
    assert first["job"]["reference_no"] in message["Subject"]
    assert message["Subject"].startswith("Re: ")
    assert message["To"] == approval_sample["from"]
    assert reply_body in message.get_body(
        preferencelist=("plain",)
    ).get_content().replace("\r\n", "\n")
    assert (
        request("POST", f"/drafts/{draft_id}/approve", token).json()["status"] == "sent"
    )
    assert request("POST", f"/drafts/{draft_id}/retry-send", token).status_code == 409
    assert (
        request("POST", "/pipeline/mark-sent", body={"draft_id": draft_id}).status_code
        == 409
    )

    # Concurrent real webhook replays must all bypass SMTP.
    def replay(_: int) -> int:
        return httpx.post(
            settings.n8n_send_webhook_url,
            json={"draft_id": draft_id},
            headers={"X-API-Key": settings.api_key},
            timeout=20,
        ).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert all(code == 200 for code in pool.map(replay, range(8)))
    time.sleep(2)
    assert sum(len(inbox(sender)) for sender in senders) == 1, (
        "Duplicate reply detected"
    )
    with SessionLocal() as session:
        assert (
            session.scalar(
                select(func.count()).select_from(Task).where(Task.email_id.is_not(None))
            )
            == expected_tasks
        )
        assert session.scalar(select(func.count()).select_from(Draft)) == expected_tasks
        claims = session.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.action == "draft.delivery_claimed")
        )
        assert claims == 1, f"Expected one SMTP claim, got {claims}"
    print(
        "PASS: edited approval delivered 1 GreenMail reply with reference; repeat approval, retry, callback and 8 concurrent webhook replays produced 0 extra replies",
        flush=True,
    )
    print(
        f"DEMO E2E PASS ({settings.llm_mode}, {time.monotonic() - started:.2f}s)",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--preflight", action="store_true")
    group.add_argument("--verify", action="store_true")
    parser.add_argument("--count", type=int, default=10)
    args = parser.parse_args()
    try:
        preflight() if args.preflight else verify(args.count)
    except (AssertionError, httpx.HTTPError, OSError) as error:
        print(f"DEMO E2E FAIL: {error}", file=sys.stderr)
        traceback.print_exc()
        sys.exit(1)
