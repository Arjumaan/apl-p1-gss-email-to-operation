from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db
from app.config import settings
from app.models import AuditLog, Draft
from app.routers import drafts
from app.services.reply import reply_subject
from app.tests.test_pipeline import api, ingest, post

__all__ = ["api"]


@pytest.fixture
def dashboard(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> Generator[TestClient, None, None]:
    login = api.post(
        "/auth/login", json={"email": "sales.staff@gss.test", "password": "GssDemo123!"}
    )
    assert login.status_code == 200
    api.headers["Authorization"] = "Bearer " + login.json()["token"]

    def unexpected_send(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("Unapproved draft reached the outbound HTTP send path")

    monkeypatch.setattr(drafts.httpx, "post", unexpected_send)
    yield api


def new_draft(client: TestClient) -> dict[str, Any]:
    return post(
        client, "process-all", ingest(client, "Quote for synthetic freight")["email_id"]
    )


def delivered(client: TestClient, calls: list[dict[str, Any]]) -> Any:
    def send(
        url: str, *, json: dict[str, Any], headers: dict[str, str], timeout: int
    ) -> httpx.Response:
        assert url == settings.n8n_send_webhook_url
        assert timeout == 10
        assert headers["X-API-Key"] == settings.api_key
        assert set(json) == {"draft_id", "to", "subject", "body"}
        with db.SessionLocal() as session:
            assert session.get(Draft, json["draft_id"]).status == "approved"
        calls.append(json)
        response = client.post(
            "/pipeline/mark-sent", json={"draft_id": json["draft_id"]}
        )
        assert response.status_code == 200, response.text
        return httpx.Response(
            200, json=response.json(), request=httpx.Request("POST", url)
        )

    return send


def test_list_edit_and_reject(dashboard: TestClient) -> None:
    result = new_draft(dashboard)
    draft_id = result["draft_id"]
    listed = dashboard.get("/drafts").json()
    assert any(row["id"] == draft_id and row["status"] == "pending" for row in listed)
    assert dashboard.get("/drafts?status=invalid").status_code == 422
    assert (
        dashboard.patch(
            f"/drafts/{draft_id}", json={"edited_body": "Human edited body"}
        ).status_code
        == 200
    )
    assert (
        dashboard.patch(
            f"/drafts/{draft_id}", json={"status": "approved", "edited_body": "x"}
        ).status_code
        == 422
    )
    assert dashboard.post(f"/drafts/{draft_id}/reject").json()["status"] == "rejected"
    assert dashboard.post(f"/drafts/{draft_id}/reject").status_code == 200
    assert (
        dashboard.patch(
            f"/drafts/{draft_id}", json={"edited_body": "changed"}
        ).status_code
        == 409
    )
    assert any(
        row["id"] == draft_id for row in dashboard.get("/drafts?status=rejected").json()
    )
    with db.SessionLocal() as session:
        actions = session.scalars(
            select(AuditLog.action).where(
                AuditLog.target_type == "drafts", AuditLog.target_id == str(draft_id)
            )
        ).all()
        assert actions.count("draft.rejected") == 1
        assert actions.count("draft.edited") == 1


def test_approve_edited_reply_and_subject(
    dashboard: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = new_draft(dashboard)
    draft_id = result["draft_id"]
    dashboard.patch(
        f"/drafts/{draft_id}", json={"edited_body": "Reviewed reply\n\nGSS Sales Team"}
    )
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(drafts.httpx, "post", delivered(dashboard, calls))
    response = dashboard.post(f"/drafts/{draft_id}/approve")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "sent"
    assert body["approved_by"] is not None and body["approved_at"] is not None
    assert calls[0]["to"] == "customer@example.test"
    assert (
        calls[0]["subject"]
        == f"Re: Quote for synthetic freight [{result['reference_no']}]"
    )
    assert calls[0]["body"] == "Reviewed reply\n\nGSS Sales Team"
    assert dashboard.post(f"/drafts/{draft_id}/approve").status_code == 200
    assert len(calls) == 1
    assert (
        dashboard.patch(
            f"/drafts/{draft_id}", json={"edited_body": "late edit"}
        ).status_code
        == 409
    )
    assert dashboard.post(f"/drafts/{draft_id}/reject").status_code == 409


@pytest.mark.parametrize("failure", ["connection", "timeout", "http"])
def test_failed_send_stays_approved_then_explicit_retry(
    dashboard: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    result = new_draft(dashboard)
    draft_id = result["draft_id"]

    def unavailable(url: str, **kwargs: Any) -> httpx.Response:
        if failure == "connection":
            raise httpx.ConnectError("Synthetic connection failure")
        if failure == "timeout":
            raise httpx.ReadTimeout("Synthetic timeout")
        return httpx.Response(500, request=httpx.Request("POST", url))

    monkeypatch.setattr(drafts.httpx, "post", unavailable)
    response = dashboard.post(f"/drafts/{draft_id}/approve")
    assert response.status_code == 502
    assert "approved" in response.json()["detail"]
    with db.SessionLocal() as session:
        row = session.get(Draft, draft_id)
        assert row.status == "approved" and row.sent_at is None
        approval = (row.approved_at, row.approved_by)
    assert dashboard.post(f"/drafts/{draft_id}/approve").json()["status"] == "approved"
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(drafts.httpx, "post", delivered(dashboard, calls))
    assert dashboard.post(f"/drafts/{draft_id}/retry-send").json()["status"] == "sent"
    with db.SessionLocal() as session:
        row = session.get(Draft, draft_id)
        assert (row.approved_at, row.approved_by) == approval
    assert len(calls) == 1


@pytest.mark.parametrize("state", ["pending", "rejected"])
def test_unapproved_draft_cannot_bypass_send_guards(
    dashboard: TestClient, state: str
) -> None:
    result = new_draft(dashboard)
    draft_id = result["draft_id"]
    if state == "rejected":
        assert dashboard.post(f"/drafts/{draft_id}/reject").status_code == 200
        assert dashboard.post(f"/drafts/{draft_id}/approve").status_code == 409
    assert dashboard.post(f"/drafts/{draft_id}/retry-send").status_code == 409
    assert (
        dashboard.post(
            "/pipeline/send-approved", json={"draft_id": draft_id}
        ).status_code
        == 409
    )
    assert (
        dashboard.post("/pipeline/mark-sent", json={"draft_id": draft_id}).status_code
        == 409
    )
    with db.SessionLocal() as session:
        row = session.get(Draft, draft_id)
        assert row.status == state and row.sent_at is None


def test_draft_endpoints_require_jwt(api: TestClient) -> None:
    draft_id = new_draft(api)["draft_id"]
    assert api.get("/drafts").status_code == 401
    assert (
        api.patch(f"/drafts/{draft_id}", json={"edited_body": "x"}).status_code == 401
    )
    for path in ("approve", "reject", "retry-send"):
        assert api.post(f"/drafts/{draft_id}/{path}").status_code == 401


def test_empty_edit_falls_back_and_sent_draft_cannot_retry(
    dashboard: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # An empty edit clears the override and falls back to the generated body.
    result = new_draft(dashboard)
    draft_id = result["draft_id"]
    original = dashboard.patch(f"/drafts/{draft_id}", json={"edited_body": ""}).json()[
        "body"
    ]
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(drafts.httpx, "post", delivered(dashboard, calls))
    assert dashboard.post(f"/drafts/{draft_id}/approve").status_code == 200
    assert calls[0]["body"] == original
    assert dashboard.post(f"/drafts/{draft_id}/retry-send").status_code == 409
    assert (
        dashboard.post("/pipeline/mark-sent", json={"draft_id": draft_id}).status_code
        == 409
    )


def test_concurrent_approval_dispatches_once(
    dashboard: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = new_draft(dashboard)
    draft_id = result["draft_id"]
    entered, release = Event(), Event()
    calls: list[dict[str, Any]] = []
    send = delivered(dashboard, calls)

    def waiting_send(*args: Any, **kwargs: Any) -> httpx.Response:
        entered.set()
        assert release.wait(10)
        return send(*args, **kwargs)

    monkeypatch.setattr(drafts.httpx, "post", waiting_send)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(dashboard.post, f"/drafts/{draft_id}/approve")
        try:
            assert entered.wait(10)
            assert dashboard.post(f"/drafts/{draft_id}/approve").status_code == 409
            assert dashboard.post(f"/drafts/{draft_id}/retry-send").status_code == 409
        finally:
            release.set()
        assert first.result(timeout=15).status_code == 200
    assert len(calls) == 1


@pytest.mark.parametrize(
    "original", ["Booking request", "Re: Booking request", "RE: Re: Booking request"]
)
def test_subject_has_one_reply_prefix(original: str) -> None:
    assert (
        reply_subject(original, "GSS-OPS-2026-00001")
        == "Re: Booking request [GSS-OPS-2026-00001]"
    )


def test_existing_reference_is_not_duplicated() -> None:
    original = "Re: Booking [GSS-OPS-2026-00001]"
    assert reply_subject(original, "GSS-OPS-2026-00001") == original
