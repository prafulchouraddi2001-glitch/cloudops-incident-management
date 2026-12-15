from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from cloudops.repositories.incident import (
    get_incident_events,
    get_incidents,
)


def test_get_incidents_with_filters():
    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    service_id = uuid4()
    operator_id = uuid4()
    start_date = datetime(2026, 1, 1, tzinfo=UTC)
    end_date = datetime(2026, 1, 31, tzinfo=UTC)

    result = get_incidents(
        db=db,
        service_id=service_id,
        status="OPEN",
        severity="HIGH",
        operator_id=operator_id,
        start_date=start_date,
        end_date=end_date,
        limit=50,
        offset=10,
    )

    assert result == []

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "incidents.service_id" in sql
    assert "incidents.status" in sql
    assert "incidents.severity" in sql
    assert "service_operator_assignments.operator_id" in sql
    assert "incidents.opened_at >=" in sql
    assert "incidents.opened_at <=" in sql
    assert "ORDER BY incidents.opened_at DESC" in sql

    assert service_id in compiled.params.values()
    assert operator_id in compiled.params.values()
    assert start_date in compiled.params.values()
    assert end_date in compiled.params.values()
    assert 50 in compiled.params.values()
    assert 10 in compiled.params.values()


def test_get_incident_events_with_date_filters_and_pagination():
    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    incident_id = uuid4()
    start_date = datetime(2026, 1, 1, tzinfo=UTC)
    end_date = datetime(2026, 1, 31, tzinfo=UTC)

    result = get_incident_events(
        db=db,
        incident_id=incident_id,
        start_date=start_date,
        end_date=end_date,
        limit=25,
        offset=5,
    )

    assert result == []

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "incident_events.incident_id" in sql
    assert "incident_events.created_at >=" in sql
    assert "incident_events.created_at <=" in sql
    assert "ORDER BY incident_events.created_at ASC" in sql
    assert "incident_events.id ASC" in sql
    assert "LIMIT" in sql
    assert "OFFSET" in sql

    assert incident_id in compiled.params.values()
    assert start_date in compiled.params.values()
    assert end_date in compiled.params.values()
    assert 25 in compiled.params.values()
    assert 5 in compiled.params.values()
