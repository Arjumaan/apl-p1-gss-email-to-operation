import logging
from collections.abc import Callable
from hmac import compare_digest
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import audit, link_execution
from app.config import settings
from app.db import get_db
from app.models import Draft, Email
from app.schemas import DraftRequest, EmailRequest, IngestRequest
from app.services import pipeline
from app.services.llm import LLMClient, get_client

logger = logging.getLogger(__name__)


def require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    if not x_api_key or not compare_digest(
        x_api_key.encode(), settings.api_key.encode()
    ):
        raise HTTPException(401, "Invalid API key")


router = APIRouter(
    prefix="/pipeline", tags=["pipeline"], dependencies=[Depends(require_api_key)]
)
Database = Annotated[Session, Depends(get_db)]


def llm_client() -> LLMClient:
    return get_client()


Client = Annotated[LLMClient, Depends(llm_client)]


def execute(
    session: Session,
    email_id: int | None,
    step: str,
    operation: Callable[[Email], dict[str, Any]],
    draft_id: int | None = None,
    execution_id: str | None = None,
) -> dict[str, Any] | JSONResponse:
    try:
        if draft_id is not None:
            email_id = session.scalar(
                select(Draft.email_id).where(Draft.id == draft_id)
            )
            if email_id is None:
                raise HTTPException(404, "Draft not found")
        email = session.scalar(
            select(Email).where(Email.id == email_id).with_for_update()
        )
        if email is None:
            raise HTTPException(404, "Email not found")
        if execution_id:
            link_execution(session, execution_id, email.id)
        result = operation(email)
        session.commit()
        return result
    except HTTPException:
        session.rollback()
        raise
    except Exception:
        logger.exception("Pipeline %s failed for email %s", step, email_id)
        session.rollback()
        detail = f"Pipeline {step} failed"
        try:
            email = session.scalar(
                select(Email).where(Email.id == email_id).with_for_update()
            )
            if email is not None:
                email.status = "error"
                email.error_detail = detail
                audit(
                    "system",
                    "pipeline.error",
                    "emails",
                    str(email.id),
                    {"step": step, "detail": detail},
                    session=session,
                )
                if execution_id:
                    link_execution(session, execution_id, email.id)
                session.commit()
        except Exception:
            session.rollback()
            logger.exception("Unable to persist pipeline failure")
        return JSONResponse(status_code=500, content={"detail": detail})


@router.post("/ingest", response_model=None)
def ingest(
    body: IngestRequest,
    session: Database,
    execution_id: Annotated[str | None, Header(alias="X-N8N-Execution-Id")] = None,
) -> dict[str, Any] | JSONResponse:
    try:
        result = pipeline.ingest(session, body)
        if execution_id and not result["duplicate"]:
            link_execution(session, execution_id, result["email_id"])
        session.commit()
        return result
    except HTTPException:
        session.rollback()
        raise
    except Exception:
        session.rollback()
        logger.exception("Email ingest failed")
        return JSONResponse(
            status_code=500, content={"detail": "Pipeline ingest failed"}
        )


@router.post("/understand", response_model=None)
def understand(
    body: EmailRequest,
    session: Database,
    client: Client,
    execution_id: Annotated[str | None, Header(alias="X-N8N-Execution-Id")] = None,
) -> dict[str, Any] | JSONResponse:
    return execute(
        session,
        body.email_id,
        "understand",
        lambda email: pipeline.understand(session, email, client),
        execution_id=execution_id,
    )


@router.post("/reference", response_model=None)
def reference(body: EmailRequest, session: Database) -> dict[str, Any] | JSONResponse:
    return execute(
        session,
        body.email_id,
        "reference",
        lambda email: pipeline.reference(session, email),
    )


@router.post("/route", response_model=None)
def route(body: EmailRequest, session: Database) -> dict[str, Any] | JSONResponse:
    return execute(
        session, body.email_id, "route", lambda email: pipeline.route(session, email)
    )


@router.post("/draft", response_model=None)
def draft(
    body: EmailRequest, session: Database, client: Client
) -> dict[str, Any] | JSONResponse:
    return execute(
        session,
        body.email_id,
        "draft",
        lambda email: pipeline.create_draft(session, email, client),
    )


@router.post("/process-all", response_model=None)
def process_all(
    body: EmailRequest, session: Database, client: Client
) -> dict[str, Any] | JSONResponse:
    result: dict[str, Any] = {}
    operations = [
        ("understand", lambda email: pipeline.understand(session, email, client)),
        ("reference", lambda email: pipeline.reference(session, email)),
        ("route", lambda email: pipeline.route(session, email)),
        ("draft", lambda email: pipeline.create_draft(session, email, client)),
    ]
    for name, operation in operations:
        response = execute(session, body.email_id, name, operation)
        if isinstance(response, JSONResponse):
            return response
        result.update(response)
        if response["status"] == "needs_review":
            break
    return result


@router.post("/mark-sent", response_model=None)
def mark_sent(body: DraftRequest, session: Database) -> dict[str, Any] | JSONResponse:
    return execute(
        session,
        None,
        "mark-sent",
        lambda email: pipeline.mark_sent(session, email, body.draft_id),
        draft_id=body.draft_id,
    )
