import json
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db
from app.audit import audit
from app.main import app
from app.models import Draft
from app.routers import drafts
from app.routers.pipeline import llm_client
from app.schemas import ClassificationResult
from app.services.llm import MockClient, OllamaClient
from app.services.llm import client as llm_module
from app.tests.test_ai import EMAIL, LABEL
from app.tests.test_drafts import dashboard, new_draft
from app.tests.test_pipeline import api, ingest, post

__all__ = ["api", "dashboard"]


def test_concurrent_send_claim_is_durable(api: TestClient) -> None:
    result = post(api, "process-all", ingest(api)["email_id"])
    draft_id = result["draft_id"]
    with db.SessionLocal.begin() as session:
        session.get(Draft, draft_id).status = "approved"
        audit("system", "test.approved", "drafts", str(draft_id), {}, session=session)

    def claim(number: int) -> bool:
        response = api.post(
            "/pipeline/send-approved",
            json={"draft_id": draft_id, "execution_id": str(number)},
        )
        assert response.status_code == 200
        return response.json()["send"]

    with ThreadPoolExecutor(max_workers=10) as pool:
        assert sum(pool.map(claim, range(20))) == 1
    # A missing SMTP callback must not release the claim, including after a new request.
    assert not claim(100)
    with db.SessionLocal() as session:
        assert session.get(Draft, draft_id).status == "approved"


def test_uncertain_delivery_cannot_be_retried(
    dashboard: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    draft_id = new_draft(dashboard)["draft_id"]

    def timeout_after_claim(url: str, **kwargs: Any) -> httpx.Response:
        assert dashboard.post(
            "/pipeline/send-approved", json={"draft_id": draft_id}
        ).json()["send"]
        raise httpx.ReadTimeout("SMTP outcome unknown")

    monkeypatch.setattr(drafts.httpx, "post", timeout_after_claim)
    assert dashboard.post(f"/drafts/{draft_id}/approve").status_code == 502
    response = dashboard.post(f"/drafts/{draft_id}/retry-send")
    assert response.status_code == 409
    assert "already claimed" in response.json()["detail"]


def test_n8n_connection_retry_has_backoff(
    dashboard: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    draft_id = new_draft(dashboard)["draft_id"]
    delays: list[float] = []
    calls = 0

    def reconnect(url: str, **kwargs: Any) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise httpx.ConnectError("temporarily unavailable")
        return httpx.Response(200, request=httpx.Request("POST", url))

    monkeypatch.setattr(drafts.httpx, "post", reconnect)
    monkeypatch.setattr(drafts, "sleep", delays.append)
    assert dashboard.post(f"/drafts/{draft_id}/approve").status_code == 200
    assert calls == 3 and delays == [0.25, 0.5]


@pytest.mark.parametrize("failure", ["connect", "busy"])
def test_llm_transient_retry_has_backoff(
    monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    calls = 0
    delays: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls < 3:
            if failure == "connect":
                raise httpx.ConnectError("temporarily unavailable", request=request)
            return httpx.Response(503)
        return httpx.Response(200, json={"message": {"content": json.dumps(LABEL)}})

    monkeypatch.setattr(llm_module, "sleep", delays.append)
    client = OllamaClient(transport=httpx.MockTransport(handler))
    assert client.generate_json("system", "user", ClassificationResult) == LABEL
    assert calls == 3 and delays == [0.25, 0.5]


def test_model_timeout_does_not_stop_next_email(api: TestClient) -> None:
    calls = 0

    def timeout(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ReadTimeout("Model timed out", request=request)

    client = OllamaClient(transport=httpx.MockTransport(timeout))
    app.dependency_overrides[llm_client] = lambda: client
    try:
        stalled = post(
            api, "process-all", ingest(api, subject=EMAIL["subject"])["email_id"]
        )
        assert stalled["status"] == "needs_review"
        assert calls == 1  # No repeated minute-long inference after a timeout.
        app.dependency_overrides[llm_client] = lambda: MockClient()
        healthy = post(api, "process-all", ingest(api)["email_id"])
        assert healthy["status"] == "drafted"
    finally:
        app.dependency_overrides[llm_client] = lambda: MockClient()
