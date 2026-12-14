from fastapi.testclient import TestClient

from app.main import app


def test_health() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_validation_errors_follow_documented_contract() -> None:
    with TestClient(app) as client:
        response = client.post("/auth/login", json={})
        assert response.status_code == 422
        assert isinstance(response.json()["detail"], str)
        schema = client.get("/openapi.json").json()
        assert (
            schema["components"]["schemas"]["ErrorResponse"]["properties"]["detail"][
                "type"
            ]
            == "string"
        )
