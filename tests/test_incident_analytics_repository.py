from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from cloudops.repositories.incident import (
    get_incident_resolution_metrics,
    get_incident_summary,
)


def test_get_incident_summary():
    db = MagicMock()

    db.execute.return_value.all.return_value = [
        ("HIGH", "OPEN", 3),
        ("CRITICAL", "INVESTIGATING", 2),
        ("LOW", "RESOLVED", 1),
    ]

    result = get_incident_summary(db)

    assert result["total_incidents"] == 6
    assert result["by_severity"] == {
        "LOW": 1,
        "MEDIUM": 0,
        "HIGH": 3,
        "CRITICAL": 2,
    }
    assert result["by_status"] == {
        "OPEN": 3,
        "ACKNOWLEDGED": 0,
        "INVESTIGATING": 2,
        "RESOLVED": 1,
        "CLOSED": 0,
    }


def test_get_incident_summary_with_filters():
    db = MagicMock()
    db.execute.return_value.all.return_value = []

    service_id = uuid4()
    operator_id = uuid4()

    from datetime import UTC, datetime

    start_date = datetime(2026, 1, 1, tzinfo=UTC)
    end_date = datetime(2026, 12, 31, tzinfo=UTC)

    result = get_incident_summary(
        db=db,
        service_id=service_id,
        operator_id=operator_id,
        start_date=start_date,
        end_date=end_date,
    )

    assert result["total_incidents"] == 0

    sql = str(
        db.execute.call_args.args[0].compile(
            dialect=postgresql.dialect(),
        )
    )

    assert "incidents.service_id" in sql
    assert "service_operator_assignments.operator_id" in sql
    assert "incidents.opened_at >=" in sql
    assert "incidents.opened_at <=" in sql
    assert "GROUP BY incidents.severity, incidents.status" in sql


def test_get_incident_resolution_metrics():
    db = MagicMock()
    db.execute.return_value.one.return_value = SimpleNamespace(
        total_resolved_incidents=4,
        average_resolution_time_seconds=3600.0,
        median_resolution_time_seconds=2700.0,
    )

    result = get_incident_resolution_metrics(db)

    assert result == {
        "total_resolved_incidents": 4,
        "average_resolution_time_seconds": 3600.0,
        "median_resolution_time_seconds": 2700.0,
    }


def test_get_incident_resolution_metrics_with_filters():
    db = MagicMock()
    db.execute.return_value.one.return_value = SimpleNamespace(
        total_resolved_incidents=0,
        average_resolution_time_seconds=None,
        median_resolution_time_seconds=None,
    )

    service_id = uuid4()
    operator_id = uuid4()
    start_date = datetime(2026, 1, 1, tzinfo=UTC)
    end_date = datetime(2026, 12, 31, tzinfo=UTC)

    result = get_incident_resolution_metrics(
        db=db,
        service_id=service_id,
        operator_id=operator_id,
        start_date=start_date,
        end_date=end_date,
        severity="HIGH",
    )

    assert result == {
        "total_resolved_incidents": 0,
        "average_resolution_time_seconds": None,
        "median_resolution_time_seconds": None,
    }

    sql = str(
        db.execute.call_args.args[0].compile(
            dialect=postgresql.dialect(),
        )
    )

    assert "percentile_cont" in sql
    assert "incidents.resolved_at IS NOT NULL" in sql
    assert "incidents.service_id" in sql
    assert "service_operator_assignments.operator_id" in sql
    assert "incidents.resolved_at >=" in sql
    assert "incidents.resolved_at <=" in sql
    assert "incidents.severity" in sql
