
from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.services import analytics
from cloudops.services.incident import IncidentPermissionError


@pytest.fixture
def mock_db():
    return MagicMock()


def test_admin_can_view_incident_summary(mock_db, monkeypatch):
    actor_id = uuid4()
    expected = {"total_incidents": 5}

    monkeypatch.setattr(
        analytics,
        "_get_user_roles",
        lambda db, user_id: {"ADMIN"},
    )
    monkeypatch.setattr(
         analytics,
        "get_incident_summary",
        lambda **kwargs: expected,
    )

    result = analytics.get_incident_summary_report(
        db=mock_db,
        actor_id=actor_id,
    )

    assert result == expected


def test_viewer_can_view_incident_summary(mock_db, monkeypatch):
    actor_id = uuid4()
    captured = {}

    def mock_summary(**kwargs):
        captured.update(kwargs)
        return {"total_incidents": 3}

    monkeypatch.setattr(
        analytics,
        "_get_user_roles",
        lambda db, user_id: {"VIEWER"},
    )
    monkeypatch.setattr(
        analytics,
        "get_incident_summary",
        mock_summary,
    )

    result = analytics.get_incident_summary_report(
        db=mock_db,
        actor_id=actor_id,
    )

    assert result["total_incidents"] == 3
    assert captured["operator_id"] is None


def test_operator_is_scoped_to_assigned_services(
    mock_db,
    monkeypatch,
):
    actor_id = uuid4()
    captured = {}

    def mock_summary(**kwargs):
        captured.update(kwargs)
        return {"total_incidents": 2}

    monkeypatch.setattr(
        analytics,
        "_get_user_roles",
        lambda db, user_id: {"OPERATOR"},
    )
    monkeypatch.setattr(
        analytics,
        "get_incident_summary",
        mock_summary,
    )

    analytics.get_incident_summary_report(
        db=mock_db,
        actor_id=actor_id,
    )

    assert captured["operator_id"] == actor_id


def test_user_without_allowed_role_is_rejected(
    mock_db,
    monkeypatch,
):
    monkeypatch.setattr(
        analytics,
        "_get_user_roles",
        lambda db, user_id: {"UNKNOWN"},
    )

    with pytest.raises(IncidentPermissionError):
        analytics.get_incident_summary_report(
            db=mock_db,
            actor_id=uuid4(),
        )


def test_incident_summary_passes_all_filters(
    mock_db,
    monkeypatch,
):
    actor_id = uuid4()
    service_id = uuid4()
    captured = {}

    start_date = datetime(2026, 1, 1, tzinfo=UTC)
    end_date = datetime(2026, 12, 31, tzinfo=UTC)

    def mock_summary(**kwargs):
        captured.update(kwargs)
        return {"total_incidents": 2}

    monkeypatch.setattr(
        analytics,
        "_get_user_roles",
        lambda db, user_id: {"ADMIN"},
    )
    monkeypatch.setattr(
         analytics,
        "get_incident_summary",
        mock_summary,
    )

    analytics.get_incident_summary_report(
        db=mock_db,
        actor_id=actor_id,
        service_id=service_id,
        severity="HIGH",
        incident_status="OPEN",
        start_date=start_date,
        end_date=end_date,
    )

    assert captured["service_id"] == service_id
    assert captured["severity"] == "HIGH"
    assert captured["incident_status"] == "OPEN"
    assert captured["start_date"] == start_date
    assert captured["end_date"] == end_date


def test_invalid_date_range_is_rejected(mock_db, monkeypatch):
    monkeypatch.setattr(
        analytics,
        "_get_user_roles",
        lambda db, user_id: {"ADMIN"},
    )

    with pytest.raises(
        ValueError,
        match="start_date cannot be later than end_date",
    ):
        analytics.get_incident_summary_report(
            db=mock_db,
            actor_id=uuid4(),
            start_date=datetime(2026, 12, 31, tzinfo=UTC),
            end_date=datetime(2026, 1, 1, tzinfo=UTC),
        )

def test_admin_can_view_incident_resolution_metrics(
    mock_db,
    monkeypatch,
):
    actor_id = uuid4()
    expected = {
        "total_resolved_incidents": 4,
        "average_resolution_time_seconds": 3600.0,
        "median_resolution_time_seconds": 2700.0,
    }
    captured = {}

    def mock_metrics(**kwargs):
        captured.update(kwargs)
        return expected

    monkeypatch.setattr(
        analytics,
        "_get_user_roles",
        lambda db, user_id: {"ADMIN"},
    )
    monkeypatch.setattr(
        analytics,
        "get_incident_resolution_metrics",
        mock_metrics,
    )

    result = analytics.get_incident_resolution_metrics_report(
        db=mock_db,
        actor_id=actor_id,
    )

    assert result == expected
    assert captured["operator_id"] is None


def test_operator_resolution_metrics_are_scoped(
    mock_db,
    monkeypatch,
):
    actor_id = uuid4()
    captured = {}

    def mock_metrics(**kwargs):
        captured.update(kwargs)
        return {"total_resolved_incidents": 2}

    monkeypatch.setattr(
        analytics,
        "_get_user_roles",
        lambda db, user_id: {"OPERATOR"},
    )
    monkeypatch.setattr(
        analytics,
        "get_incident_resolution_metrics",
        mock_metrics,
    )

    analytics.get_incident_resolution_metrics_report(
        db=mock_db,
        actor_id=actor_id,
    )

    assert captured["operator_id"] == actor_id


def test_resolution_metrics_reject_invalid_date_range(
    mock_db,
    monkeypatch,
):
    monkeypatch.setattr(
        analytics,
        "_get_user_roles",
        lambda db, user_id: {"ADMIN"},
    )

    with pytest.raises(
        ValueError,
        match="start_date cannot be later than end_date",
    ):
        analytics.get_incident_resolution_metrics_report(
            db=mock_db,
            actor_id=uuid4(),
            start_date=datetime(2026, 12, 31, tzinfo=UTC),
            end_date=datetime(2026, 1, 1, tzinfo=UTC),
        )