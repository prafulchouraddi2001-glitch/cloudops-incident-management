from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import httpx
import pytest

from cloudops.models.health_check_result import HealthCheckResult
from cloudops.services.health_check_executor import (
    HealthCheckExecutionNotFoundError,
    HealthCheckExecutionSkippedError,
    execute_health_check,
)


@pytest.fixture
def execution_setup(monkeypatch):
    service_id = uuid4()
    config_id = uuid4()
    lease_token = uuid4()

    config = SimpleNamespace(
        id=config_id,
        service_id=service_id,
        endpoint_path="/health",
        http_method="GET",
        expected_status_code=200,
        timeout_seconds=5,
        failure_threshold=3,
        correlation_key="api-availability",
        consecutive_failure_count=0,
        is_enabled=True,
        execution_lease_token=lease_token,
        execution_lease_until=datetime.now(UTC) + timedelta(minutes=1),
    )

    service = SimpleNamespace(
        id=service_id,
        base_url="https://example.com",
        is_active=True,
    )

    monkeypatch.setattr(
        "cloudops.services.health_check_executor.resolve_public_service_url",
        lambda url: ("example.com", "93.184.216.34"),
    )

    db = MagicMock()
    db.scalar.return_value = config
    db.get.return_value = service

    return db, config, service, lease_token


def test_execute_health_check_success(execution_setup, monkeypatch):
    db, config, service, lease_token = execution_setup

    class FakeClient:
        def __init__(self, **kwargs):
            assert kwargs["timeout"] == 5.0
            assert kwargs["follow_redirects"] is False
            assert kwargs["trust_env"] is False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def request(self, method, url, **kwargs):
            assert method == "GET"
            assert str(url) == "https://93.184.216.34/health"
            assert kwargs["headers"] == {"Host": "example.com"}
            assert kwargs["extensions"] == {"sni_hostname": "example.com"}
            return SimpleNamespace(status_code=200)

    monkeypatch.setattr(
        "cloudops.services.health_check_executor.httpx.Client",
        FakeClient,
    )

    result = execute_health_check(db, config.id, lease_token)

    assert isinstance(result, HealthCheckResult)
    assert result.status == "SUCCESS"
    assert result.http_status_code == 200
    assert result.error_message is None
    assert config.consecutive_failure_count == 0
    assert config.execution_lease_token is None
    assert config.execution_lease_until is None
    db.commit.assert_called_once()
    db.add.assert_called_once_with(result)
    db.flush.assert_called_once()
    db.refresh.assert_called_once_with(result)


def test_execute_health_check_unexpected_status(execution_setup, monkeypatch):
    db, config, service, lease_token = execution_setup
    config.consecutive_failure_count = 1

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def request(self, method, url, **kwargs):
            return SimpleNamespace(status_code=503)

    monkeypatch.setattr(
        "cloudops.services.health_check_executor.httpx.Client",
        FakeClient,
    )

    result = execute_health_check(db, config.id, lease_token)

    assert result.status == "FAILURE"
    assert result.http_status_code == 503
    assert "Expected HTTP 200" in result.error_message
    assert config.consecutive_failure_count == 2


def test_execute_health_check_timeout(execution_setup, monkeypatch):
    db, config, service, lease_token = execution_setup

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def request(self, method, url, **kwargs):
            raise httpx.ReadTimeout("Request timed out")

    monkeypatch.setattr(
        "cloudops.services.health_check_executor.httpx.Client",
        FakeClient,
    )

    result = execute_health_check(db, config.id, lease_token)

    assert result.status == "TIMEOUT"
    assert result.http_status_code is None
    assert "timed out" in result.error_message.lower()
    assert config.consecutive_failure_count == 1


def test_execute_health_check_connection_error(execution_setup, monkeypatch):
    db, config, service, lease_token = execution_setup

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def request(self, method, url, **kwargs):
            raise httpx.ConnectError(
                "Connection refused",
                request=httpx.Request("GET", url),
            )

    monkeypatch.setattr(
        "cloudops.services.health_check_executor.httpx.Client",
        FakeClient,
    )

    result = execute_health_check(db, config.id, lease_token)

    assert result.status == "FAILURE"
    assert result.http_status_code is None
    assert "Connection refused" in result.error_message
    assert config.consecutive_failure_count == 1


def test_execute_health_check_resets_failure_count(
    execution_setup,
    monkeypatch,
):
    db, config, service, lease_token = execution_setup
    config.consecutive_failure_count = 3

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def request(self, method, url, **kwargs):
            return SimpleNamespace(status_code=200)

    monkeypatch.setattr(
        "cloudops.services.health_check_executor.httpx.Client",
        FakeClient,
    )

    result = execute_health_check(db, config.id, lease_token)

    assert result.status == "SUCCESS"
    assert config.consecutive_failure_count == 0


def test_execute_health_check_rejects_missing_config(execution_setup):
    db, config, service, lease_token = execution_setup
    db.scalar.return_value = None

    with pytest.raises(HealthCheckExecutionNotFoundError):
        execute_health_check(db, config.id, lease_token)

    db.add.assert_not_called()


def test_execute_health_check_rejects_stale_lease(execution_setup):
    db, config, service, lease_token = execution_setup

    with pytest.raises(HealthCheckExecutionSkippedError, match="stale or expired"):
        execute_health_check(db, config.id, uuid4())

    db.get.assert_not_called()
    db.add.assert_not_called()
    db.commit.assert_not_called()


def test_execute_health_check_rejects_expired_lease(execution_setup):
    db, config, service, lease_token = execution_setup
    config.execution_lease_until = datetime.now(UTC) - timedelta(seconds=1)

    with pytest.raises(HealthCheckExecutionSkippedError, match="stale or expired"):
        execute_health_check(db, config.id, lease_token)

    db.get.assert_not_called()
    db.add.assert_not_called()
    db.commit.assert_not_called()


@pytest.mark.parametrize(
    ("enabled", "active"),
    [
        (False, True),
        (True, False),
    ],
)
def test_execute_health_check_skips_disabled_or_inactive_service(
    execution_setup,
    enabled,
    active,
):
    db, config, service, lease_token = execution_setup
    config.is_enabled = enabled
    service.is_active = active

    with pytest.raises(HealthCheckExecutionSkippedError):
        execute_health_check(db, config.id, lease_token)

    assert config.execution_lease_token is None
    assert config.execution_lease_until is None
    db.commit.assert_called_once()
    db.add.assert_not_called()


def test_execute_health_check_creates_alert_when_threshold_is_reached(
    execution_setup,
    monkeypatch,
):
    db, config, service, lease_token = execution_setup
    config.consecutive_failure_count = 2

    create_alert = MagicMock()

    monkeypatch.setattr(
        "cloudops.services.health_check_executor.create_health_check_alert",
        create_alert,
    )

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def request(self, method, url, **kwargs):
            return SimpleNamespace(status_code=503)

    monkeypatch.setattr(
        "cloudops.services.health_check_executor.httpx.Client",
        FakeClient,
    )

    result = execute_health_check(db, config.id, lease_token)

    assert result.status == "FAILURE"
    assert config.consecutive_failure_count == 3
    create_alert.assert_called_once_with(
        db=db,
        config=config,
        result=result,
    )


def test_execute_health_check_does_not_create_duplicate_alert(
    execution_setup,
    monkeypatch,
):
    db, config, service, lease_token = execution_setup
    config.consecutive_failure_count = 3

    create_alert = MagicMock()

    monkeypatch.setattr(
        "cloudops.services.health_check_executor.create_health_check_alert",
        create_alert,
    )

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def request(self, method, url, **kwargs):
            return SimpleNamespace(status_code=503)

    monkeypatch.setattr(
        "cloudops.services.health_check_executor.httpx.Client",
        FakeClient,
    )

    result = execute_health_check(db, config.id, lease_token)

    assert result.status == "FAILURE"
    assert config.consecutive_failure_count == 4
    create_alert.assert_not_called()


def test_execute_health_check_does_not_create_alert_below_threshold(
    execution_setup,
    monkeypatch,
):
    db, config, service, lease_token = execution_setup
    config.consecutive_failure_count = 1

    create_alert = MagicMock()

    monkeypatch.setattr(
        "cloudops.services.health_check_executor.create_health_check_alert",
        create_alert,
    )

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def request(self, method, url, **kwargs):
            return SimpleNamespace(status_code=503)

    monkeypatch.setattr(
        "cloudops.services.health_check_executor.httpx.Client",
        FakeClient,
    )

    result = execute_health_check(db, config.id, lease_token)

    assert result.status == "FAILURE"
    assert config.consecutive_failure_count == 2
    create_alert.assert_not_called()


def test_recovery_resolves_alert_and_incident_when_no_alerts_remain(
    execution_setup,
):
    from cloudops.services.health_check_executor import (
        _resolve_recovered_health_check_alerts,
    )

    db, config, service, lease_token = execution_setup

    incident_id = uuid4()
    incident = SimpleNamespace(
        id=incident_id,
        status="OPEN",
        resolved_at=None,
    )
    alert = SimpleNamespace(
        id=uuid4(),
        incident_id=incident_id,
        resolved_at=None,
        processing_status="PENDING",
    )
    result = SimpleNamespace(id=uuid4())

    db.scalars.return_value.all.return_value = [alert]
    db.scalars.side_effect = [
        MagicMock(all=MagicMock(return_value=[alert])),
        MagicMock(all=MagicMock(return_value=[incident])),
    ]
    db.scalar.return_value = 0

    _resolve_recovered_health_check_alerts(
        db=db,
        config_id=config.id,
        result=result,
    )

    assert alert.resolved_at is not None
    assert incident.status == "RESOLVED"
    assert incident.resolved_at is not None
    assert db.add.call_count == 3


def test_recovery_keeps_incident_open_while_other_alert_is_unresolved(
    execution_setup,
):
    from cloudops.services.health_check_executor import (
        _resolve_recovered_health_check_alerts,
    )

    db, config, service, lease_token = execution_setup

    incident_id = uuid4()
    incident = SimpleNamespace(
        id=incident_id,
        status="OPEN",
        resolved_at=None,
    )
    alert = SimpleNamespace(
        id=uuid4(),
        incident_id=incident_id,
        resolved_at=None,
        processing_status="PENDING",
    )
    result = SimpleNamespace(id=uuid4())

    db.scalars.side_effect = [
        MagicMock(all=MagicMock(return_value=[alert])),
        MagicMock(all=MagicMock(return_value=[incident])),
    ]
    db.scalar.return_value = 1

    _resolve_recovered_health_check_alerts(
        db=db,
        config_id=config.id,
        result=result,
    )

    assert alert.resolved_at is not None
    assert incident.status == "OPEN"
    assert incident.resolved_at is None
    assert db.add.call_count == 1


def test_recovery_resolves_alert_without_linked_incident(
    execution_setup,
):
    from cloudops.services.health_check_executor import (
        _resolve_recovered_health_check_alerts,
    )

    db, config, service, lease_token = execution_setup

    alert = SimpleNamespace(
        id=uuid4(),
        incident_id=None,
        resolved_at=None,
        processing_status="PENDING",
    )
    result = SimpleNamespace(id=uuid4())

    db.scalars.return_value.all.return_value = [alert]

    _resolve_recovered_health_check_alerts(
        db=db,
        config_id=config.id,
        result=result,
    )

    assert alert.resolved_at is not None
    db.add.assert_not_called()

def test_execute_health_check_rejects_unsafe_destination(
    execution_setup,
    monkeypatch,
):
    from cloudops.core.url_security import UnsafeServiceURL

    db, config, service, lease_token = execution_setup

    def reject_destination(url):
        raise UnsafeServiceURL(
            "Service URLs must resolve exclusively to public IP addresses."
        )

    def unexpected_client(**kwargs):
        pytest.fail("HTTP client must not be created for an unsafe destination.")

    monkeypatch.setattr(
        "cloudops.services.health_check_executor.resolve_public_service_url",
        reject_destination,
    )
    monkeypatch.setattr(
        "cloudops.services.health_check_executor.httpx.Client",
        unexpected_client,
    )

    result = execute_health_check(db, config.id, lease_token)

    assert result.status == "FAILURE"
    assert result.http_status_code is None
    assert "public IP addresses" in result.error_message
    assert config.consecutive_failure_count == 1
    assert config.execution_lease_token is None
    assert config.execution_lease_until is None