from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from cloudops.api.dependencies.auth import get_current_user
from cloudops.core.database import get_db
from cloudops.main import app
from cloudops.models.user import User


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.fixture
def admin_user():
    user = MagicMock(spec=User)
    user.id = uuid4()
    return user


@pytest.fixture
def client_factory(mock_db, admin_user):
    def create_client(roles):
        mock_db.scalars.return_value.all.return_value = roles

        app.dependency_overrides[get_current_user] = lambda: admin_user
        app.dependency_overrides[get_db] = lambda: mock_db

        return TestClient(app)

    yield create_client
    app.dependency_overrides.clear()


def test_create_health_check_success(
    client_factory,
    mock_db,
    admin_user,
    monkeypatch,
):
    service_id = uuid4()
    config_id = uuid4()

    config = SimpleNamespace(
        id=config_id,
        service_id=service_id,
        name="API health",
        endpoint_path="/health",
        http_method="GET",
        expected_status_code=200,
        interval_seconds=60,
        timeout_seconds=10,
        failure_threshold=3,
        consecutive_failure_count=0,
        is_enabled=True,
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )

    def mock_create_health_check(**kwargs):
        assert kwargs["service_id"] == service_id
        assert kwargs["actor_id"] == admin_user.id
        return config

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.create_health_check",
        mock_create_health_check,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/services/{service_id}/health-checks",
        json={
            "name": "API health",
            "endpoint_path": "/health",
            "http_method": "GET",
            "expected_status_code": 200,
            "interval_seconds": 60,
            "timeout_seconds": 10,
            "failure_threshold": 3,
        },
    )

    assert response.status_code == 201
    assert response.json()["name"] == "API health"
    assert response.json()["service_id"] == str(service_id)
    mock_db.commit.assert_called_once()


def test_viewer_cannot_create_health_check(
    client_factory,
    mock_db,
):
    service_id = uuid4()
    client = client_factory(["VIEWER"])

    response = client.post(
        f"/api/v1/services/{service_id}/health-checks",
        json={
            "name": "API health",
            "endpoint_path": "/health",
            "interval_seconds": 60,
            "timeout_seconds": 10,
        },
    )

    assert response.status_code == 403
    mock_db.commit.assert_called_once()


def test_list_health_checks_success(
    client_factory,
    monkeypatch,
):
    service_id = uuid4()

    configs = [
        SimpleNamespace(
            id=uuid4(),
            service_id=service_id,
            name="API health",
            endpoint_path="/health",
            http_method="GET",
            expected_status_code=200,
            interval_seconds=60,
            timeout_seconds=10,
            failure_threshold=3,
            consecutive_failure_count=0,
            is_enabled=True,
            created_at="2026-01-01T00:00:00Z",
            updated_at="2026-01-01T00:00:00Z",
        )
    ]

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.list_health_checks",
        lambda db, service_id, actor_id: configs
    )

    client = client_factory(["VIEWER"])

    response = client.get(f"/api/v1/services/{service_id}/health-checks")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["name"] == "API health"


def test_list_health_checks_service_not_found(
    client_factory,
    monkeypatch,
):
    from cloudops.services.health_check import (
        HealthCheckServiceNotFoundError,
    )

    service_id = uuid4()

    def mock_list_health_checks(db, service_id, actor_id):
        raise HealthCheckServiceNotFoundError

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.list_health_checks",
        mock_list_health_checks,
    )

    client = client_factory(["ADMIN"])

    response = client.get(f"/api/v1/services/{service_id}/health-checks")

    assert response.status_code == 404
    assert response.json()["detail"] == "Service not found."


def test_health_check_results_route(
    client_factory,
    monkeypatch,
):
    service_id = uuid4()
    config_id = uuid4()

    result = SimpleNamespace(
        id=uuid4(),
        config_id=config_id,
        service_id=service_id,
        status="SUCCESS",
        response_time_ms=45,
        http_status_code=200,
        error_message=None,
        checked_at="2026-01-01T00:00:00Z",
    )

    def mock_list_results(
        db,
        service_id,
        actor_id,
        config_id=None,
        limit=100,
        offset=0,
        start_date=None,
        end_date=None,
    ):
        assert config_id == config_id_expected
        assert limit == 25
        assert offset == 10
        assert start_date == datetime(2026, 1, 1, tzinfo=UTC)
        assert end_date == datetime(2026, 1, 31, tzinfo=UTC)
        return [result]

    config_id_expected = config_id

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.list_health_check_results",
        mock_list_results,
    )

    client = client_factory(["VIEWER"])

    response = client.get(
        f"/api/v1/services/{service_id}/health-checks/results",
        params={
            "config_id": str(config_id),
            "limit": 25,
            "offset": 10,
            "start_date": "2026-01-01T00:00:00Z",
            "end_date": "2026-01-31T00:00:00Z",
        },
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["status"] == "SUCCESS"
    assert response.json()[0]["response_time_ms"] == 45


def test_health_check_summary_route(
    client_factory,
    monkeypatch,
):
    service_id = uuid4()

    summary = {
        "service_id": service_id,
        "latest_status": "SUCCESS",
        "total_checks": 100,
        "successful_checks": 90,
        "failed_checks": 8,
        "timed_out_checks": 2,
        "success_rate_percent": 90.0,
        "average_response_time_ms": 45.5,
        "last_checked_at": "2026-01-01T00:00:00Z",
    }

    def mock_get_summary(db, service_id, actor_id):
        assert service_id == service_id_expected
        return summary

    service_id_expected = service_id

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.get_service_health_summary",
        mock_get_summary,
    )

    client = client_factory(["VIEWER"])

    response = client.get(
        f"/api/v1/services/{service_id}/health-checks/summary"
    )

    assert response.status_code == 200
    assert response.json()["latest_status"] == "SUCCESS"
    assert response.json()["total_checks"] == 100
    assert response.json()["successful_checks"] == 90
    assert response.json()["success_rate_percent"] == 90.0
    assert response.json()["average_response_time_ms"] == 45.5


def test_health_check_summary_route_with_no_results(
    client_factory,
    monkeypatch,
):
    service_id = uuid4()

    summary = {
        "service_id": service_id,
        "latest_status": None,
        "total_checks": 0,
        "successful_checks": 0,
        "failed_checks": 0,
        "timed_out_checks": 0,
        "success_rate_percent": 0.0,
        "average_response_time_ms": None,
        "last_checked_at": None,
    }

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.get_service_health_summary",
        lambda db, service_id, actor_id: summary,
    )

    client = client_factory(["VIEWER"])

    response = client.get(
        f"/api/v1/services/{service_id}/health-checks/summary"
    )

    assert response.status_code == 200
    assert response.json()["latest_status"] is None
    assert response.json()["total_checks"] == 0
    assert response.json()["success_rate_percent"] == 0.0
    assert response.json()["average_response_time_ms"] is None

def test_health_check_summary_service_not_found(
    client_factory,
    monkeypatch,
):
    from cloudops.services.health_check import (
        HealthCheckServiceNotFoundError,
    )

    service_id = uuid4()

    def mock_get_summary(db, service_id, actor_id):
        raise HealthCheckServiceNotFoundError

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.get_service_health_summary",
        mock_get_summary,
    )

    client = client_factory(["VIEWER"])

    response = client.get(
        f"/api/v1/services/{service_id}/health-checks/summary"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Service not found."

def test_get_health_check_success(
    client_factory,
    monkeypatch,
):
    service_id = uuid4()
    check_id = uuid4()

    config = SimpleNamespace(
        id=check_id,
        service_id=service_id,
        name="API health",
        endpoint_path="/health",
        http_method="GET",
        expected_status_code=200,
        interval_seconds=60,
        timeout_seconds=10,
        failure_threshold=3,
        consecutive_failure_count=0,
        is_enabled=True,
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )

    def mock_retrieve_health_check(
        db,
        actual_service_id,
        actual_check_id,
        actor_id,
    ):
        assert actual_service_id == service_id
        assert actual_check_id == check_id
        return config

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.retrieve_health_check",
        mock_retrieve_health_check,
    )

    client = client_factory(["VIEWER"])

    response = client.get(
        f"/api/v1/services/{service_id}/health-checks/{check_id}"
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(check_id)
    assert response.json()["service_id"] == str(service_id)
    assert response.json()["name"] == "API health"


def test_get_health_check_not_found(
    client_factory,
    monkeypatch,
):
    from cloudops.services.health_check import (
        HealthCheckConfigNotFoundError,
    )

    service_id = uuid4()
    check_id = uuid4()

    def mock_retrieve_health_check(
        db,
        actual_service_id,
        actual_check_id,
        actor_id,
    ):
        raise HealthCheckConfigNotFoundError

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.retrieve_health_check",
        mock_retrieve_health_check,
    )

    client = client_factory(["VIEWER"])

    response = client.get(
        f"/api/v1/services/{service_id}/health-checks/{check_id}"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Health-check configuration not found."

def test_invalid_health_check_configuration(
    client_factory,
    mock_db,
):
    service_id = uuid4()
    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/services/{service_id}/health-checks",
        json={
            "name": "Invalid health check",
            "endpoint_path": "/health",
            "interval_seconds": 10,
            "timeout_seconds": 30,
        },
    )

    assert response.status_code == 422
    mock_db.commit.assert_not_called()


def test_update_health_check_success(
    client_factory,
    mock_db,
    admin_user,
    monkeypatch,
):
    from types import SimpleNamespace

    service_id = uuid4()
    check_id = uuid4()

    config = SimpleNamespace(
        id=check_id,
        service_id=service_id,
        name="Updated API health",
        endpoint_path="/health",
        http_method="GET",
        expected_status_code=200,
        interval_seconds=120,
        timeout_seconds=10,
        failure_threshold=3,
        consecutive_failure_count=0,
        is_enabled=True,
        created_at="2026-01-01T00:00:00Z",
        updated_at="2026-01-01T00:00:00Z",
    )

    def mock_update_health_check(**kwargs):
        assert kwargs["service_id"] == service_id
        assert kwargs["config_id"] == check_id
        assert kwargs["actor_id"] == admin_user.id
        return config

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.update_health_check",
        mock_update_health_check,
    )

    client = client_factory(["ADMIN"])

    response = client.patch(
        f"/api/v1/services/{service_id}/health-checks/{check_id}",
        json={"name": "Updated API health"},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Updated API health"
    mock_db.commit.assert_called_once()


def test_delete_health_check_success(
    client_factory,
    mock_db,
    admin_user,
    monkeypatch,
):
    service_id = uuid4()
    check_id = uuid4()

    def mock_delete_health_check(**kwargs):
        assert kwargs["service_id"] == service_id
        assert kwargs["config_id"] == check_id
        assert kwargs["actor_id"] == admin_user.id

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.delete_health_check",
        mock_delete_health_check,
    )

    client = client_factory(["ADMIN"])

    response = client.delete(f"/api/v1/services/{service_id}/health-checks/{check_id}")

    assert response.status_code == 204
    assert response.content == b""
    mock_db.commit.assert_called_once()


def test_create_duplicate_health_check_returns_409(
    client_factory,
    mock_db,
    monkeypatch,
):
    from cloudops.services.health_check import (
        HealthCheckConfigAlreadyExistsError,
    )

    service_id = uuid4()

    def mock_create_health_check(**kwargs):
        raise HealthCheckConfigAlreadyExistsError

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.create_health_check",
        mock_create_health_check,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/services/{service_id}/health-checks",
        json={
            "name": "API health",
            "endpoint_path": "/health",
            "interval_seconds": 60,
            "timeout_seconds": 10,
        },
    )

    assert response.status_code == 409
    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


def test_create_health_check_for_inactive_service_returns_409(
    client_factory,
    mock_db,
    monkeypatch,
):
    from cloudops.services.health_check import (
        HealthCheckServiceInactiveError,
    )

    service_id = uuid4()

    def mock_create_health_check(**kwargs):
        raise HealthCheckServiceInactiveError

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.create_health_check",
        mock_create_health_check,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/services/{service_id}/health-checks",
        json={
            "name": "API health",
            "endpoint_path": "/health",
            "interval_seconds": 60,
            "timeout_seconds": 10,
        },
    )

    assert response.status_code == 409
    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


def test_update_health_check_invalid_combined_timeout_returns_422(
    client_factory,
    mock_db,
    monkeypatch,
):
    service_id = uuid4()
    check_id = uuid4()

    def mock_update_health_check(**kwargs):
        raise ValueError("timeout_seconds cannot exceed interval_seconds")

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.update_health_check",
        mock_update_health_check,
    )

    client = client_factory(["ADMIN"])

    response = client.patch(
        f"/api/v1/services/{service_id}/health-checks/{check_id}",
        json={"timeout_seconds": 90},
    )

    assert response.status_code == 422
    assert "timeout_seconds" in response.json()["detail"]
    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


def test_unassigned_operator_cannot_create_health_check(
    client_factory,
    mock_db,
    monkeypatch,
):
    from cloudops.services.health_check import (
        HealthCheckPermissionError,
    )

    service_id = uuid4()

    def mock_create_health_check(**kwargs):
        raise HealthCheckPermissionError

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.create_health_check",
        mock_create_health_check,
    )

    client = client_factory(["OPERATOR"])

    response = client.post(
        f"/api/v1/services/{service_id}/health-checks",
        json={
            "name": "API health",
            "endpoint_path": "/health",
            "interval_seconds": 60,
            "timeout_seconds": 10,
        },
    )

    assert response.status_code == 403
    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


def test_viewer_cannot_update_health_check(
    client_factory,
    mock_db,
):
    service_id = uuid4()
    check_id = uuid4()

    client = client_factory(["VIEWER"])

    response = client.patch(
        f"/api/v1/services/{service_id}/health-checks/{check_id}",
        json={"name": "Updated health"},
    )

    assert response.status_code == 403
    mock_db.commit.assert_called_once()


def test_create_health_check_integrity_error_returns_409(
    client_factory,
    mock_db,
    monkeypatch,
):
    from sqlalchemy.exc import IntegrityError

    service_id = uuid4()

    def mock_create_health_check(**kwargs):
        raise IntegrityError(
            "INSERT INTO health_check_configs",
            {},
            Exception("Unique constraint violation"),
        )

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.create_health_check",
        mock_create_health_check,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/services/{service_id}/health-checks",
        json={
            "name": "API health",
            "endpoint_path": "/health",
            "interval_seconds": 60,
            "timeout_seconds": 10,
        },
    )

    assert response.status_code == 409
    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()

def test_health_check_results_rejects_invalid_date_range(client_factory):
    client = client_factory(["VIEWER"])
    service_id = uuid4()

    response = client.get(
        f"/api/v1/services/{service_id}/health-checks/results",
        params={
            "start_date": "2026-12-10T00:00:00Z",
            "end_date": "2026-12-01T00:00:00Z",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "start_date must not be later than end_date."
    )

def test_unassigned_operator_cannot_list_health_checks(
    client_factory,
    monkeypatch,
):
    from cloudops.services.health_check import HealthCheckPermissionError

    service_id = uuid4()

    def mock_list_health_checks(db, service_id, actor_id):
        raise HealthCheckPermissionError

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.list_health_checks",
        mock_list_health_checks,
    )

    client = client_factory(["OPERATOR"])

    response = client.get(
        f"/api/v1/services/{service_id}/health-checks"
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "You do not have permission to access this service's health checks."
    )

def test_unassigned_operator_cannot_list_health_check_results(
    client_factory,
    monkeypatch,
):
    from cloudops.services.health_check import HealthCheckPermissionError

    service_id = uuid4()

    def mock_list_results(
        db,
        service_id,
        actor_id,
        config_id=None,
        limit=100,
        offset=0,
        start_date=None,
        end_date=None,
    ):
        raise HealthCheckPermissionError

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.list_health_check_results",
        mock_list_results,
    )

    client = client_factory(["OPERATOR"])

    response = client.get(
        f"/api/v1/services/{service_id}/health-checks/results"
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "You do not have permission to access this service's health checks."
    )

def test_unassigned_operator_cannot_view_health_summary(
    client_factory,
    monkeypatch,
):
    from cloudops.services.health_check import HealthCheckPermissionError

    service_id = uuid4()

    def mock_get_summary(db, service_id, actor_id):
        raise HealthCheckPermissionError

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.get_service_health_summary",
        mock_get_summary,
    )

    client = client_factory(["OPERATOR"])

    response = client.get(
        f"/api/v1/services/{service_id}/health-checks/summary"
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "You do not have permission to access this service's health checks."
    )

def test_unassigned_operator_cannot_retrieve_health_check(
    client_factory,
    monkeypatch,
):
    from cloudops.services.health_check import HealthCheckPermissionError

    service_id = uuid4()
    check_id = uuid4()

    def mock_retrieve_health_check(
        db,
        actual_service_id,
        actual_check_id,
        actor_id,
    ):
        raise HealthCheckPermissionError

    monkeypatch.setattr(
        "cloudops.api.routes.health_checks.retrieve_health_check",
        mock_retrieve_health_check,
    )

    client = client_factory(["OPERATOR"])

    response = client.get(
        f"/api/v1/services/{service_id}/health-checks/{check_id}"
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "You do not have permission to access this service's health checks."
    )