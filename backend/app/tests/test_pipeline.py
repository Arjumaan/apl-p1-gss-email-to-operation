import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import db
from app.audit import audit
from app.config import settings
from app.main import app
from app.models import AuditLog, Classification, Draft, Email, Followup, Task
from app.routers.pipeline import llm_client
from app.services import pipeline
from app.services.llm import MockClient
from app.services.rules import DATA_PATH
from app.tests.test_ai import FakeClient
from app.tests.test_database import run_seed

CORPUS = json.loads((DATA_PATH / "sample_emails.json").read_text())
BY_MESSAGE_ID = {row["message_id"]: row for row in CORPUS}


@pytest.mark.parametrize(
    "reply",
    [row for row in CORPUS if row.get("in_reply_to")],
    ids=lambda row: row["key"],
)
def test_corpus_reply_reuses_parent_job_and_reference(
    api: TestClient, reply: dict[str, Any]
) -> None:
    parent = BY_MESSAGE_ID[reply["in_reply_to"]]
    results = []
    for sample in (parent, reply):
        response = api.post("/pipeline/ingest", json=sample)
        assert response.status_code == 200, response.text
        results.append(post(api, "process-all", response.json()["email_id"]))
    assert results[0]["job_id"] == results[1]["job_id"]
    assert results[0]["reference_no"] == results[1]["reference_no"]


@pytest.fixture
def api() -> Any:
    run_seed()
    app.dependency_overrides[llm_client] = lambda: MockClient()
    with TestClient(app, headers={"X-API-Key": settings.api_key}) as client:
        yield client
    app.dependency_overrides.pop(llm_client, None)


def ingest(
    api: TestClient, subject: str = "Please quote freight costs", **kwargs: Any
) -> dict[str, Any]:
    payload = {
        "message_id": f"<{uuid.uuid4().hex}@gss.test>",
        "mailbox": "sales@gss.test",
        "from": "customer@example.test",
        "to": ["sales@gss.test"],
        "subject": subject,
        "body_text": "2 x 20GP machinery from Chennai to Singapore.",
        "received_at": "2026-12-07T08:00:00Z",
        "attachment_names": [],
        **kwargs,
    }
    response = api.post("/pipeline/ingest", json=payload)
    assert response.status_code == 200, response.text
    return {**response.json(), "payload": payload}


def post(api: TestClient, step: str, email_id: int) -> dict[str, Any]:
    response = api.post("/pipeline/" + step, json={"email_id": email_id})
    assert response.status_code == 200, response.text
    return response.json()


def count_rows(session: Any, model: Any, email_id: int) -> int:
    return session.scalar(
        select(func.count()).select_from(model).where(model.email_id == email_id)
    )


def test_ten_email_end_to_end_and_replay(api: TestClient) -> None:
    cases = [
        ("Please quote freight costs", "quotation"),
        ("Container tracking request", "operations"),
        ("Bill of lading correction", "documentation"),
        ("Invoice payment receipt", "finance"),
        ("Customs clearance enquiry", "customs"),
        ("Damaged cargo complaint", "exception"),
        ("Thank you for your assistance", "information"),
        ("Urgent quotation needed", "quotation"),
        ("Shipment booking update", "operations"),
        ("Certificate document request", "documentation"),
    ]
    for subject, category in cases:
        email_id = ingest(api, subject)["email_id"]
        response = post(api, "process-all", email_id)
        assert response["category"] == category
        with db.SessionLocal() as session:
            row = session.get(Email, email_id)
            assert row.job_id is not None
            assert row.status == ("routed" if category == "information" else "drafted")
            assert count_rows(session, Classification, email_id) == 1
            assert count_rows(session, Task, email_id) == (category != "information")
            assert count_rows(session, Draft, email_id) == (category != "information")
            before = session.scalar(select(func.count()).select_from(AuditLog))
            original_job = row.job_id
        for step in ("understand", "reference", "route", "draft", "process-all"):
            post(api, step, email_id)
        with db.SessionLocal() as session:
            assert session.get(Email, email_id).job_id == original_job
            assert session.scalar(select(func.count()).select_from(AuditLog)) == before


def test_reply_reuses_known_reference_after_unknown_reference(api: TestClient) -> None:
    parent = post(api, "process-all", ingest(api, "Document correction")["email_id"])
    child = ingest(
        api,
        f"Re: GSS-DOCS-2026-99999 [{parent['reference_no']}]",
        body_text="Please review the document.",
    )
    post(api, "understand", child["email_id"])
    linked = post(api, "reference", child["email_id"])
    assert linked["job_id"] == parent["job_id"]
    assert linked["reference_no"] == parent["reference_no"]


def test_duplicate_ingest_does_nothing(api: TestClient) -> None:
    row = ingest(api)
    with db.SessionLocal() as session:
        before = session.scalar(select(func.count()).select_from(AuditLog))
    response = api.post(
        "/pipeline/ingest",
        json={
            **row["payload"],
            "mailbox": "unknown@gss.test",
            "body_text": "Changed content",
        },
    )
    assert response.json() == {"email_id": row["email_id"], "duplicate": True}
    with db.SessionLocal() as session:
        assert (
            session.get(Email, row["email_id"]).body_text
            == "2 x 20GP machinery from Chennai to Singapore."
        )
        assert session.scalar(select(func.count()).select_from(AuditLog)) == before


@pytest.mark.parametrize("link", ["in_reply_to", "references", "subject"])
def test_thread_reuses_job(api: TestClient, link: str) -> None:
    original = ingest(api)
    original_result = post(api, "process-all", original["email_id"])
    value = (
        original_result["reference_no"]
        if link == "subject"
        else original["payload"]["message_id"]
    )
    reply = ingest(api, **{link: value})
    reply_result = post(api, "process-all", reply["email_id"])
    assert reply_result["job_id"] == original_result["job_id"]
    assert reply_result["reference_no"] == original_result["reference_no"]


def test_needs_review_stops_pipeline(api: TestClient) -> None:
    app.dependency_overrides[llm_client] = lambda: FakeClient(["invalid"])
    email_id = ingest(api)["email_id"]
    result = post(api, "process-all", email_id)
    assert result["status"] == "needs_review"
    assert post(api, "process-all", email_id)["status"] == "needs_review"
    with db.SessionLocal() as session:
        assert session.get(Email, email_id).job_id is None
        assert count_rows(session, Classification, email_id) == 1
        assert count_rows(session, Task, email_id) == 0
        assert count_rows(session, Draft, email_id) == 0


def test_unexpected_failure_is_persisted_and_recoverable(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: Any) -> None:
        raise RuntimeError("Synthetic failure")

    email_id = ingest(api)["email_id"]
    with monkeypatch.context() as patch:
        patch.setattr(pipeline, "classify", fail)
        response = api.post("/pipeline/understand", json={"email_id": email_id})
    assert response.status_code == 500
    assert "detail" in response.json()
    with db.SessionLocal() as session:
        email = session.get(Email, email_id)
        assert email.status == "error"
        assert email.error_detail
        assert count_rows(session, Classification, email_id) == 0
    assert post(api, "process-all", email_id)["status"] == "drafted"


def test_concurrent_ingest_and_processing_are_idempotent(api: TestClient) -> None:
    original = ingest(api)
    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(
            pool.map(
                lambda _: api.post("/pipeline/ingest", json=original["payload"]),
                range(8),
            )
        )
    assert all(response.json()["duplicate"] for response in responses)
    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(
            pool.map(
                lambda _: api.post(
                    "/pipeline/process-all", json={"email_id": original["email_id"]}
                ),
                range(8),
            )
        )
    assert all(response.status_code == 200 for response in responses)
    assert len({response.json()["job_id"] for response in responses}) == 1
    with db.SessionLocal() as session:
        for model in (Classification, Task, Draft):
            assert count_rows(session, model, original["email_id"]) == 1


def test_approval_required_and_scaled_followups_idempotent(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    email_id = ingest(api)["email_id"]
    result = post(api, "process-all", email_id)
    draft_id = result["draft_id"]
    response = api.post("/pipeline/mark-sent", json={"draft_id": draft_id})
    assert response.status_code == 409
    with db.SessionLocal.begin() as session:
        row = session.get(Draft, draft_id)
        assert row.status == "pending" and row.sent_at is None
        row.status = "approved"
        audit("system", "test.approved", "drafts", str(draft_id), {}, session=session)
    monkeypatch.setattr(settings, "demo_time_scale", 1440)
    response = api.post("/pipeline/mark-sent", json={"draft_id": draft_id})
    assert response.status_code == 200
    assert response.json()["draft_status"] == "sent"
    assert (
        api.post("/pipeline/mark-sent", json={"draft_id": draft_id}).status_code == 409
    )
    with db.SessionLocal() as session:
        row = session.get(Draft, draft_id)
        assert session.get(Email, email_id).status == "done"
        followups = session.scalars(
            select(Followup)
            .where(Followup.job_id == result["job_id"])
            .order_by(Followup.step)
        ).all()
        assert len(followups) == 3
        assert [item.due_at - row.sent_at for item in followups] == [
            timedelta(minutes=value) for value in (2, 5, 10)
        ]


def test_auth_and_out_of_order_requests(api: TestClient) -> None:
    assert (
        api.post(
            "/pipeline/ingest", json={}, headers={"X-API-Key": "wrong"}
        ).status_code
        == 401
    )
    assert api.post("/pipeline/route", json={"email_id": 999999999}).status_code == 404
    email_id = ingest(api)["email_id"]
    assert api.post("/pipeline/route", json={"email_id": email_id}).status_code == 409


def test_sla_and_attachment_storage(api: TestClient) -> None:
    email_id = ingest(api, "Urgent quotation", attachment_names=["synthetic.pdf"])[
        "email_id"
    ]
    result = post(api, "process-all", email_id)
    with db.SessionLocal() as session:
        email = session.get(Email, email_id)
        task = session.get(Task, result["task_id"])
        assert email.has_attachments
        assert task.department == "SALES"
        assert task.due_at - email.received_at == timedelta(minutes=60)


def test_retry_process_all_after_later_failure(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: Any) -> None:
        raise RuntimeError("Synthetic SLA failure")

    email_id = ingest(api)["email_id"]
    with monkeypatch.context() as patch:
        patch.setattr(pipeline, "due_at", fail)
        response = api.post("/pipeline/process-all", json={"email_id": email_id})
    assert response.status_code == 500
    assert post(api, "process-all", email_id)["status"] == "drafted"


def test_concurrent_first_ingest(api: TestClient) -> None:
    payload = {
        "message_id": f"<{uuid.uuid4().hex}@gss.test>",
        "mailbox": "sales@gss.test",
        "subject": "Invoice enquiry",
    }
    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(
            pool.map(lambda _: api.post("/pipeline/ingest", json=payload), range(8))
        )
    assert all(row.status_code == 200 for row in responses)
    assert len({row.json()["email_id"] for row in responses}) == 1
    assert sum(not row.json()["duplicate"] for row in responses) == 1


def test_concurrent_mark_sent_does_not_reset_timestamp(api: TestClient) -> None:
    result = post(api, "process-all", ingest(api)["email_id"])
    draft_id = result["draft_id"]
    with db.SessionLocal.begin() as session:
        session.get(Draft, draft_id).status = "approved"
        audit("system", "test.approved", "drafts", str(draft_id), {}, session=session)
    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(
            pool.map(
                lambda _: api.post("/pipeline/mark-sent", json={"draft_id": draft_id}),
                range(8),
            )
        )
    assert sorted(row.status_code for row in responses) == [200] + [409] * 7
    with db.SessionLocal() as session:
        sent_at = session.get(Draft, draft_id).sent_at
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(
                    AuditLog.action == "pipeline.mark_sent",
                    AuditLog.target_id == str(result["email_id"]),
                )
            )
            == 1
        )
    api.post("/pipeline/mark-sent", json={"draft_id": draft_id})
    with db.SessionLocal() as session:
        assert session.get(Draft, draft_id).sent_at == sent_at
