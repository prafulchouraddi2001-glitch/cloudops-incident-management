
from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from cloudops.repositories import alert as repository


def test_get_alerts_returns_alert_list():
    db = MagicMock()
    alerts = [object(), object()]
    db.scalars.return_value.all.return_value = alerts

    result = repository.get_alerts(db)

    assert result == alerts
    db.scalars.assert_called_once()


def test_get_alerts_applies_filters_and_pagination():
    db = MagicMock()
    db.scalars.return_value.all.return_value = []

    service_id = uuid4()
    incident_id = uuid4()
    operator_id = uuid4()
    start_date = datetime(2026, 1, 1, tzinfo=UTC)
    end_date = datetime(2026, 1, 31, tzinfo=UTC)

    repository.get_alerts(
        db=db,
        service_id=service_id,
        incident_id=incident_id,
        severity="HIGH",
        processing_status="PENDING",
        source_type="INTERNAL",
        operator_id=operator_id,
        start_date=start_date,
        end_date=end_date,
        limit=25,
        offset=10,
    )

    statement = db.scalars.call_args.args[0]
    compiled = str(statement.compile(dialect=postgresql.dialect()))

    assert "alerts.service_id =" in compiled
    assert "alerts.incident_id =" in compiled
    assert "alerts.severity =" in compiled
    assert "alerts.processing_status =" in compiled
    assert "alerts.source_type =" in compiled
    assert "service_operator_assignments" in compiled
    assert "alerts.received_at >=" in compiled
    assert "alerts.received_at <=" in compiled
    assert "LIMIT" in compiled
    assert "OFFSET" in compiled
    assert "ORDER BY" in compiled


def test_get_alert_by_id():
    db = MagicMock()
    alert = object()
    alert_id = uuid4()
    db.scalar.return_value = alert

    result = repository.get_alert_by_id(db, alert_id)

    assert result is alert
    db.scalar.assert_called_once()
