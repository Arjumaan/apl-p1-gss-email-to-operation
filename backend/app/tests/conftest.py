"""Run integration tests in a fresh, disposable PostgreSQL database."""

import os
import uuid
from collections.abc import Generator

import pytest
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from alembic import command


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--run-real-llm", action="store_true", default=False)


@pytest.fixture(autouse=True)
def default_demo_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import settings

    monkeypatch.setattr(settings, "demo_time_scale", 1)


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    if config.getoption("--run-real-llm"):
        return
    for item in items:
        if "real_llm" in item.keywords:
            item.add_marker(
                pytest.mark.skip(
                    reason="Use --run-real-llm to call the configured model"
                )
            )


@pytest.fixture(scope="session", autouse=True)
def database() -> Generator[None, None, None]:
    from app import db
    from app.config import settings

    original_url = settings.database_url
    name = "gss_test_" + uuid.uuid4().hex
    url = make_url(original_url)
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.exec_driver_sql(f'CREATE DATABASE "{name}"')
    test_url = url.set(database=name).render_as_string(hide_password=False)
    test_engine = create_engine(test_url)
    original_engine = db.engine
    settings.database_url = test_url
    db.engine = test_engine
    db.SessionLocal.configure(bind=test_engine)
    original_env = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = test_url
    try:
        command.upgrade(Config("alembic.ini"), "head")
        yield
    finally:
        test_engine.dispose()
        settings.database_url = original_url
        db.engine = original_engine
        db.SessionLocal.configure(bind=original_engine)
        if original_env is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = original_env
        with admin.connect() as connection:
            connection.exec_driver_sql(f'DROP DATABASE "{name}" WITH (FORCE)')
        admin.dispose()
