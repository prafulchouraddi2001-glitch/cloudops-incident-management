from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.services.health_check_executor import (
    HealthCheckExecutionNotFoundError,
    HealthCheckExecutionSkippedError,
)
from cloudops.workers.health_checks import execute_health_check_task


@pytest.fixture
def mock_session():
    return MagicMock()


def test_worker_executes_health_check_and_commits(
    mock_session,
    monkeypatch,
):
    config_id = uuid4()
    lease_token = uuid4()
    result_id = uuid4()
    service_id = uuid4()

    result = SimpleNamespace(
        id=result_id,
        config_id=config_id,
        service_id=service_id,
        status="SUCCESS",
        response_time_ms=42,
        http_status_code=200,
    )

    factory = MagicMock(return_value=mock_session)

    monkeypatch.setattr(
        "cloudops.workers.health_checks.get_session_factory",
        lambda: factory,
    )

    def fake_execute(*, db, config_id, lease_token):
        assert db is mock_session
        assert config_id == expected_config_id
        assert lease_token == expected_lease_token
        return result

    expected_config_id = config_id
    expected_lease_token = lease_token

    monkeypatch.setattr(
        "cloudops.workers.health_checks.execute_health_check",
        fake_execute,
    )

    response = execute_health_check_task.run(
        str(config_id),
        str(lease_token),
    )

    assert response["execution"] == "COMPLETED"
    assert response["result_id"] == str(result_id)
    assert response["status"] == "SUCCESS"
    mock_session.commit.assert_called_once()
    mock_session.rollback.assert_not_called()
    mock_session.close.assert_called_once()


@pytest.mark.parametrize(
    "exception",
    [
        HealthCheckExecutionNotFoundError("Configuration not found."),
        HealthCheckExecutionSkippedError("Configuration is disabled."),
    ],
)
def test_worker_returns_skipped_and_rolls_back(
    mock_session,
    monkeypatch,
    exception,
):
    config_id = uuid4()
    lease_token = uuid4()

    factory = MagicMock(return_value=mock_session)

    monkeypatch.setattr(
        "cloudops.workers.health_checks.get_session_factory",
        lambda: factory,
    )

    def raise_execution_error(*, db, config_id, lease_token):
        raise exception

    monkeypatch.setattr(
        "cloudops.workers.health_checks.execute_health_check",
        raise_execution_error,
    )

    response = execute_health_check_task.run(
        str(config_id),
        str(lease_token),
    )

    assert response["execution"] == "SKIPPED"
    assert response["config_id"] == str(config_id)
    mock_session.rollback.assert_called_once()
    mock_session.commit.assert_not_called()
    mock_session.close.assert_called_once()


def test_worker_rolls_back_and_reraises_unexpected_error(
    mock_session,
    monkeypatch,
):
    config_id = uuid4()
    lease_token = uuid4()

    factory = MagicMock(return_value=mock_session)

    monkeypatch.setattr(
        "cloudops.workers.health_checks.get_session_factory",
        lambda: factory,
    )

    def raise_unexpected_error(*, db, config_id, lease_token):
        raise RuntimeError("Unexpected database failure")

    monkeypatch.setattr(
        "cloudops.workers.health_checks.execute_health_check",
        raise_unexpected_error,
    )

    with pytest.raises(RuntimeError, match="Unexpected database failure"):
        execute_health_check_task.run(
            str(config_id),
            str(lease_token),
        )

    mock_session.rollback.assert_called_once()
    mock_session.commit.assert_not_called()
    mock_session.close.assert_called_once()
