from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.audit import audit
from app.config import settings
from app.db import SessionLocal
from app.models import ReferenceCounter


def _allocate(session: Session, dept_code: str, year: int) -> str:
    statement = insert(ReferenceCounter).values(
        dept_code=dept_code, year=year, last_value=1
    )
    statement = statement.on_conflict_do_update(
        index_elements=["dept_code", "year"],
        set_={"last_value": ReferenceCounter.last_value + 1},
    ).returning(ReferenceCounter.last_value)
    value = session.execute(statement).scalar_one()
    reference = f"{settings.reference_prefix}-{dept_code}-{year:04d}-{value:05d}"
    audit(
        "system",
        "reference.allocated",
        "reference_counters",
        f"{dept_code}/{year}",
        {"reference_no": reference},
        session=session,
    )
    return reference


def next_reference(dept_code: str, year: int, *, session: Session | None = None) -> str:
    if session is not None:
        return _allocate(session, dept_code, year)
    with SessionLocal.begin() as transaction:
        return _allocate(transaction, dept_code, year)
