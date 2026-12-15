from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.core import rate_limit


@pytest.fixture
def integration_id():
    return uuid4()


@pytest.fixture
def mock_settings(monkeypatch):
    settings = MagicMock()
    settings.alert_ingestion_rate_limit_requests = 60
    settings.alert_ingestion_rate_limit_window_seconds = 60

    monkeypatch.setattr(
        rate_limit,
        "get_settings",
        lambda: settings,
    )
    return settings


def test_rate_limit_allows_request(
    monkeypatch,
    integration_id,
    mock_settings,
):
    redis_client = MagicMock()
    redis_client.eval.return_value = [1, 0]

    monkeypatch.setattr(
        rate_limit,
        "get_redis_client",
        lambda: redis_client,
    )
    monkeypatch.setattr(rate_limit, "time_ns", lambda: 1_000_000_000)

    allowed, retry_after = rate_limit.check_rate_limit(integration_id)

    assert allowed is True
    assert retry_after == 0

    redis_client.eval.assert_called_once()
    args = redis_client.eval.call_args.args

    assert args[1] == 1
    assert args[2] == f"alert-ingestion:{integration_id}"
    assert args[4] == 60_000
    assert args[5] == 60


def test_rate_limit_rejects_excess_request(
    monkeypatch,
    integration_id,
    mock_settings,
):
    redis_client = MagicMock()
    redis_client.eval.return_value = [0, 15_500]

    monkeypatch.setattr(
        rate_limit,
        "get_redis_client",
        lambda: redis_client,
    )

    allowed, retry_after = rate_limit.check_rate_limit(integration_id)

    assert allowed is False
    assert retry_after == 16


def test_rate_limit_uses_separate_key_per_integration(
    monkeypatch,
    mock_settings,
):
    redis_client = MagicMock()
    redis_client.eval.return_value = [1, 0]

    monkeypatch.setattr(
        rate_limit,
        "get_redis_client",
        lambda: redis_client,
    )

    first_integration = uuid4()
    second_integration = uuid4()

    rate_limit.check_rate_limit(first_integration)
    rate_limit.check_rate_limit(second_integration)

    keys = [
        call.args[2]
        for call in redis_client.eval.call_args_list
    ]

    assert keys == [
        f"alert-ingestion:{first_integration}",
        f"alert-ingestion:{second_integration}",
    ]


def test_rate_limit_propagates_redis_errors(
    monkeypatch,
    integration_id,
    mock_settings,
):
    redis_client = MagicMock()
    redis_client.eval.side_effect = ConnectionError("Redis unavailable")

    monkeypatch.setattr(
        rate_limit,
        "get_redis_client",
        lambda: redis_client,
    )

    with pytest.raises(ConnectionError, match="Redis unavailable"):
        rate_limit.check_rate_limit(integration_id)
