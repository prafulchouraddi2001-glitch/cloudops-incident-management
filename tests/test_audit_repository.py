from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from cloudops.repositories import audit as repository


def test_create_audit_log():
    db = MagicMock()

    actor_id = uuid4()
    resource_id = uuid4()
    metadata = {"name": "Payment API"}

    result = repository.create_audit_log(
        db=db,
        actor_id=actor_id,
        action="SERVICE_CREATED",
        resource_type="SERVICE",
        resource_id=resource_id,
        metadata=metadata,
        request_id="test-request",
    )

    audit_log = db.add.call_args.args[0]

    assert result is audit_log
    assert audit_log.actor_id == actor_id
    assert audit_log.action == "SERVICE_CREATED"
    assert audit_log.resource_type == "SERVICE"
    assert audit_log.resource_id == resource_id
    assert audit_log.metadata_ == metadata
    assert audit_log.request_id == "test-request"

    db.flush.assert_called_once()
    db.refresh.assert_called_once_with(audit_log)


def test_get_audit_logs_returns_list():
    db = MagicMock()
    audit_logs = [object(), object()]
    db.scalars.return_value.all.return_value = audit_logs

    result = repository.get_audit_logs(db)

    assert result == audit_logs
    db.scalars.assert_called_once()


def test_get_audit_logs_applies_filters_and_pagination():
    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    actor_id = uuid4()
    resource_id = uuid4()
    created_after = datetime(2026, 12, 1, tzinfo=UTC)
    created_before = datetime(2026, 12, 9, tzinfo=UTC)

    repository.get_audit_logs(
        db=db,
        actor_id=actor_id,
        action="SERVICE_CREATED",
        resource_type="SERVICE",
        resource_id=resource_id,
        request_id="test-request",
        created_after=created_after,
        created_before=created_before,
        limit=25,
        offset=10,
    )

    statement = db.scalars.call_args.args[0]
    compiled = str(statement.compile(dialect=postgresql.dialect()))

    assert "audit_logs.actor_id =" in compiled
    assert "audit_logs.action =" in compiled
    assert "audit_logs.resource_type =" in compiled
    assert "audit_logs.resource_id =" in compiled
    assert "audit_logs.request_id =" in compiled
    assert "audit_logs.created_at >=" in compiled
    assert "audit_logs.created_at <=" in compiled
    assert "ORDER BY" in compiled
    assert "LIMIT" in compiled
    assert "OFFSET" in compiled


def test_get_audit_log_by_id():
    db = MagicMock()
    audit_log = object()
    audit_id = uuid4()
    db.scalar.return_value = audit_log

    result = repository.get_audit_log_by_id(db, audit_id)

    assert result is audit_log
    db.scalar.assert_called_once()

    statement = db.scalar.call_args.args[0]
    compiled = str(statement.compile(dialect=postgresql.dialect()))

    assert "audit_logs.id =" in compiled
