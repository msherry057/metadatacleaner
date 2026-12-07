"""Tests for the FastAPI health-check endpoint, security headers, and CORS config."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def client() -> TestClient:
    """Create a test client using explicit local development settings."""
    settings = Settings(
        _env_file=None,
        environment="development",
        cors_origins="http://localhost:3000,http://127.0.0.1:3000",
    )
    return TestClient(create_app(settings=settings))


def test_root_health_check(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "Metadata Cleaner API"
    assert payload["version"] == "0.1.0"
    assert payload["environment"] == "development"
    assert "timestamp" in payload
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"


def test_v1_health_check(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"


def test_cors_allows_configured_local_origin(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_cors_rejects_unconfigured_origin(client: TestClient) -> None:
    response = client.get(
        "/api/v1/health",
        headers={"Origin": "https://untrusted.example.com"},
    )
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_wildcard_cors_is_rejected() -> None:
    with pytest.raises(ValueError, match="Wildcard"):
        Settings(cors_origins="*")
