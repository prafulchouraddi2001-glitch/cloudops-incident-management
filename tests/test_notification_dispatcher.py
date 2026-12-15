from types import SimpleNamespace
from uuid import uuid4

import pytest

from cloudops.services import notification_dispatcher


def test_dispatch_publishes_after_committing_leases(monkeypatch):
    lock_token = uuid4()
    delivery = SimpleNamespace(
        id=uuid4(),
        lock_token=lock_token,
    )
    calls = []

    db = SimpleNamespace(
        commit=lambda: calls.append("commit"),
    )

    settings = SimpleNamespace(
        notification_batch_size=100,
        notification_lease_seconds=60,
        notification_max_attempts=5,
        notification_retry_delay_seconds=60,
    )

    monkeypatch.setattr(
        notification_dispatcher,
        "get_settings",
        lambda: settings,
    )
    monkeypatch.setattr(
        notification_dispatcher,
        "claim_pending_notification_deliveries",
        lambda **kwargs: [delivery],
    )

    def enqueue(notification_id, token):
        calls.append("enqueue")
        assert notification_id == str(delivery.id)
        assert token == str(lock_token)

    result = notification_dispatcher.dispatch_pending_notifications(
        db=db,
        enqueue_task=enqueue,
    )

    assert calls == ["commit", "enqueue"]
    assert result == {
        "claimed": 1,
        "published": 1,
        "failed": 0,
    }


def test_dispatch_records_broker_failure(monkeypatch):
    lock_token = uuid4()
    delivery = SimpleNamespace(
        id=uuid4(),
        lock_token=lock_token,
    )
    calls = []
    db = SimpleNamespace(
        commit=lambda: calls.append("commit"),
        rollback=lambda: calls.append("rollback"),
    )

    settings = SimpleNamespace(
        notification_batch_size=100,
        notification_lease_seconds=60,
        notification_max_attempts=5,
        notification_retry_delay_seconds=60,
    )

    monkeypatch.setattr(
        notification_dispatcher,
        "get_settings",
        lambda: settings,
    )
    monkeypatch.setattr(
        notification_dispatcher,
        "claim_pending_notification_deliveries",
        lambda **kwargs: [delivery],
    )

    def mark_failed(**kwargs):
        assert kwargs["notification_id"] == delivery.id
        assert kwargs["lock_token"] == lock_token
        assert "RuntimeError" in kwargs["error_message"]
        assert kwargs["max_attempts"] == 5
        assert kwargs["retry_delay_seconds"] == 60
        calls.append("mark_failed")
        return True

    monkeypatch.setattr(
        notification_dispatcher,
        "mark_notification_delivery_failed",
        mark_failed,
    )

    def enqueue(notification_id, token):
        raise RuntimeError("Broker unavailable")

    result = notification_dispatcher.dispatch_pending_notifications(
        db=db,
        enqueue_task=enqueue,
    )

    assert calls == [
        "commit",
        "rollback",
        "mark_failed",
        "commit",
    ]
    assert result == {
        "claimed": 1,
        "published": 0,
        "failed": 1,
    }

def test_dispatch_rejects_delivery_without_lock_token(monkeypatch):
    delivery = SimpleNamespace(
        id=uuid4(),
        lock_token=None,
    )
    db = SimpleNamespace(commit=lambda: None)

    settings = SimpleNamespace(
        notification_batch_size=100,
        notification_lease_seconds=60,
        notification_max_attempts=5,
        notification_retry_delay_seconds=60,
    )

    monkeypatch.setattr(
        notification_dispatcher,
        "get_settings",
        lambda: settings,
    )
    monkeypatch.setattr(
        notification_dispatcher,
        "claim_pending_notification_deliveries",
        lambda **kwargs: [delivery],
    )

    def enqueue(notification_id, token):
        raise AssertionError("Must not enqueue without a lock token")

    with pytest.raises(RuntimeError, match="no lock token"):
        notification_dispatcher.dispatch_pending_notifications(
            db=db,
            enqueue_task=enqueue,
        )

def test_dispatch_propagates_failure_recording_database_error(
    monkeypatch,
):
    delivery = SimpleNamespace(
        id=uuid4(),
        lock_token=uuid4(),
    )
    calls = []

    db = SimpleNamespace(
        commit=lambda: calls.append("commit"),
        rollback=lambda: calls.append("rollback"),
    )

    settings = SimpleNamespace(
        notification_batch_size=100,
        notification_lease_seconds=60,
        notification_max_attempts=5,
        notification_retry_delay_seconds=60,
    )

    monkeypatch.setattr(
        notification_dispatcher,
        "get_settings",
        lambda: settings,
    )
    monkeypatch.setattr(
        notification_dispatcher,
        "claim_pending_notification_deliveries",
        lambda **kwargs: [delivery],
    )

    def mark_failed(**kwargs):
        raise RuntimeError("Database unavailable")

    monkeypatch.setattr(
        notification_dispatcher,
        "mark_notification_delivery_failed",
        mark_failed,
    )

    with pytest.raises(RuntimeError, match="Database unavailable"):
        notification_dispatcher.dispatch_pending_notifications(
            db=db,
            enqueue_task=lambda *args: (
                (_ for _ in ()).throw(RuntimeError("Broker unavailable"))
            ),
        )

    assert calls == ["commit", "rollback"]