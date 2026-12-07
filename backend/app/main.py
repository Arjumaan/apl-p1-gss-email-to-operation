from fastapi import FastAPI

from app.routers.auth import router as auth_router
from app.routers.pipeline import router as pipeline_router

app = FastAPI(title="GSS Operations")
app.include_router(auth_router)
app.include_router(pipeline_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
