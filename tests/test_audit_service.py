from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.services import audit as service


def test_list_audit_logs_records_access(monkeypatch):
    db = MagicMock()
    actor_id = uuid4()
    audit_logs = [object(), object()]
    captured = {}

    monkeypatch.setattr(
        service,
        "get_audit_logs",
        lambda **kwargs: audit_logs,
    )

    def fake_create_audit_log(**kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(
        service,
        "create_audit_log",
        fake_create_audit_log,
    )

    result = service.list_audit_logs(
        db=db,
        actor_id=actor_id,
        action="SERVICE_CREATED",
        limit=25,
        offset=10,
    )

    assert result == audit_logs
    assert captured["actor_id"] == actor_id
    assert captured["action"] == "AUDIT_LOGS_VIEWED"
    assert captured["resource_type"] == "AUDIT_LOG"
    assert captured["resource_id"] is None
    assert captured["metadata"] == {"result_count": 2}


def test_retrieve_audit_log_records_access(monkeypatch):
    db = MagicMock()
    actor_id = uuid4()
    audit_id = uuid4()
    audit_log = object()
    captured = {}

    monkeypatch.setattr(
        service,
        "get_audit_log_by_id",
        lambda db, audit_id: audit_log,
    )

    def fake_create_audit_log(**kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(
        service,
        "create_audit_log",
        fake_create_audit_log,
    )

    result = service.retrieve_audit_log(
        db=db,
        audit_id=audit_id,
        actor_id=actor_id,
    )

    assert result is audit_log
    assert captured["actor_id"] == actor_id
    assert captured["action"] == "AUDIT_LOG_VIEWED"
    assert captured["resource_type"] == "AUDIT_LOG"
    assert captured["resource_id"] == audit_id
    assert captured["metadata"] == {"found": True}


def test_retrieve_missing_audit_log_records_access(monkeypatch):
    db = MagicMock()
    actor_id = uuid4()
    audit_id = uuid4()
    captured = {}

    monkeypatch.setattr(
        service,
        "get_audit_log_by_id",
        lambda db, audit_id: None,
    )

    def fake_create_audit_log(**kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(
        service,
        "create_audit_log",
        fake_create_audit_log,
    )

    with pytest.raises(service.AuditLogNotFoundError):
        service.retrieve_audit_log(
            db=db,
            audit_id=audit_id,
            actor_id=actor_id,
        )

    assert captured["actor_id"] == actor_id
    assert captured["action"] == "AUDIT_LOG_VIEWED"
    assert captured["resource_id"] == audit_id
    assert captured["metadata"] == {"found": False}
