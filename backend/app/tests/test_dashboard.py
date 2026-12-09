from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import db
from app.config import settings
from app.main import app
from app.models import AuditLog, Draft, Email, Task
from app.routers.pipeline import llm_client
from app.tests.test_ai import FakeClient
from app.tests.test_pipeline import api, ingest, post

__all__ = ["api"]


def test_failed_regeneration_invalidates_stale_reply(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    login(api)
    row = processed(api)
    monkeypatch.setitem(
        app.dependency_overrides, llm_client, lambda: FakeClient(["invalid JSON"])
    )
    response = api.patch(
        f"/emails/{row['email_id']}/category", json={"category": "documentation"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "needs_review"
    assert response.json()["draft"]["status"] == "rejected"
    assert api.post(f"/drafts/{row['draft_id']}/approve").status_code == 409


def login(client: TestClient, role: str = "staff") -> str:
    address = "sales.manager@gss.test" if role == "manager" else "sales.staff@gss.test"
    result = client.post(
        "/auth/login", json={"email": address, "password": "GssDemo123!"}
    )
    assert result.status_code == 200
    token = result.json()["token"]
    client.headers["Authorization"] = "Bearer " + token
    return token


def processed(client: TestClient) -> dict[str, Any]:
    return post(client, "process-all", ingest(client)["email_id"])


def test_dashboard_authentication_and_task_actions(api: TestClient) -> None:
    for path in ("/tasks", "/emails", "/stats/overview", "/settings"):
        assert api.get(path).status_code == 401
    login(api)
    row = processed(api)
    task_id = row["task_id"]
    detail = api.get(f"/emails/{row['email_id']}").json()
    assert detail["job"]["reference_no"] == row["reference_no"]
    assert detail["classification"]["category"] == "quotation"
    assert detail["draft"]["status"] == "pending"
    assert any(
        t["id"] == task_id and t["reference_no"]
        for t in api.get("/tasks?department=SALES").json()
    )
    assert (
        api.patch(f"/tasks/{task_id}", json={"status": "in_progress"}).json()["status"]
        == "in_progress"
    )
    completed = api.patch(f"/tasks/{task_id}", json={"status": "done"}).json()
    assert completed["completed_at"]
    assert (
        api.patch(f"/tasks/{task_id}", json={"status": "done"}).json()["completed_at"]
        == completed["completed_at"]
    )
    assert api.patch(f"/tasks/{task_id}", json={"status": None}).status_code == 422
    assert api.patch(f"/tasks/{task_id}", json={"owner_user_id": -1}).status_code == 422
    with db.SessionLocal() as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(
                    AuditLog.action == "task.updated",
                    AuditLog.target_id == str(task_id),
                )
            )
            == 2
        )


def test_review_correction_resumes_idempotently(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    login(api)
    monkeypatch.setattr(settings, "confidence_threshold", 1.0)
    email_id = ingest(api, "Please advise about this enquiry")["email_id"]
    assert post(api, "process-all", email_id)["status"] == "needs_review"
    assert any(
        e["id"] == email_id for e in api.get("/emails?status=needs_review").json()
    )
    monkeypatch.setattr(settings, "confidence_threshold", 0.65)
    result = api.patch(f"/emails/{email_id}/category", json={"category": "quotation"})
    assert result.status_code == 200, result.text
    detail = result.json()
    assert detail["status"] == "drafted"
    assert detail["classification"]["corrected_category"] == "quotation"
    assert detail["task"]["department"] == "SALES"
    assert detail["draft"]["status"] == "pending"
    repeat = api.patch(
        f"/emails/{email_id}/category", json={"category": "quotation"}
    ).json()
    assert repeat["draft"]["id"] == detail["draft"]["id"]
    assert repeat["task"]["id"] == detail["task"]["id"]
    assert not any(
        e["id"] == email_id for e in api.get("/emails?status=needs_review").json()
    )


def test_wrong_category_reroutes_and_regenerates_without_new_reference(
    api: TestClient,
) -> None:
    login(api)
    row = processed(api)
    result = api.patch(
        f"/emails/{row['email_id']}/category", json={"category": "documentation"}
    )
    assert result.status_code == 200, result.text
    detail = result.json()
    assert detail["task"]["department"] == "DOCS"
    assert detail["job"]["reference_no"] == row["reference_no"]
    assert detail["draft"]["id"] == row["draft_id"]
    assert detail["draft"]["body"].endswith("GSS Documentation Team")
    result = api.patch(
        f"/emails/{row['email_id']}/category", json={"category": "information"}
    ).json()
    assert result["task"] is None
    assert result["draft"] is None
    assert result["status"] == "routed"


@pytest.mark.parametrize("status", ["approved", "sent"])
def test_approved_or_sent_email_cannot_be_reclassified(
    api: TestClient, status: str
) -> None:
    login(api)
    row = processed(api)
    with db.SessionLocal.begin() as session:
        session.get(Draft, row["draft_id"]).status = status
    assert (
        api.patch(
            f"/emails/{row['email_id']}/category", json={"category": "finance"}
        ).status_code
        == 409
    )


def test_manager_stats_and_readonly_settings(api: TestClient) -> None:
    login(api)
    row = processed(api)
    assert api.get("/stats/overview").status_code == 403
    assert api.post("/branch-screen/token", json={}).status_code == 403
    login(api, "manager")
    now = datetime.now(UTC)
    with db.SessionLocal.begin() as session:
        email = session.get(Email, row["email_id"])
        email.received_at = now - timedelta(minutes=25)
        draft = session.get(Draft, row["draft_id"])
        draft.status, draft.sent_at = "sent", now
    stats = api.get("/stats/overview")
    assert stats.status_code == 200, stats.text
    data = stats.json()
    assert set(data["by_department"]) == {
        "SALES",
        "OPS",
        "DOCS",
        "FIN",
        "CUS",
        "EXC",
        "INFO",
    }
    assert data["pending"] >= 1
    assert data["overdue"] == len(data["overdue_tasks"])
    assert data["average_response_minutes"] is not None
    config = api.get("/settings").json()
    assert len(config["mailboxes"]) == 3
    assert len(config["sla_rules"]) == 12
    assert "<DEPT>" in config["reference_format"]
    assert api.patch("/settings", json={}).status_code == 405


def test_scoped_branch_token_is_read_only_and_completed_today(api: TestClient) -> None:
    user_token = login(api, "manager")
    assert api.post("/branch-screen/token", json={"department": ""}).status_code == 422
    row = processed(api)
    task_id = row["task_id"]
    api.patch(f"/tasks/{task_id}", json={"status": "done"})
    token_response = api.post("/branch-screen/token", json={"department": "SALES"})
    assert token_response.status_code == 200, token_response.text
    token = token_response.json()["token"]
    api.headers.pop("Authorization")
    response = api.get("/branch-screen", params={"token": token})
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    feed = response.json()
    assert any(task["id"] == task_id for task in feed["completed_today"])
    for group in ("urgent", "pending", "completed_today"):
        for task in feed[group]:
            assert task["department"] == "SALES"
            assert (
                "body_text" not in task
                and "email_id" not in task
                and "customer_name" not in task
            )
    assert api.get("/branch-screen", params={"token": user_token}).status_code == 401
    expired = jwt.encode(
        {
            "sub": "branch-display",
            "scope": "branch:read",
            "department": None,
            "iat": 1,
            "exp": 2,
        },
        settings.jwt_secret,
        algorithm="HS256",
    )
    assert api.get("/branch-screen", params={"token": expired}).status_code == 401
    api.headers["Authorization"] = "Bearer " + token
    assert api.get("/tasks").status_code == 401
    assert api.get("/emails").status_code == 401
    assert api.patch(f"/tasks/{task_id}", json={"status": "open"}).status_code == 401
    assert api.post(f"/drafts/{row['draft_id']}/approve").status_code == 401
    api.headers["Authorization"] = "Bearer " + user_token
    token = api.post("/branch-screen/token", json={}).json()["token"]
    assert api.get("/branch-screen", params={"token": token}).status_code == 200
    with db.SessionLocal.begin() as session:
        session.get(Task, task_id).completed_at = datetime.now(UTC) - timedelta(days=2)
    assert all(
        task["id"] != task_id
        for task in api.get("/branch-screen", params={"token": token}).json()[
            "completed_today"
        ]
    )
