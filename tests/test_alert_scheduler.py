from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql

from cloudops.services.alert_scheduler import dispatch_pending_alerts


def test_dispatch_pending_alerts_returns_zero_when_empty():
    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    result = dispatch_pending_alerts(
        db=db,
        enqueue_task=MagicMock(),
    )

    assert result == {
        "claimed": 0,
        "dispatched": 0,
        "failed": 0,
    }
    db.commit.assert_not_called()


def test_dispatch_pending_alerts_enqueues_alerts_and_commits():
    alert_one = SimpleNamespace(id=uuid4())
    alert_two = SimpleNamespace(id=uuid4())

    db = MagicMock()
    db.scalars.return_value.all.return_value = [
        alert_one,
        alert_two,
    ]

    enqueue_task = MagicMock()

    result = dispatch_pending_alerts(
        db=db,
        enqueue_task=enqueue_task,
    )

    assert result == {
        "claimed": 2,
        "dispatched": 2,
        "failed": 0,
    }

    assert enqueue_task.call_count == 2
    enqueue_task.assert_any_call(str(alert_one.id))
    enqueue_task.assert_any_call(str(alert_two.id))
    db.commit.assert_called_once()


def test_dispatch_pending_alerts_continues_after_enqueue_failure():
    alert_one = SimpleNamespace(id=uuid4())
    alert_two = SimpleNamespace(id=uuid4())

    db = MagicMock()
    db.scalars.return_value.all.return_value = [
        alert_one,
        alert_two,
    ]

    enqueue_task = MagicMock(
        side_effect=[
            RuntimeError("Broker unavailable"),
            None,
        ]
    )

    result = dispatch_pending_alerts(
        db=db,
        enqueue_task=enqueue_task,
    )

    assert result == {
        "claimed": 2,
        "dispatched": 1,
        "failed": 1,
    }

    assert enqueue_task.call_count == 2
    db.commit.assert_called_once()


def test_dispatch_pending_alerts_rejects_invalid_batch_size():
    db = MagicMock()

    with pytest.raises(
        ValueError,
        match="batch_size must be greater than zero",
    ):
        dispatch_pending_alerts(
            db=db,
            enqueue_task=MagicMock(),
            batch_size=0,
        )


def test_dispatch_pending_alerts_only_selects_new_or_due_alerts():
    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    dispatch_pending_alerts(
        db=db,
        enqueue_task=MagicMock(),
    )

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "alerts.processing_status =" in sql
    assert "alerts.resolved_at IS NULL" in sql
    assert "alerts.next_retry_at IS NULL" in sql
    assert "alerts.next_retry_at <=" in sql
