import importlib.util
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated

import jwt
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select, text

from app import db
from app.auth import get_current_user, hash_password, verify_password
from app.config import settings
from app.main import app
from app.models import AuditLog, Base, Department, Mailbox, SlaRule, User
from app.services.reference import next_reference


def run_seed() -> None:
    spec = importlib.util.spec_from_file_location("gss_seed", "/demo/scripts/seed.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.seed()


def test_clean_migration_matches_models() -> None:
    assert set(inspect(db.engine).get_table_names()) == set(Base.metadata.tables) | {
        "alembic_version"
    }
    with db.engine.connect() as connection:
        assert (
            compare_metadata(MigrationContext.configure(connection), Base.metadata)
            == []
        )


def test_seed_is_idempotent() -> None:
    run_seed()
    with db.SessionLocal() as session:
        before = session.scalar(select(func.count()).select_from(AuditLog))
        hashes = session.scalars(select(User.password_hash).order_by(User.id)).all()
    run_seed()
    with db.SessionLocal() as session:
        assert session.scalar(select(func.count()).select_from(Department)) == 7
        assert session.scalar(select(func.count()).select_from(Mailbox)) == 3
        assert session.scalar(select(func.count()).select_from(User)) == 6
        assert session.scalar(select(func.count()).select_from(SlaRule)) == 12
        assert session.scalar(select(func.count()).select_from(AuditLog)) == before
        assert (
            session.scalars(select(User.password_hash).order_by(User.id)).all()
            == hashes
        )
        assert all(verify_password("GssDemo123!", value) for value in hashes)
        assert dict(
            session.execute(select(User.role, func.count()).group_by(User.role)).all()
        ) == {
            "staff": 2,
            "manager": 2,
            "admin": 2,
        }


def test_twenty_concurrent_references() -> None:
    with ThreadPoolExecutor(max_workers=20) as executor:
        references = list(
            executor.map(lambda _: next_reference("SALES", 2099), range(20))
        )
    assert len(set(references)) == 20
    assert sorted(references) == [
        f"{settings.reference_prefix}-SALES-2099-{value:05d}" for value in range(1, 21)
    ]
    assert next_reference("DOCS", 2099).endswith("00001")
    assert next_reference("SALES", 2100).endswith("00001")


def test_reference_and_audit_roll_back_together() -> None:
    with db.SessionLocal() as session:
        next_reference("OPS", 2098, session=session)
        session.rollback()
    assert next_reference("OPS", 2098).endswith("00001")
    with db.SessionLocal() as session:
        assert (
            session.scalar(
                text("SELECT count(*) FROM audit_log WHERE target_id = 'OPS/2098'")
            )
            == 1
        )


def test_login_and_current_user() -> None:
    run_seed()
    with TestClient(app) as client:
        response = client.post(
            "/auth/login",
            json={
                "email": "sales.staff@gss.test",
                "password": "GssDemo123!",
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert "password_hash" not in body["user"]
        assert body["user"]["role"] == "staff"
        token = body["token"]
        assert jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])[
            "sub"
        ] == str(body["user"]["id"])
        assert (
            client.post(
                "/auth/login",
                json={
                    "email": "sales.staff@gss.test",
                    "password": "wrong",
                },
            ).status_code
            == 401
        )

    protected = FastAPI()

    @protected.get("/me")
    def me(user: Annotated[User, Depends(get_current_user)]) -> dict[str, int]:
        return {"id": user.id}

    with TestClient(protected) as client:
        assert client.get("/me").status_code == 401
        assert client.get(
            "/me", headers={"Authorization": f"Bearer {token}"}
        ).json() == {
            "id": body["user"]["id"],
        }
        assert (
            client.get("/me", headers={"Authorization": "Bearer invalid"}).status_code
            == 401
        )


def test_bcrypt_passwords() -> None:
    encoded = hash_password("GssDemo123!")
    assert encoded.startswith("$2")
    assert verify_password("GssDemo123!", encoded)
    assert not verify_password("wrong", encoded)
