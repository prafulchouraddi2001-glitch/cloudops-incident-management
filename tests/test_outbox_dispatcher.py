
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from cloudops.services import outbox_dispatcher


def make_event(payload=None):
    return SimpleNamespace(
        id=uuid4(),
        locked_until=datetime.now(UTC) + timedelta(seconds=60),
        payload=payload if payload is not None else {"alert_id": str(uuid4())},
    )


def test_dispatch_publishes_after_committing_lease(monkeypatch):
    event = make_event()
    db = SimpleNamespace(commit=lambda: calls.append("commit"))

    calls = []

    monkeypatch.setattr(
        outbox_dispatcher,
        "claim_pending_outbox_events",
        lambda **kwargs: [event],
    )
    monkeypatch.setattr(
        outbox_dispatcher,
        "mark_outbox_event_published",
        lambda **kwargs: calls.append("mark_published") or True,
    )

    def enqueue(alert_id):
        calls.append("enqueue")
        assert alert_id == event.payload["alert_id"]

    result = outbox_dispatcher.dispatch_outbox_events(
        db=db,
        enqueue_task=enqueue,
    )

    assert calls == [
        "commit",
        "enqueue",
        "mark_published",
        "commit",
    ]
    assert result == {
        "claimed": 1,
        "published": 1,
        "failed": 0,
    }


def test_dispatch_records_broker_failure(monkeypatch):
    event = make_event()
    calls = []
    db = SimpleNamespace(
        commit=lambda: calls.append("commit"),
        rollback=lambda: calls.append("rollback"),
    )

    monkeypatch.setattr(
        outbox_dispatcher,
        "claim_pending_outbox_events",
        lambda **kwargs: [event],
    )

    def mark_failed(**kwargs):
        assert kwargs["event_id"] == event.id
        assert kwargs["lease_until"] == event.locked_until
        assert "Broker unavailable" in kwargs["error_message"]
        calls.append("mark_failed")
        return True

    monkeypatch.setattr(
        outbox_dispatcher,
        "mark_outbox_event_failed",
        mark_failed,
    )

    def enqueue(alert_id):
        raise RuntimeError("Broker unavailable")

    result = outbox_dispatcher.dispatch_outbox_events(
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


def test_dispatch_rejects_malformed_payload(monkeypatch):
    event = make_event(payload={})
    db = SimpleNamespace(
        commit=lambda: None,
        rollback=lambda: None,
    )
    failed_events = []

    monkeypatch.setattr(
        outbox_dispatcher,
        "claim_pending_outbox_events",
        lambda **kwargs: [event],
    )

    def mark_failed(**kwargs):
        failed_events.append(kwargs)
        return True

    monkeypatch.setattr(
        outbox_dispatcher,
        "mark_outbox_event_failed",
        mark_failed,
    )

    def enqueue(alert_id):
        pytest.fail("Task must not be enqueued for malformed payload")

    result = outbox_dispatcher.dispatch_outbox_events(
        db=db,
        enqueue_task=enqueue,
    )

    assert len(failed_events) == 1
    assert "alert_id" in failed_events[0]["error_message"]
    assert result == {
        "claimed": 1,
        "published": 0,
        "failed": 1,
    }


def test_dispatch_propagates_publish_outcome_database_error(monkeypatch):
    event = make_event()
    calls = []
    db = SimpleNamespace(commit=lambda: calls.append("commit"))

    monkeypatch.setattr(
        outbox_dispatcher,
        "claim_pending_outbox_events",
        lambda **kwargs: [event],
    )

    def mark_published(**kwargs):
        raise RuntimeError("Database unavailable")

    monkeypatch.setattr(
        outbox_dispatcher,
        "mark_outbox_event_published",
        mark_published,
    )

    with pytest.raises(RuntimeError, match="Database unavailable"):
        outbox_dispatcher.dispatch_outbox_events(
            db=db,
            enqueue_task=lambda alert_id: calls.append("enqueue"),
        )

    # Only the initial lease commit occurred.
    assert calls == ["commit", "enqueue"]
