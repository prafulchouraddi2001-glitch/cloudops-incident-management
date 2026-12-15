from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from sqlalchemy.dialects import postgresql

from cloudops.services.health_check_scheduler import (
    LEASE_GRACE_SECONDS,
    dispatch_due_health_checks,
)


@pytest.fixture
def scheduler_setup():
    now = datetime.now(UTC)

    config = SimpleNamespace(
        id=uuid4(),
        interval_seconds=60,
        timeout_seconds=5,
        next_execution_at=now - timedelta(seconds=10),
        execution_lease_token=None,
        execution_lease_until=None,
    )

    db = MagicMock()
    db.scalars.return_value.all.return_value = [config]

    enqueue_task = MagicMock()

    return db, config, enqueue_task, now


def test_dispatches_due_health_checks(scheduler_setup):
    db, config, enqueue_task, now = scheduler_setup

    result = dispatch_due_health_checks(
        db=db,
        enqueue_task=enqueue_task,
        now=now,
    )

    assert result == {
        "claimed": 1,
        "dispatched": 1,
        "failed": 0,
    }

    enqueue_task.assert_called_once()

    dispatched_config_id, dispatched_token = enqueue_task.call_args.args

    assert dispatched_config_id == str(config.id)
    assert UUID(dispatched_token) == config.execution_lease_token
    assert config.next_execution_at == now + timedelta(seconds=60)
    assert config.execution_lease_until == now + timedelta(seconds=5 + LEASE_GRACE_SECONDS)

    db.commit.assert_called_once()


def test_returns_zero_when_no_checks_are_due(scheduler_setup):
    db, config, enqueue_task, now = scheduler_setup
    db.scalars.return_value.all.return_value = []

    result = dispatch_due_health_checks(
        db=db,
        enqueue_task=enqueue_task,
        now=now,
    )

    assert result == {
        "claimed": 0,
        "dispatched": 0,
        "failed": 0,
    }

    enqueue_task.assert_not_called()
    db.commit.assert_not_called()


def test_restores_due_timestamp_when_dispatch_fails(scheduler_setup):
    db, config, enqueue_task, now = scheduler_setup
    enqueue_task.side_effect = RuntimeError("Redis unavailable")

    result = dispatch_due_health_checks(
        db=db,
        enqueue_task=enqueue_task,
        now=now,
    )

    assert result == {
        "claimed": 1,
        "dispatched": 0,
        "failed": 1,
    }

    assert config.next_execution_at == now + timedelta(seconds=60)
    assert config.execution_lease_token is not None
    assert config.execution_lease_until is not None

    db.execute.assert_called_once()
    db.commit.assert_called()


def test_continues_dispatching_after_one_submission_fails(scheduler_setup):
    db, config, enqueue_task, now = scheduler_setup

    second_config = SimpleNamespace(
        id=uuid4(),
        interval_seconds=120,
        timeout_seconds=10,
        next_execution_at=now - timedelta(seconds=20),
        execution_lease_token=None,
        execution_lease_until=None,
    )

    db.scalars.return_value.all.return_value = [
        config,
        second_config,
    ]

    enqueue_task.side_effect = [
        RuntimeError("Redis unavailable"),
        None,
    ]

    result = dispatch_due_health_checks(
        db=db,
        enqueue_task=enqueue_task,
        now=now,
    )

    assert result == {
        "claimed": 2,
        "dispatched": 1,
        "failed": 1,
    }

    assert enqueue_task.call_count == 2
    assert db.execute.call_count == 1
    assert db.commit.call_count >= 2

    first_token = config.execution_lease_token
    second_token = second_config.execution_lease_token

    assert first_token is not None
    assert second_token is not None
    assert first_token != second_token


def test_scheduler_query_uses_safe_database_row_locking(
    scheduler_setup,
):
    db, config, enqueue_task, now = scheduler_setup

    dispatch_due_health_checks(
        db=db,
        enqueue_task=enqueue_task,
        now=now,
    )

    statement = db.scalars.call_args.args[0]

    sql = str(
        statement.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )

    assert "health_check_configs.is_enabled IS true" in sql
    assert "services.is_active IS true" in sql
    assert "health_check_configs.next_execution_at" in sql
    assert "health_check_configs.execution_lease_token" in sql
    assert "health_check_configs.execution_lease_until" in sql
    assert "health_check_configs.execution_lease_until <=" in sql
    assert "FOR UPDATE" in sql
    assert statement._for_update_arg.skip_locked is True


def test_scheduler_rejects_naive_datetime(scheduler_setup):
    db, config, enqueue_task, now = scheduler_setup

    with pytest.raises(
        ValueError,
        match="timezone-aware",
    ):
        dispatch_due_health_checks(
            db=db,
            enqueue_task=enqueue_task,
            now=datetime(2026, 12, 6),
        )

    db.scalars.assert_not_called()
    enqueue_task.assert_not_called()


def test_scheduler_rejects_non_positive_batch_size(scheduler_setup):
    db, config, enqueue_task, now = scheduler_setup

    with pytest.raises(
        ValueError,
        match="greater than zero",
    ):
        dispatch_due_health_checks(
            db=db,
            enqueue_task=enqueue_task,
            batch_size=0,
            now=now,
        )

    db.scalars.assert_not_called()
    enqueue_task.assert_not_called()


def test_scheduler_handles_failure_to_restore_reservation(
    scheduler_setup,
):
    db, config, enqueue_task, now = scheduler_setup

    enqueue_task.side_effect = RuntimeError("Redis unavailable")
    db.execute.side_effect = RuntimeError("Database unavailable")

    result = dispatch_due_health_checks(
        db=db,
        enqueue_task=enqueue_task,
        now=now,
    )

    assert result == {
        "claimed": 1,
        "dispatched": 0,
        "failed": 1,
    }

    db.rollback.assert_called_once()
