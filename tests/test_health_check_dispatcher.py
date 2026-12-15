from unittest.mock import MagicMock

from cloudops.workers.dispatcher import dispatch_due_health_checks_task


def test_dispatcher_calls_scheduler_and_closes_session(monkeypatch):
    mock_session = MagicMock()
    mock_factory = MagicMock(return_value=mock_session)

    expected_result = {
        "claimed": 2,
        "dispatched": 2,
        "failed": 0,
    }

    scheduler = MagicMock(return_value=expected_result)

    monkeypatch.setattr(
        "cloudops.workers.dispatcher.get_session_factory",
        lambda: mock_factory,
    )
    monkeypatch.setattr(
        "cloudops.workers.dispatcher.dispatch_due_health_checks",
        scheduler,
    )

    result = dispatch_due_health_checks_task.run()

    assert result == expected_result
    scheduler.assert_called_once()
    assert scheduler.call_args.kwargs["db"] is mock_session
    assert callable(scheduler.call_args.kwargs["enqueue_task"])
    mock_session.close.assert_called_once()
    mock_session.rollback.assert_not_called()


def test_dispatcher_rolls_back_on_unexpected_error(monkeypatch):
    mock_session = MagicMock()
    mock_factory = MagicMock(return_value=mock_session)

    scheduler = MagicMock(side_effect=RuntimeError("Database unavailable"))

    monkeypatch.setattr(
        "cloudops.workers.dispatcher.get_session_factory",
        lambda: mock_factory,
    )
    monkeypatch.setattr(
        "cloudops.workers.dispatcher.dispatch_due_health_checks",
        scheduler,
    )

    import pytest

    with pytest.raises(RuntimeError, match="Database unavailable"):
        dispatch_due_health_checks_task.run()

    mock_session.rollback.assert_called_once()
    mock_session.close.assert_called_once()
