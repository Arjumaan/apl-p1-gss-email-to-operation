from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.routers.pipeline import require_api_key
from app.services.sla import Clock, process_tick, utc_now

router = APIRouter(
    prefix="/scheduler", tags=["scheduler"], dependencies=[Depends(require_api_key)]
)


def get_clock() -> Clock:
    return utc_now


@router.post("/tick")
def tick(
    session: Annotated[Session, Depends(get_db)],
    now: Annotated[Clock, Depends(get_clock)],
) -> dict[str, int]:
    counts = process_tick(session, now=now)
    session.commit()
    return counts
