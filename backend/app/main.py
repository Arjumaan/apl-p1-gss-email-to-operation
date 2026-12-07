from fastapi import FastAPI

app = FastAPI(title="GSS Operations")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
