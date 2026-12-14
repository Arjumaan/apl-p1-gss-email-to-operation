from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.routers.auth import router as auth_router
from app.routers.automation import router as automation_router
from app.routers.branch import router as branch_router
from app.routers.drafts import router as drafts_router
from app.routers.emails import router as emails_router
from app.routers.pipeline import router as pipeline_router
from app.routers.scheduler import router as scheduler_router
from app.routers.settings import router as settings_router
from app.routers.stats import router as stats_router
from app.routers.tasks import router as tasks_router


class ErrorResponse(BaseModel):
    detail: str


app = FastAPI(title="GSS Operations", responses={422: {"model": ErrorResponse}})


@app.exception_handler(RequestValidationError)
async def validation_error(
    request: Request, error: RequestValidationError
) -> JSONResponse:
    detail = "; ".join(
        f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}"
        for item in error.errors()
    )
    return JSONResponse(status_code=422, content={"detail": detail})


app.include_router(auth_router)
app.include_router(drafts_router)
app.include_router(pipeline_router)
app.include_router(automation_router)
app.include_router(scheduler_router)
app.include_router(tasks_router)
app.include_router(emails_router)
app.include_router(stats_router)
app.include_router(branch_router)
app.include_router(settings_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
