from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_endpoint() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["application"] == "SupplySentry"


def test_liveness_endpoint() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_endpoint_is_available() -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code in (200, 503)
    if response.status_code == 200:
        assert response.json() == {"status": "ok", "database": "connected"}
    else:
        assert response.json()["detail"] == "Database is unavailable."
