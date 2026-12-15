from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from cloudops.repositories import health_check as repository
from cloudops.schemas.health_check import (
    HealthCheckConfigCreate,
    HealthCheckConfigUpdate,
)


@pytest.fixture
def mock_db() -> MagicMock:
    return MagicMock()


def test_get_health_check_config_by_id(mock_db: MagicMock) -> None:
    config = object()
    mock_db.scalar.return_value = config

    result = repository.get_health_check_config_by_id(
        mock_db,
        uuid4(),
        uuid4(),
    )

    assert result is config
    mock_db.scalar.assert_called_once()


def test_get_health_check_configs(mock_db: MagicMock) -> None:
    configs = [object(), object()]
    mock_db.scalars.return_value.all.return_value = configs

    result = repository.get_health_check_configs(mock_db, uuid4())

    assert result == configs
    mock_db.scalars.assert_called_once()


def test_create_health_check_config(mock_db: MagicMock) -> None:
    service_id = uuid4()
    config_data = HealthCheckConfigCreate(
        name="Payment API Health",
        endpoint_path="/health",
        interval_seconds=60,
        timeout_seconds=10,
    )

    result = repository.create_health_check_config(
        mock_db,
        service_id,
        config_data,
    )

    created_config = mock_db.add.call_args.args[0]

    assert result is created_config
    assert created_config.service_id == service_id
    assert created_config.name == "Payment API Health"
    assert created_config.endpoint_path == "/health"
    assert created_config.interval_seconds == 60
    mock_db.flush.assert_called_once()
    mock_db.refresh.assert_called_once_with(created_config)


def test_update_health_check_config(mock_db: MagicMock) -> None:
    config = SimpleNamespace(
        name="Old Health Check",
        interval_seconds=60,
    )
    update_data = HealthCheckConfigUpdate(
        name="Updated Health Check",
        interval_seconds=120,
    )

    result = repository.update_health_check_config(
        mock_db,
        config,
        update_data,
    )

    assert result is config
    assert config.name == "Updated Health Check"
    assert config.interval_seconds == 120
    mock_db.flush.assert_called_once()
    mock_db.refresh.assert_called_once_with(config)


def test_delete_health_check_config(mock_db: MagicMock) -> None:
    config = object()

    repository.delete_health_check_config(mock_db, config)

    mock_db.delete.assert_called_once_with(config)
    mock_db.flush.assert_called_once()


def test_create_health_check_result(mock_db: MagicMock) -> None:
    config_id = uuid4()
    service_id = uuid4()

    result = repository.create_health_check_result(
        db=mock_db,
        config_id=config_id,
        service_id=service_id,
        status="SUCCESS",
        response_time_ms=125,
        http_status_code=200,
    )

    created_result = mock_db.add.call_args.args[0]

    assert result is created_result
    assert created_result.config_id == config_id
    assert created_result.service_id == service_id
    assert created_result.status == "SUCCESS"
    assert created_result.response_time_ms == 125
    assert created_result.http_status_code == 200
    mock_db.flush.assert_called_once()
    mock_db.refresh.assert_called_once_with(created_result)


def test_get_health_check_results(mock_db: MagicMock) -> None:
    results = [object(), object()]
    mock_db.scalars.return_value.all.return_value = results

    service_id = uuid4()
    config_id = uuid4()
    start_date = datetime(2026, 1, 1, tzinfo=UTC)
    end_date = datetime(2026, 1, 31, tzinfo=UTC)

    result = repository.get_health_check_results(
        db=mock_db,
        service_id=service_id,
        config_id=config_id,
        limit=50,
        offset=10,
        start_date=start_date,
        end_date=end_date,
    )

    assert result == results
    mock_db.scalars.assert_called_once()

    statement = mock_db.scalars.call_args.args[0]
    compiled_sql = str(statement.compile(dialect=postgresql.dialect()))

    assert "health_check_results.service_id" in compiled_sql
    assert "health_check_results.config_id" in compiled_sql
    assert "health_check_results.checked_at >=" in compiled_sql
    assert "health_check_results.checked_at <=" in compiled_sql
    assert "ORDER BY health_check_results.checked_at DESC" in compiled_sql
    assert "LIMIT" in compiled_sql
    assert "OFFSET" in compiled_sql


def test_get_health_check_summary(mock_db: MagicMock) -> None:
    service_id = uuid4()

    aggregate = SimpleNamespace(
        total_checks=100,
        successful_checks=90,
        failed_checks=8,
        timed_out_checks=2,
        average_response_time_ms=45.5,
    )
    latest = SimpleNamespace(
        status="SUCCESS",
        checked_at="2026-01-01T00:00:00Z",
    )

    mock_db.execute.side_effect = [
        SimpleNamespace(one=lambda: aggregate),
        SimpleNamespace(first=lambda: latest),
    ]

    result = repository.get_health_check_summary(
        db=mock_db,
        service_id=service_id,
    )

    assert result == {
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

    assert mock_db.execute.call_count == 2

    aggregate_sql = str(
        mock_db.execute.call_args_list[0]
        .args[0]
        .compile(
            dialect=postgresql.dialect(),
        )
    )

    latest_sql = str(
        mock_db.execute.call_args_list[1]
        .args[0]
        .compile(
            dialect=postgresql.dialect(),
        )
    )

    assert "health_check_results.service_id" in aggregate_sql
    assert "FILTER (WHERE" in aggregate_sql
    assert "avg(health_check_results.response_time_ms)" in aggregate_sql
    assert "health_check_results.service_id" in latest_sql
    assert "ORDER BY health_check_results.checked_at DESC" in latest_sql
    assert "health_check_results.id DESC" in latest_sql


def test_get_health_check_summary_with_no_results(
    mock_db: MagicMock,
) -> None:
    service_id = uuid4()

    aggregate = SimpleNamespace(
        total_checks=0,
        successful_checks=0,
        failed_checks=0,
        timed_out_checks=0,
        average_response_time_ms=None,
    )

    mock_db.execute.side_effect = [
        SimpleNamespace(one=lambda: aggregate),
        SimpleNamespace(first=lambda: None),
    ]

    result = repository.get_health_check_summary(
        db=mock_db,
        service_id=service_id,
    )

    assert result == {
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

    assert mock_db.execute.call_count == 2

    aggregate_sql = str(
        mock_db.execute.call_args_list[0]
        .args[0]
        .compile(
            dialect=postgresql.dialect(),
        )
    )

    latest_sql = str(
        mock_db.execute.call_args_list[1]
        .args[0]
        .compile(
            dialect=postgresql.dialect(),
        )
    )

    assert "health_check_results.service_id" in aggregate_sql
    assert "FILTER (WHERE" in aggregate_sql
    assert "avg(health_check_results.response_time_ms)" in aggregate_sql
    assert "health_check_results.service_id" in latest_sql
    assert "ORDER BY health_check_results.checked_at DESC" in latest_sql
    assert "health_check_results.id DESC" in latest_sql
