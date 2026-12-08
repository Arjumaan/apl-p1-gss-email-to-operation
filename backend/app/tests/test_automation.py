from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import db
from app.audit import audit
from app.models import Draft, Email, Followup, Task, User
from app.tests.test_pipeline import api, ingest, post

__all__ = ["api"]


def test_imap_mapping_and_missing_message_id(api: TestClient) -> None:
    response = api.post(
        "/pipeline/map-email",
        json={
            "mailbox": "ops@gss.test",
            "attachment_names": ["synthetic.pdf"],
            "raw": {
                "from": "Demo Customer <customer@example.test>",
                "to": "Ops <ops@gss.test>",
                "subject": "Tracking request",
                "textPlain": "Please check shipment status.",
                "date": "Tue, 08 Dec 2026 12:00:00 +0530",
                "metadata": {
                    "message-id": "<mapping@gss.test>",
                    "in-reply-to": "<parent@gss.test>",
                },
            },
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["mailbox_address"] == "ops@gss.test"
    assert body["from_addr"] == "customer@example.test"
    assert body["to_addrs"] == ["ops@gss.test"]
    assert body["in_reply_to"] == "<parent@gss.test>"
    assert body["attachment_names"] == ["synthetic.pdf"]
    assert (
        api.post(
            "/pipeline/map-email", json={"mailbox": "ops@gss.test", "raw": {}}
        ).status_code
        == 422
    )


def test_send_guard_uses_stored_approved_content(api: TestClient) -> None:
    result = post(api, "process-all", ingest(api)["email_id"])
    draft_id = result["draft_id"]
    assert (
        api.post("/pipeline/send-approved", json={"draft_id": draft_id}).status_code
        == 409
    )
    with db.SessionLocal.begin() as session:
        draft = session.get(Draft, draft_id)
        draft.status = "rejected"
        audit("system", "test.rejected", "drafts", str(draft_id), {}, session=session)
    assert (
        api.post("/pipeline/send-approved", json={"draft_id": draft_id}).status_code
        == 409
    )
    with db.SessionLocal.begin() as session:
        draft = session.get(Draft, draft_id)
        draft.status = "approved"
        draft.edited_body = "Approved synthetic reply"
        audit("system", "test.approved", "drafts", str(draft_id), {}, session=session)
    response = api.post(
        "/pipeline/send-approved",
        json={
            "draft_id": draft_id,
            "execution_id": "synthetic-send",
            "to": "ignored@example.test",
        },
    )
    assert response.status_code == 200
    assert response.json()["from"] == "sales@gss.test"
    assert response.json()["to"] == "customer@example.test"
    assert response.json()["body"] == "Approved synthetic reply"
    api.post("/pipeline/mark-sent", json={"draft_id": draft_id})
    assert (
        api.post("/pipeline/send-approved", json={"draft_id": draft_id}).json()["send"]
        is False
    )


def test_error_workflow_links_email_and_is_idempotent(api: TestClient) -> None:
    email_id = ingest(api)["email_id"]
    response = api.post(
        "/pipeline/understand",
        json={"email_id": email_id},
        headers={"X-N8N-Execution-Id": "synthetic-error"},
    )
    assert response.status_code == 200
    payload = {
        "execution_id": "synthetic-error",
        "workflow_name": "WF2",
        "node": "Create reference",
        "message": "Synthetic workflow failure",
    }
    assert api.post("/pipeline/error", json=payload).json()["email_id"] == email_id
    assert api.post("/pipeline/error", json=payload).json()["duplicate"] is True
    with db.SessionLocal() as session:
        email = session.get(Email, email_id)
        assert email.status == "error"
        assert "Synthetic workflow failure" in email.error_detail


def test_scheduler_escalation_followups_and_replay(api: TestClient) -> None:
    result = post(api, "process-all", ingest(api)["email_id"])
    with db.SessionLocal.begin() as session:
        task = session.get(Task, result["task_id"])
        task.due_at = datetime.now(UTC) - timedelta(hours=4)
        for step in (1, 2, 3):
            session.add(
                Followup(
                    job_id=result["job_id"],
                    step=step,
                    due_at=datetime.now(UTC) - timedelta(minutes=1),
                )
            )
    response = api.post("/scheduler/tick")
    assert response.status_code == 200
    assert response.json()["escalated"] >= 1
    assert response.json()["followups_created"] >= 3
    assert api.post("/scheduler/tick").json() == {
        "escalated": 0,
        "followups_created": 0,
    }
    with db.SessionLocal() as session:
        assert session.get(Task, result["task_id"]).escalated
        followups = session.scalars(
            select(Followup).where(Followup.job_id == result["job_id"])
        ).all()
        assert all(row.status == "task_created" for row in followups)
        escalation = session.scalar(
            select(Task).where(
                Task.job_id == result["job_id"],
                Task.title
                == f"Follow up on quotation {result['reference_no']} (step 3)",
            )
        )
        assert session.get(User, escalation.owner_user_id).role == "manager"
