
import pytest
from pydantic import ValidationError

from cloudops.schemas.health_check import (
    HealthCheckConfigCreate,
    HealthCheckConfigUpdate,
)


def test_create_health_check_config_with_valid_data() -> None:
    config = HealthCheckConfigCreate(
        name="Payment API Health",
        endpoint_path="/health",
        http_method="get",
        interval_seconds=60,
        timeout_seconds=10,
    )

    assert config.name == "Payment API Health"
    assert config.http_method == "GET"
    assert config.expected_status_code == 200
    assert config.failure_threshold == 3


def test_create_health_check_rejects_invalid_http_method() -> None:
    with pytest.raises(ValidationError):
        HealthCheckConfigCreate(
            name="Payment API Health",
            endpoint_path="/health",
            http_method="POST",
            interval_seconds=60,
            timeout_seconds=10,
        )


def test_create_health_check_rejects_timeout_above_interval() -> None:
    with pytest.raises(ValidationError):
        HealthCheckConfigCreate(
            name="Payment API Health",
            endpoint_path="/health",
            interval_seconds=30,
            timeout_seconds=60,
        )


def test_create_health_check_rejects_whitespace_name() -> None:
    with pytest.raises(ValidationError):
        HealthCheckConfigCreate(
            name="   ",
            endpoint_path="/health",
            interval_seconds=60,
            timeout_seconds=10,
        )


def test_update_health_check_rejects_empty_payload() -> None:
    with pytest.raises(ValidationError):
        HealthCheckConfigUpdate()


def test_update_health_check_rejects_null_name() -> None:
    with pytest.raises(ValidationError):
        HealthCheckConfigUpdate(name=None)


def test_update_health_check_accepts_valid_partial_update() -> None:
    update = HealthCheckConfigUpdate(
        interval_seconds=120,
    )

    assert update.interval_seconds == 120


def test_update_health_check_rejects_timeout_above_interval() -> None:
    with pytest.raises(ValidationError):
        HealthCheckConfigUpdate(
            interval_seconds=30,
            timeout_seconds=60,
        )
