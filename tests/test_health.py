from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from cloudops.main import app

client = TestClient(app)


def test_health_check() -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "application": "CloudOps API",
    }


def test_database_health_check() -> None:
    response = client.get("/api/v1/health/database")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "database": "connected",
    }


def test_readiness_check() -> None:
    response = client.get("/api/v1/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "application": "CloudOps API",
        "database": "connected",
    }


def test_readiness_check_returns_503_when_database_is_unavailable() -> None:
    with patch("cloudops.api.routes.health.get_engine") as mock_get_engine:
        mock_get_engine.return_value.connect.side_effect = OperationalError(
            "Database unavailable",
            {},
            Exception("Connection refused"),
        )

        response = client.get("/api/v1/ready")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Service not ready",
    }


def test_database_health_check_returns_503_when_database_is_unavailable() -> None:
    with patch("cloudops.api.routes.health.get_engine") as mock_get_engine:
        mock_get_engine.return_value.connect.side_effect = OperationalError(
            "Database unavailable",
            {},
            Exception("Connection refused"),
        )

        response = client.get("/api/v1/health/database")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Database unavailable",
    }


def test_health_check_remains_healthy_when_database_is_unavailable() -> None:
    with patch("cloudops.api.routes.health.get_engine") as mock_get_engine:
        mock_get_engine.return_value.connect.side_effect = OperationalError(
            "Database unavailable",
            {},
            Exception("Connection refused"),
        )

        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "application": "CloudOps API",
    }
