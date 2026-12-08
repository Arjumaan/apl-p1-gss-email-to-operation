import uuid
from collections.abc import Callable, Generator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app import db
from app.audit import audit
from app.config import settings
from app.main import app
from app.models import AuditLog, Classification, Draft, Email, Followup, Job, Task, User
from app.routers.scheduler import get_clock
from app.services import pipeline
from app.services.reference import next_reference
from app.services.sla import due_at
from app.tests.test_pipeline import api, ingest, post

__all__ = ["api"]
START = datetime(2026, 1, 1, tzinfo=UTC)


@dataclass
class Clock:
    current: datetime = START

    def __call__(self) -> datetime:
        return self.current


@dataclass
class State:
    job_id: int
    email_id: int
    task_id: int
    reference: str


@pytest.fixture
def clock() -> Generator[Clock, None, None]:
    value = Clock()
    app.dependency_overrides[get_clock] = lambda: value
    yield value
    app.dependency_overrides.pop(get_clock, None)


@pytest.fixture
def make_job(api: TestClient) -> Generator[Callable[[], State], None, None]:
    states: list[State] = []

    def create() -> State:
        with db.SessionLocal.begin() as session:
            reference = next_reference("SALES", START.year, session=session)
            job = Job(
                reference_no=reference,
                dept_code="SALES",
                type="quotation",
                created_at=START - timedelta(hours=1),
            )
            session.add(job)
            session.flush()
            email = Email(
                job_id=job.id,
                message_id=f"<scheduler-{uuid.uuid4().hex}@gss.test>",
                subject="Synthetic quotation",
                received_at=START - timedelta(hours=1),
                created_at=START - timedelta(hours=1),
                status="drafted",
            )
            session.add(email)
            session.flush()
            session.add(
                Classification(
                    email_id=email.id,
                    category="quotation",
                    urgency="normal",
                    confidence=1,
                )
            )
            task = Task(
                job_id=job.id,
                email_id=email.id,
                department="SALES",
                title="Synthetic quote",
                priority="normal",
                due_at=START,
            )
            session.add(task)
            session.flush()
            state = State(job.id, email.id, task.id, reference)
            states.append(state)
        return state

    yield create
    with db.SessionLocal.begin() as session:
        for state in states:
            email_ids = session.scalars(
                select(Email.id).where(Email.job_id == state.job_id)
            ).all()
            session.execute(delete(Followup).where(Followup.job_id == state.job_id))
            session.execute(delete(Task).where(Task.job_id == state.job_id))
            session.execute(delete(Draft).where(Draft.email_id.in_(email_ids)))
            session.execute(
                delete(Classification).where(Classification.email_id.in_(email_ids))
            )
            session.execute(delete(Email).where(Email.job_id == state.job_id))
            session.execute(delete(Job).where(Job.id == state.job_id))


def schedule(state: State, *, due: datetime = START) -> None:
    with db.SessionLocal.begin() as session:
        session.get(Task, state.task_id).status = "done"
        session.add(Draft(email_id=state.email_id, status="sent", sent_at=START))
        for step in (1, 2, 3):
            session.add(Followup(job_id=state.job_id, step=step, due_at=due))


def tick(api: TestClient) -> dict[str, int]:
    response = api.post("/scheduler/tick")
    assert response.status_code == 200, response.text
    assert set(response.json()) == {"escalated", "followups_created"}
    return response.json()


@pytest.mark.parametrize("status", ["open", "in_progress", "done"])
def test_escalation_boundary_and_once(
    api: TestClient,
    clock: Clock,
    make_job: Callable[[], State],
    status: str,
) -> None:
    state = make_job()
    with db.SessionLocal.begin() as session:
        session.get(Task, state.task_id).status = status
    clock.current = START + timedelta(minutes=30) - timedelta(microseconds=1)
    assert tick(api)["escalated"] == 0
    clock.current += timedelta(microseconds=1)
    assert tick(api)["escalated"] == (status != "done")
    assert tick(api)["escalated"] == 0
    with db.SessionLocal() as session:
        task = session.get(Task, state.task_id)
        assert task.escalated == (status != "done")
        assert task.priority == ("high" if status != "done" else "normal")
        count = session.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(
                AuditLog.action == "scheduler.escalated",
                AuditLog.target_id == str(state.task_id),
            )
        )
        assert count == (status != "done")


def test_high_priority_and_nullable_escalated_flag(
    api: TestClient,
    clock: Clock,
    make_job: Callable[[], State],
) -> None:
    state = make_job()
    with db.SessionLocal.begin() as session:
        task = session.get(Task, state.task_id)
        task.priority = "high"
        task.escalated = None
    clock.current = START + timedelta(minutes=15)
    assert tick(api)["escalated"] == 1


def test_followup_task_without_email_uses_job_sla(
    api: TestClient,
    clock: Clock,
    make_job: Callable[[], State],
) -> None:
    state = make_job()
    with db.SessionLocal.begin() as session:
        session.get(Task, state.task_id).status = "done"
        session.add(
            Task(
                job_id=state.job_id,
                email_id=None,
                department="SALES",
                title="Existing follow-up",
                priority="normal",
                due_at=START,
            )
        )
    clock.current = START + timedelta(minutes=30)
    assert tick(api)["escalated"] == 1


def test_followup_titles_manager_and_replay(
    api: TestClient,
    clock: Clock,
    make_job: Callable[[], State],
) -> None:
    state = make_job()
    schedule(state)
    assert tick(api) == {"escalated": 0, "followups_created": 3}
    assert tick(api) == {"escalated": 0, "followups_created": 0}
    with db.SessionLocal() as session:
        tasks = session.scalars(
            select(Task)
            .where(Task.job_id == state.job_id, Task.email_id.is_(None))
            .order_by(Task.id)
        ).all()
        assert [task.title for task in tasks] == [
            f"Follow up on quotation {state.reference} (step {step})"
            for step in (1, 2, 3)
        ]
        assert tasks[2].priority == "high"
        owner = session.get(User, tasks[2].owner_user_id)
        assert owner.role == "manager" and owner.department == "SALES"


def test_new_customer_reply_cancels_due_and_future_followups(
    api: TestClient,
    clock: Clock,
    make_job: Callable[[], State],
) -> None:
    state = make_job()
    schedule(state)
    with db.SessionLocal.begin() as session:
        session.add(
            Email(
                job_id=state.job_id,
                message_id=f"<reply-{uuid.uuid4().hex}@gss.test>",
                received_at=START + timedelta(minutes=1),
            )
        )
        session.scalar(
            select(Followup).where(Followup.job_id == state.job_id, Followup.step == 3)
        ).due_at = START + timedelta(days=10)
    clock.current = START + timedelta(minutes=2)
    assert tick(api) == {"escalated": 0, "followups_created": 0}
    assert tick(api) == {"escalated": 0, "followups_created": 0}
    with db.SessionLocal() as session:
        followups = session.scalars(
            select(Followup).where(Followup.job_id == state.job_id)
        ).all()
        assert all(row.status == "cancelled" for row in followups)
        assert (
            session.scalar(
                select(func.count())
                .select_from(Task)
                .where(Task.job_id == state.job_id)
            )
            == 1
        )


@pytest.mark.parametrize("same_job", [True, False])
def test_old_or_unrelated_reply_does_not_cancel(
    api: TestClient,
    clock: Clock,
    make_job: Callable[[], State],
    same_job: bool,
) -> None:
    state = make_job()
    other = state if same_job else make_job()
    schedule(state)
    with db.SessionLocal.begin() as session:
        session.add(
            Email(
                job_id=other.job_id,
                message_id=f"<old-{uuid.uuid4().hex}@gss.test>",
                received_at=START - timedelta(minutes=1)
                if same_job
                else START + timedelta(minutes=1),
            )
        )
    assert tick(api)["followups_created"] == 3


def test_pipeline_link_cancels_immediately(
    api: TestClient,
    clock: Clock,
    make_job: Callable[[], State],
) -> None:
    state = make_job()
    schedule(state, due=START + timedelta(days=2))
    reply = ingest(
        api,
        f"Re: {state.reference}",
        received_at=(START + timedelta(minutes=1)).isoformat(),
    )
    post(api, "understand", reply["email_id"])
    assert post(api, "reference", reply["email_id"])["job_id"] == state.job_id
    post(api, "reference", reply["email_id"])
    with db.SessionLocal() as session:
        assert all(
            row.status == "cancelled"
            for row in session.scalars(
                select(Followup).where(Followup.job_id == state.job_id),
            )
        )


def test_concurrent_ticks_create_each_followup_once(
    api: TestClient,
    clock: Clock,
    make_job: Callable[[], State],
) -> None:
    state = make_job()
    schedule(state)
    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(lambda _: api.post("/scheduler/tick"), range(8)))
    assert all(response.status_code == 200 for response in responses)
    assert sum(response.json()["followups_created"] for response in responses) == 3


def test_one_minute_equals_one_day(
    api: TestClient,
    clock: Clock,
    make_job: Callable[[], State],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "demo_time_scale", 1440)
    state = make_job()
    with db.SessionLocal.begin() as session:
        session.get(Task, state.task_id).status = "done"
        draft = Draft(email_id=state.email_id, status="approved")
        session.add(draft)
        session.flush()
        audit("system", "test.approved", "drafts", str(draft.id), {}, session=session)
        pipeline.mark_sent(
            session, session.get(Email, state.email_id), draft.id, now=clock
        )
    clock.current = START + timedelta(minutes=1)
    assert tick(api)["followups_created"] == 0
    for minutes in (2, 5, 10):
        clock.current = START + timedelta(minutes=minutes)
        assert tick(api)["followups_created"] == 1
    with db.SessionLocal() as session:
        due_dates = session.scalars(
            select(Followup.due_at)
            .where(Followup.job_id == state.job_id)
            .order_by(Followup.step)
        ).all()
        assert due_dates == [START + timedelta(minutes=value) for value in (2, 5, 10)]


def test_scaled_sla_deadline(
    api: TestClient,
    clock: Clock,
    make_job: Callable[[], State],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "demo_time_scale", 1440)
    state = make_job()
    with db.SessionLocal.begin() as session:
        task = session.get(Task, state.task_id)
        task.due_at = due_at(session, "quotation", "normal", None, now=clock)
        assert task.due_at == START + timedelta(seconds=5)
    clock.current = START + timedelta(seconds=6.25) - timedelta(microseconds=1)
    assert tick(api)["escalated"] == 0
    clock.current += timedelta(microseconds=1)
    assert tick(api)["escalated"] == 1


def test_tick_rollback_keeps_followups_retryable(
    api: TestClient,
    clock: Clock,
    make_job: Callable[[], State],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services import sla

    state = make_job()
    schedule(state)
    original_audit = sla.audit

    def fail_on_task(*args: object, **kwargs: object) -> None:
        if args[1] == "scheduler.followup_created":
            raise RuntimeError("Synthetic transaction failure")
        original_audit(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(sla, "audit", fail_on_task)
        with pytest.raises(RuntimeError, match="Synthetic transaction failure"):
            api.post("/scheduler/tick")
    with db.SessionLocal() as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(Task)
                .where(Task.job_id == state.job_id)
            )
            == 1
        )
        assert all(
            row.status == "scheduled"
            for row in session.scalars(
                select(Followup).where(Followup.job_id == state.job_id)
            )
        )
    assert tick(api)["followups_created"] == 3


def test_cancellation_preserves_created_followups(
    api: TestClient,
    clock: Clock,
    make_job: Callable[[], State],
) -> None:
    state = make_job()
    schedule(state, due=START + timedelta(days=2))
    with db.SessionLocal.begin() as session:
        first = session.scalar(
            select(Followup).where(Followup.job_id == state.job_id, Followup.step == 1)
        )
        first.status = "task_created"
        session.add(
            Task(
                job_id=state.job_id,
                department="SALES",
                title="Existing follow-up",
                priority="normal",
                due_at=START + timedelta(days=2),
            )
        )
        session.add(
            Email(
                job_id=state.job_id,
                message_id=f"<reply-{uuid.uuid4().hex}@gss.test>",
                received_at=START + timedelta(minutes=1),
            )
        )
    clock.current = START + timedelta(minutes=2)
    assert tick(api)["followups_created"] == 0
    with db.SessionLocal() as session:
        statuses = session.scalars(
            select(Followup.status)
            .where(Followup.job_id == state.job_id)
            .order_by(Followup.step)
        ).all()
        assert statuses == ["task_created", "cancelled", "cancelled"]


def test_third_step_waits_for_a_sales_manager(
    api: TestClient,
    clock: Clock,
    make_job: Callable[[], State],
) -> None:
    state = make_job()
    schedule(state)
    with db.SessionLocal.begin() as session:
        managers = session.scalars(
            select(User).where(User.role == "manager", User.department == "SALES")
        ).all()
        manager_ids = [row.id for row in managers]
        for manager in managers:
            manager.department = "OPS"
    try:
        assert tick(api)["followups_created"] == 2
        with db.SessionLocal() as session:
            assert (
                session.scalar(
                    select(Followup.status).where(
                        Followup.job_id == state.job_id, Followup.step == 3
                    )
                )
                == "scheduled"
            )
    finally:
        with db.SessionLocal.begin() as session:
            for manager_id in manager_ids:
                session.get(User, manager_id).department = "SALES"
    assert tick(api)["followups_created"] == 1
