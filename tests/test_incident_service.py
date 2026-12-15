
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.services import incident as incident_module


@pytest.fixture
def incident_setup(monkeypatch: pytest.MonkeyPatch):
    incident = SimpleNamespace(
        id=uuid4(),
        service_id=uuid4(),
        assigned_to=None,
        status="OPEN",
        acknowledged_at=None,
        resolved_at=None,
        closed_at=None,
    )
    db = MagicMock()

    monkeypatch.setattr(
        incident_module,
        "_get_incident",
        lambda db, incident_id, for_update=False: incident,
    )
    monkeypatch.setattr(
        incident_module,
        "_get_user_roles",
        lambda db, user_id: {"ADMIN"},
    )

    return db, incident


def test_acknowledge_incident(incident_setup):
    db, incident = incident_setup
    actor_id = uuid4()

    result = incident_module.acknowledge_incident(
        db=db,
        incident_id=incident.id,
        actor_id=actor_id,
        description="Operator acknowledged the alert.",
    )

    assert result is incident
    assert incident.status == "ACKNOWLEDGED"
    assert isinstance(incident.acknowledged_at, datetime)
    assert db.add.call_count == 2
    db.flush.assert_called()


def test_investigate_incident(incident_setup):
    db, incident = incident_setup
    incident.status = "ACKNOWLEDGED"
    incident.acknowledged_at = datetime.now(UTC)

    result = incident_module.investigate_incident(
        db=db,
        incident_id=incident.id,
        actor_id=uuid4(),
    )

    assert result is incident
    assert incident.status == "INVESTIGATING"
    assert incident.acknowledged_at is not None


def test_resolve_open_incident(incident_setup):
    db, incident = incident_setup

    result = incident_module.resolve_incident(
        db=db,
        incident_id=incident.id,
        actor_id=uuid4(),
    )

    assert result is incident
    assert incident.status == "RESOLVED"
    assert isinstance(incident.resolved_at, datetime)


def test_close_resolved_incident(incident_setup):
    db, incident = incident_setup
    incident.status = "RESOLVED"
    incident.resolved_at = datetime.now(UTC)

    result = incident_module.close_incident(
        db=db,
        incident_id=incident.id,
        actor_id=uuid4(),
    )

    assert result is incident
    assert incident.status == "CLOSED"
    assert isinstance(incident.closed_at, datetime)


def test_acknowledge_rejects_invalid_transition(incident_setup):
    db, incident = incident_setup
    incident.status = "RESOLVED"

    with pytest.raises(
        incident_module.IncidentTransitionError,
        match="Cannot transition",
    ):
        incident_module.acknowledge_incident(
            db=db,
            incident_id=incident.id,
            actor_id=uuid4(),
        )


def test_investigate_requires_acknowledged_status(incident_setup):
    db, incident = incident_setup

    with pytest.raises(
        incident_module.IncidentTransitionError,
        match="Cannot transition",
    ):
        incident_module.investigate_incident(
            db=db,
            incident_id=incident.id,
            actor_id=uuid4(),
        )


def test_operator_without_service_assignment_is_rejected(
    incident_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    db, incident = incident_setup
    actor_id = uuid4()

    monkeypatch.setattr(
        incident_module,
        "_get_user_roles",
        lambda db, user_id: {"OPERATOR"},
    )
    monkeypatch.setattr(
        incident_module,
        "get_assignment",
        lambda **kwargs: None,
    )

    with pytest.raises(
        incident_module.IncidentPermissionError,
        match="not assigned",
    ):
        incident_module._ensure_incident_permission(
            db,
            incident,
            actor_id,
            modify=True,
        )


def test_viewer_can_read_incident(
    incident_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    db, incident = incident_setup

    monkeypatch.setattr(
        incident_module,
        "_get_user_roles",
        lambda db, user_id: {"VIEWER"},
    )

    incident_module._ensure_incident_permission(
        db,
        incident,
        uuid4(),
        modify=False,
    )


def test_viewer_cannot_modify_incident(
    incident_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    db, incident = incident_setup

    monkeypatch.setattr(
        incident_module,
        "_get_user_roles",
        lambda db, user_id: {"VIEWER"},
    )

    with pytest.raises(
        incident_module.IncidentPermissionError,
    ):
        incident_module._ensure_incident_permission(
            db,
            incident,
            uuid4(),
            modify=True,
        )


def test_assign_incident_to_valid_operator(
    incident_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    db, incident = incident_setup
    actor_id = uuid4()
    assignee_id = uuid4()

    monkeypatch.setattr(
        incident_module,
        "_get_user_roles",
        lambda db, user_id: (
            {"ADMIN"} if user_id == actor_id else {"OPERATOR"}
        ),
    )

    monkeypatch.setattr(
        incident_module,
        "get_assignment",
        lambda **kwargs: SimpleNamespace(),
    )

    db.get.return_value = SimpleNamespace(is_active=True)

    result = incident_module.assign_incident(
        db=db,
        incident_id=incident.id,
        assignee_id=assignee_id,
        actor_id=actor_id,
    )

    assert result is incident
    assert incident.assigned_to == assignee_id
    assert db.add.call_count == 2

def test_assign_incident_rejects_operator_not_assigned_to_service(
    incident_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    db, incident = incident_setup
    actor_id = uuid4()
    assignee_id = uuid4()

    monkeypatch.setattr(
        incident_module,
        "_get_user_roles",
        lambda db, user_id: (
            {"ADMIN"} if user_id == actor_id else {"OPERATOR"}
        ),
    )

    monkeypatch.setattr(
        incident_module,
        "get_assignment",
        lambda **kwargs: None,
    )

    db.get.return_value = SimpleNamespace(is_active=True)

    with pytest.raises(
        incident_module.IncidentAssigneeError,
        match="not assigned to this service",
    ):
        incident_module.assign_incident(
            db=db,
            incident_id=incident.id,
            assignee_id=assignee_id,
            actor_id=actor_id,
        )

def test_assign_incident_rejects_inactive_operator(
    incident_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    db, incident = incident_setup

    monkeypatch.setattr(
        incident_module,
        "_get_user_roles",
        lambda db, user_id: {"ADMIN"},
    )

    db.get.return_value = SimpleNamespace(is_active=False)

    with pytest.raises(
        incident_module.IncidentAssigneeError,
        match="not active",
    ):
        incident_module.assign_incident(
            db=db,
            incident_id=incident.id,
            assignee_id=uuid4(),
            actor_id=uuid4(),
        )


def test_assign_incident_rejects_user_without_operator_role(
    incident_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    db, incident = incident_setup

    monkeypatch.setattr(
        incident_module,
        "_get_user_roles",
        lambda db, user_id: {"ADMIN"},
    )

    db.get.return_value = SimpleNamespace(is_active=True)

    with pytest.raises(
        incident_module.IncidentAssigneeError,
        match="OPERATOR role",
    ):
        incident_module.assign_incident(
            db=db,
            incident_id=incident.id,
            assignee_id=uuid4(),
            actor_id=uuid4(),
        )


def test_admin_can_list_all_incidents(
    monkeypatch: pytest.MonkeyPatch,
):
    db = MagicMock()
    captured = {}

    monkeypatch.setattr(
        incident_module,
        "_get_user_roles",
        lambda db, user_id: {"ADMIN"},
    )

    def fake_get_incidents(**kwargs):
        captured.update(kwargs)
        return []

    monkeypatch.setattr(
        incident_module,
        "get_incidents",
        fake_get_incidents,
    )

    incident_module.list_incidents(
        db=db,
        actor_id=uuid4(),
    )

    assert captured["operator_id"] is None


def test_operator_listing_is_scoped_to_assigned_services(
    monkeypatch: pytest.MonkeyPatch,
):
    db = MagicMock()
    actor_id = uuid4()
    captured = {}

    monkeypatch.setattr(
        incident_module,
        "_get_user_roles",
        lambda db, user_id: {"OPERATOR"},
    )

    def fake_get_incidents(**kwargs):
        captured.update(kwargs)
        return []

    monkeypatch.setattr(
        incident_module,
        "get_incidents",
        fake_get_incidents,
    )

    incident_module.list_incidents(
        db=db,
        actor_id=actor_id,
    )

    assert captured["operator_id"] == actor_id


def test_viewer_can_list_incidents(
    monkeypatch: pytest.MonkeyPatch,
):
    db = MagicMock()
    captured = {}

    monkeypatch.setattr(
        incident_module,
        "_get_user_roles",
        lambda db, user_id: {"VIEWER"},
    )

    def fake_get_incidents(**kwargs):
        captured.update(kwargs)
        return []

    monkeypatch.setattr(
        incident_module,
        "get_incidents",
        fake_get_incidents,
    )

    incident_module.list_incidents(
        db=db,
        actor_id=uuid4(),
    )

    assert captured["operator_id"] is None

def test_list_incident_events_with_filters(
    incident_setup,
    monkeypatch: pytest.MonkeyPatch,
):
    db, incident = incident_setup
    actor_id = uuid4()
    start_date = datetime(2026, 12, 1, tzinfo=UTC)
    end_date = datetime(2026, 12, 10, tzinfo=UTC)
    captured = {}

    def fake_get_incident_events(**kwargs):
        captured.update(kwargs)
        return []

    monkeypatch.setattr(
        incident_module,
        "get_incident_events",
        fake_get_incident_events,
    )

    result = incident_module.list_incident_events(
        db=db,
        incident_id=incident.id,
        actor_id=actor_id,
        start_date=start_date,
        end_date=end_date,
        limit=25,
        offset=5,
    )

    assert result == []
    assert captured == {
        "db": db,
        "incident_id": incident.id,
        "start_date": start_date,
        "end_date": end_date,
        "limit": 25,
        "offset": 5,
    }


def test_list_incident_events_rejects_invalid_date_range(
    incident_setup,
):
    db, incident = incident_setup

    with pytest.raises(
        ValueError,
        match="start_date must not be later than end_date",
    ):
        incident_module.list_incident_events(
            db=db,
            incident_id=incident.id,
            actor_id=uuid4(),
            start_date=datetime(2026, 12, 10, tzinfo=UTC),
            end_date=datetime(2026, 12, 1, tzinfo=UTC),
        )