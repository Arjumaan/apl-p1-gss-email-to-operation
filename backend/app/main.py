from fastapi import FastAPI

from app.routers.auth import router as auth_router
from app.routers.automation import router as automation_router
from app.routers.drafts import router as drafts_router
from app.routers.pipeline import router as pipeline_router
from app.routers.scheduler import router as scheduler_router

app = FastAPI(title="GSS Operations")
app.include_router(auth_router)
app.include_router(drafts_router)
app.include_router(pipeline_router)
app.include_router(automation_router)
app.include_router(scheduler_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
