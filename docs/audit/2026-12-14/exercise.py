"""Audit-only live API/SQL/IMAP checks. Does not alter application code."""

import argparse
import json
import time
from email import policy
from email.parser import BytesParser
from imaplib import IMAP4
from pathlib import Path
from typing import Any

import httpx
from app.config import settings
from app.db import SessionLocal
from sqlalchemy import text

ROOT = Path("/workspace")
ROWS = json.loads((ROOT / "data/sample_emails.json").read_text())
BASE = "http://backend:8000"
KEY = {"X-API-Key": settings.api_key}


def req(
    path: str,
    body: dict[str, Any] | None = None,
    jwt: bool = False,
    method: str = "POST",
) -> httpx.Response:
    headers = AUTH if jwt else KEY
    r = httpx.request(method, BASE + path, json=body, headers=headers, timeout=180)
    return r


def sql(statement: str) -> list[dict[str, Any]]:
    with SessionLocal() as s:
        return [dict(r) for r in s.execute(text(statement)).mappings()]


def counts() -> dict[str, int]:
    return {
        table: sql(f"select count(*) as n from {table}")[0]["n"]
        for table in ("emails", "jobs", "tasks", "drafts")
    }


def inbox(address: str) -> list[Any]:
    with IMAP4("greenmail", 3143, timeout=10) as c:
        c.login(address, "unused")
        c.select("INBOX", readonly=True)
        result = []
        for identifier in c.search(None, "ALL")[1][0].split():
            data = c.fetch(identifier, "(BODY.PEEK[])")[1]
            raw = next(item[1] for item in data if isinstance(item, tuple))
            result.append(BytesParser(policy=policy.default).parsebytes(raw))
        return result


def emit(name: str, value: Any) -> None:
    print(name + " " + json.dumps(value, default=str), flush=True)


def snapshot() -> None:
    deadline = time.monotonic() + 300
    while True:
        state = sql(
            "select status,count(*) as n from emails group by status order by status"
        )
        total = sum(x["n"] for x in state)
        active = sum(x["n"] for x in state if x["status"] in ("new", "understood"))
        if total >= 100 and active == 0:
            break
        if time.monotonic() > deadline:
            break
        emit("WAIT_QUEUE", {"total": total, "active": active})
        time.sleep(5)
    emit("EMAIL_STATUSES", state)
    emit(
        "TASKS_PER_DEPARTMENT",
        sql(
            "select department,count(*) as n from tasks group by department order by department"
        ),
    )
    emit(
        "DRAFT_STATUSES",
        sql("select status,count(*) as n from drafts group by status order by status"),
    )
    emit("COUNTS", counts())
    emit(
        "ERROR_EMAILS",
        sql("select message_id,error_detail from emails where status='error'"),
    )
    emit(
        "UNEXPLAINED_MISSING_TASKS",
        sql(
            "select e.message_id,c.category,e.status from emails e join classifications c on c.email_id=e.id left join tasks t on t.email_id=e.id where coalesce(c.corrected_category,c.category) in ('quotation','operations','documentation','finance','customs','exception') and t.id is null"
        ),
    )
    records = sql(
        "select e.message_id,e.id,e.in_reply_to,e.status,e.job_id,j.reference_no,c.category,c.confidence,t.id as task_id from emails e left join jobs j on j.id=e.job_id left join classifications c on c.email_id=e.id left join tasks t on t.email_id=e.id order by e.id"
    )
    by_id = {r["message_id"]: r for r in records}
    threads = []
    for sample in ROWS:
        if sample.get("in_reply_to"):
            child = by_id.get(sample["message_id"], {})
            parent = by_id.get(sample["in_reply_to"], {})
            good = bool(
                child.get("job_id")
                and child.get("job_id") == parent.get("job_id")
                and child.get("reference_no") == parent.get("reference_no")
            )
            threads.append(
                {
                    "id": sample["id"],
                    "parent_message_id": sample["in_reply_to"],
                    "reply_job": child.get("job_id"),
                    "parent_job": parent.get("job_id"),
                    "reply_reference": child.get("reference_no"),
                    "parent_reference": parent.get("reference_no"),
                    "pass": good,
                }
            )
    emit("THREADS", threads)
    emit(
        "REVIEW_EXPECTATIONS",
        [
            {
                "id": s["id"],
                "expected_review": s["labels"].get("expected_needs_review", False),
                "status": by_id.get(s["message_id"], {}).get("status"),
            }
            for s in ROWS
            if s["labels"].get("expected_needs_review")
        ],
    )
    emit(
        "LABEL_REQUIRES_TASK_BUT_NONE",
        [
            {
                "id": s["id"],
                "category": s["labels"]["category"],
                "status": by_id.get(s["message_id"], {}).get("status"),
                "expected_review": s["labels"].get("expected_needs_review", False),
            }
            for s in ROWS
            if s["labels"]["category"] != "information"
            and not by_id.get(s["message_id"], {}).get("task_id")
        ],
    )
    (ROOT / "docs/audit/2026-12-14/pipeline-rows.json").write_text(
        json.dumps(records, default=str, indent=2)
    )


def duplicates() -> None:
    before = counts()
    results = []
    for sample in ROWS[:5]:
        payload = {
            "message_id": sample["message_id"],
            "mailbox": sample["mailbox"],
            "from": sample["from"],
            "to": [sample["mailbox"]],
            "subject": sample["subject"],
            "body_text": sample["body"],
            "in_reply_to": sample.get("in_reply_to"),
            "received_at": sample["received_at"],
            "attachment_names": sample["attachment_names"],
        }
        r = req("/pipeline/ingest", payload)
        r.raise_for_status()
        result = r.json()
        assert result["duplicate"] is True
        codes = []
        for iteration in range(2):
            for step in ("understand", "reference", "route", "draft", "process-all"):
                r = req("/pipeline/" + step, {"email_id": result["email_id"]})
                codes.append([iteration + 1, step, r.status_code])
                assert r.status_code == 200, r.text
        results.append(
            {"id": sample["id"], "duplicate": result["duplicate"], "steps": codes}
        )
    after = counts()
    emit(
        "DUPLICATE_COUNTS",
        {"before": before, "after": after, "unchanged": before == after},
    )
    emit("DUPLICATE_REQUESTS", results)
    assert before == after


def find(identifier: str) -> tuple[dict[str, Any], dict[str, Any]]:
    sample = next(s for s in ROWS if s["id"] == identifier)
    record = sql(
        "select e.id,e.job_id,j.reference_no,d.id as draft_id from emails e join drafts d on d.email_id=e.id join jobs j on j.id=e.job_id where e.message_id='"
        + sample["message_id"]
        + "'"
    )[0]
    return sample, record


def approval() -> None:
    pending, p = find("S005")
    _rejected, r = find("S006")
    recipients = sorted({s["from"] for s in ROWS})
    before = sum(len(inbox(a)) for a in recipients)
    assert before == 0, before
    z = req(f"/drafts/{r['draft_id']}/reject", jwt=True)
    z.raise_for_status()
    outcomes = []
    for state, record in (("pending", p), ("rejected", r)):
        draft_id = record["draft_id"]
        for endpoint, body, jwt, method in [
            (f"/drafts/{draft_id}/retry-send", None, True, "POST"),
            ("/pipeline/send-approved", {"draft_id": draft_id}, False, "POST"),
            ("/pipeline/mark-sent", {"draft_id": draft_id}, False, "POST"),
            (
                f"/drafts/{draft_id}",
                {"status": "sent", "edited_body": "Bypass must fail"},
                True,
                "PATCH",
            ),
        ]:
            response = req(endpoint, body, jwt, method)
            assert response.status_code in (409, 422), (endpoint, response.text)
            outcomes.append(
                {"state": state, "endpoint": endpoint, "status": response.status_code}
            )
        response = httpx.post(BASE + f"/drafts/{draft_id}/approve", timeout=10)
        assert response.status_code == 401
        outcomes.append(
            {
                "state": state,
                "endpoint": "approve without JWT",
                "status": response.status_code,
            }
        )
        if state == "rejected":
            response = req(f"/drafts/{draft_id}/approve", jwt=True)
            assert response.status_code == 409
            outcomes.append(
                {
                    "state": state,
                    "endpoint": "approve rejected with JWT",
                    "status": response.status_code,
                }
            )
        response = httpx.post(
            settings.n8n_send_webhook_url,
            json={
                "draft_id": draft_id,
                "to": "forged@example.test",
                "subject": "Bypass",
                "body": "Must not send",
            },
            headers=KEY,
            timeout=30,
        )
        assert response.status_code >= 400, response.text
        outcomes.append(
            {
                "state": state,
                "endpoint": "n8n send-approved-reply webhook",
                "status": response.status_code,
                "response": response.text[:250],
            }
        )
    time.sleep(2)
    after = sum(len(inbox(a)) for a in recipients)
    assert after == 0, after
    emit("UNAPPROVED_ATTEMPTS", outcomes)
    emit("UNAPPROVED_REPLIES", {"before": before, "after": after})
    response = req(f"/drafts/{p['draft_id']}/approve", jwt=True)
    response.raise_for_status()
    messages = inbox(pending["from"])
    assert len(messages) == 1, len(messages)
    assert p["reference_no"] in messages[0]["Subject"]
    emit(
        "APPROVED_DELIVERY",
        {
            "id": "S005",
            "draft_id": p["draft_id"],
            "status": response.json()["status"],
            "recipient": pending["from"],
            "replies": len(messages),
            "subject": str(messages[0]["Subject"]),
            "reference": p["reference_no"],
            "approved_at": response.json()["approved_at"],
        },
    )


def scheduler() -> None:
    def state() -> dict[str, Any]:
        return {
            "escalated_tasks": sql("select count(*) as n from tasks where escalated")[
                0
            ]["n"],
            "followup_tasks": sql(
                "select count(*) as n from tasks where email_id is null and title like 'Follow up on quotation %'"
            )[0]["n"],
            "followups": sql(
                "select job_id,step,status,due_at from followups order by job_id,step"
            ),
        }

    assert settings.demo_time_scale == 1440
    start = state()
    emit("SCHEDULER_BEFORE", start)
    began = time.monotonic()
    for n in range(6):
        time.sleep(30)
        emit("SCHEDULER_WAIT", {"elapsed_seconds": round(time.monotonic() - began)})
    end = state()
    emit("SCHEDULER_AFTER", end)
    emit(
        "SCHEDULER_DELTA",
        {key: end[key] - start[key] for key in ("escalated_tasks", "followup_tasks")},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode", choices=["snapshot", "duplicates", "approval", "scheduler"]
    )
    args = parser.parse_args()
    login = httpx.post(
        BASE + "/auth/login",
        json={"email": "admin@gss.test", "password": "GssDemo123!"},
    )
    login.raise_for_status()
    AUTH = {"Authorization": "Bearer " + login.json()["token"]}
    globals()[args.mode]()
