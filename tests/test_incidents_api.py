
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from cloudops.api.dependencies.auth import get_current_user
from cloudops.core.database import get_db
from cloudops.main import app
from cloudops.models.user import User


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.fixture
def admin_user():
    user = MagicMock(spec=User)
    user.id = uuid4()
    return user


@pytest.fixture
def client_factory(mock_db, admin_user):
    def create_client(roles):
        mock_db.scalars.return_value.all.return_value = roles

        app.dependency_overrides[get_current_user] = lambda: admin_user
        app.dependency_overrides[get_db] = lambda: mock_db

        return TestClient(app)

    yield create_client
    app.dependency_overrides.clear()


def make_incident(
    status="OPEN",
    severity="HIGH",
):
    now = datetime.now(UTC)

    return SimpleNamespace(
        id=uuid4(),
        service_id=uuid4(),
        assigned_to=None,
        correlation_key="payment-api",
        title="Payment API unavailable",
        description="Health check failed.",
        severity=severity,
        status=status,
        opened_at=now,
        acknowledged_at=None,
        resolved_at=None,
        closed_at=None,
        created_at=now,
        updated_at=now,
    )


def test_list_incidents_success(
    client_factory,
    monkeypatch,
):
    incident = make_incident()

    monkeypatch.setattr(
        "cloudops.api.routes.incidents.list_incidents",
        lambda **kwargs: [incident],
    )

    client = client_factory(["ADMIN"])

    response = client.get("/api/v1/incidents")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == str(incident.id)
    assert response.json()[0]["status"] == "OPEN"


def test_list_incidents_with_filters(
    client_factory,
    monkeypatch,
    admin_user,
):
    incident = make_incident(
        status="ACKNOWLEDGED",
        severity="CRITICAL",
    )
    captured = {}

    def mock_list_incidents(**kwargs):
        captured.update(kwargs)
        return [incident]

    monkeypatch.setattr(
        "cloudops.api.routes.incidents.list_incidents",
        mock_list_incidents,
    )

    client = client_factory(["ADMIN"])

    start_date = datetime(2026, 1, 1, tzinfo=UTC)
    end_date = datetime(2026, 1, 31, tzinfo=UTC)

    response = client.get(
        "/api/v1/incidents",
        params={
            "service_id": str(incident.service_id),
            "status": "ACKNOWLEDGED",
            "severity": "CRITICAL",
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "limit": 25,
            "offset": 5,
        },
    )

    assert response.status_code == 200
    assert captured["actor_id"] == admin_user.id
    assert captured["service_id"] == incident.service_id
    assert captured["incident_status"] == "ACKNOWLEDGED"
    assert captured["severity"] == "CRITICAL"
    assert captured["limit"] == 25
    assert captured["offset"] == 5
    assert captured["start_date"] == start_date
    assert captured["end_date"] == end_date


def test_get_incident_success(
    client_factory,
    monkeypatch,
):
    incident = make_incident()

    monkeypatch.setattr(
        "cloudops.api.routes.incidents.retrieve_incident",
        lambda db, incident_id, actor_id: incident,
    )

    client = client_factory(["VIEWER"])

    response = client.get(
        f"/api/v1/incidents/{incident.id}",
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(incident.id)


def test_get_incident_not_found(
    client_factory,
    monkeypatch,
):
    from cloudops.services.incident import IncidentNotFoundError

    def mock_retrieve_incident(db, incident_id, actor_id):
        raise IncidentNotFoundError

    monkeypatch.setattr(
        "cloudops.api.routes.incidents.retrieve_incident",
        mock_retrieve_incident,
    )

    client = client_factory(["ADMIN"])

    response = client.get(
        f"/api/v1/incidents/{uuid4()}",
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Incident not found."


def test_get_incident_events_success(
    client_factory,
    monkeypatch,
    admin_user,
):
    incident_id = uuid4()
    event = SimpleNamespace(
        id=uuid4(),
        incident_id=incident_id,
        actor_id=uuid4(),
        event_type="INCIDENT_ACKNOWLEDGED",
        previous_status="OPEN",
        new_status="ACKNOWLEDGED",
        description="Acknowledged by operator.",
        metadata_={},
        created_at=datetime.now(UTC),
    )

    captured = {}

    def mock_list_incident_events(**kwargs):
        captured.update(kwargs)
        return [event]

    monkeypatch.setattr(
        "cloudops.api.routes.incidents.list_incident_events",
        mock_list_incident_events,
    )

    client = client_factory(["VIEWER"])

    start_date = datetime(2026, 1, 1, tzinfo=UTC)
    end_date = datetime(2026, 1, 31, tzinfo=UTC)

    response = client.get(
        f"/api/v1/incidents/{incident_id}/events",
        params={
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "limit": 25,
            "offset": 5,
        },
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["event_type"] == "INCIDENT_ACKNOWLEDGED"
    assert response.json()[0]["metadata"] == {}

    assert captured["db"] is not None
    assert captured["incident_id"] == incident_id
    assert captured["actor_id"] == admin_user.id
    assert captured["start_date"] == start_date
    assert captured["end_date"] == end_date
    assert captured["limit"] == 25
    assert captured["offset"] == 5


def test_viewer_cannot_acknowledge_incident(
    client_factory,
    mock_db,
):
    client = client_factory(["VIEWER"])

    response = client.post(
        f"/api/v1/incidents/{uuid4()}/acknowledge",
        json={"description": "Acknowledged"},
    )

    assert response.status_code == 403
    mock_db.commit.assert_called_once()


@pytest.mark.parametrize(
    ("action", "service_function"),
    [
        ("acknowledge", "acknowledge_incident"),
        ("investigate", "investigate_incident"),
        ("resolve", "resolve_incident"),
        ("close", "close_incident"),
    ],
)
def test_incident_lifecycle_action_success(
    action,
    service_function,
    client_factory,
    mock_db,
    monkeypatch,
):
    incident = make_incident(status="ACKNOWLEDGED")
    captured = {}

    def mock_action(**kwargs):
        captured.update(kwargs)
        return incident

    monkeypatch.setattr(
        f"cloudops.api.routes.incidents.{service_function}",
        mock_action,
    )

    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/incidents/{incident.id}/{action}",
        json={"description": "Lifecycle action test."},
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(incident.id)
    assert captured["incident_id"] == incident.id
    assert captured["description"] == "Lifecycle action test."
    assert captured["actor_id"] is not None

    mock_db.commit.assert_called_once()
    mock_db.refresh.assert_called_once_with(incident)

@pytest.mark.parametrize(
    ("action", "service_function"),
    [
        ("acknowledge", "acknowledge_incident"),
        ("investigate", "investigate_incident"),
        ("resolve", "resolve_incident"),
        ("close", "close_incident"),
    ],
)
def test_incident_lifecycle_action_maps_transition_error(
    action,
    service_function,
    client_factory,
    monkeypatch,
):
    from cloudops.services.incident import IncidentTransitionError

    def mock_action(**kwargs):
        raise IncidentTransitionError("Invalid incident transition.")

    monkeypatch.setattr(
        f"cloudops.api.routes.incidents.{service_function}",
        mock_action,
    )

    incident = make_incident()
    client = client_factory(["ADMIN"])

    response = client.post(
        f"/api/v1/incidents/{incident.id}/{action}",
        json={"description": "Invalid transition test."},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Invalid incident transition."

def test_assign_incident_success(
    client_factory,
    mock_db,
    monkeypatch,
):
    incident = make_incident()
    assignee_id = uuid4()
    captured = {}

    def mock_assign(**kwargs):
        captured.update(kwargs)
        return incident

    monkeypatch.setattr(
        "cloudops.api.routes.incidents.assign_incident",
        mock_assign,
    )

    client = client_factory(["ADMIN"])

    response = client.patch(
        f"/api/v1/incidents/{incident.id}/assignment",
        json={"assignee_id": str(assignee_id)},
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(incident.id)
    assert captured["incident_id"] == incident.id
    assert captured["assignee_id"] == assignee_id
    assert captured["actor_id"] is not None

    mock_db.commit.assert_called_once()
    mock_db.refresh.assert_called_once_with(incident)

def test_assign_incident_rejects_invalid_assignee(
    client_factory,
    monkeypatch,
):
    from cloudops.services.incident import IncidentAssigneeError

    incident = make_incident()

    def mock_assign(**kwargs):
        raise IncidentAssigneeError("Assignee is not an active operator.")

    monkeypatch.setattr(
        "cloudops.api.routes.incidents.assign_incident",
        mock_assign,
    )

    client = client_factory(["ADMIN"])

    response = client.patch(
        f"/api/v1/incidents/{incident.id}/assignment",
        json={"assignee_id": str(uuid4())},
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Assignee is not an active operator."
    )

def test_assign_incident_not_found(
    client_factory,
    monkeypatch,
):
    from cloudops.services.incident import IncidentNotFoundError

    def mock_assign(**kwargs):
        raise IncidentNotFoundError("Incident not found.")

    monkeypatch.setattr(
        "cloudops.api.routes.incidents.assign_incident",
        mock_assign,
    )

    client = client_factory(["ADMIN"])

    response = client.patch(
        f"/api/v1/incidents/{uuid4()}/assignment",
        json={"assignee_id": str(uuid4())},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Incident not found."

def test_list_incidents_rejects_invalid_date_range(client_factory):
    client = client_factory(["ADMIN"])

    response = client.get(
        "/api/v1/incidents",
        params={
            "start_date": "2026-12-10T00:00:00Z",
            "end_date": "2026-12-01T00:00:00Z",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "start_date must not be later than end_date."
    )


def test_incident_events_rejects_invalid_date_range(client_factory):
    client = client_factory(["ADMIN"])
    incident_id = uuid4()

    response = client.get(
        f"/api/v1/incidents/{incident_id}/events",
        params={
            "start_date": "2026-12-10T00:00:00Z",
            "end_date": "2026-12-01T00:00:00Z",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "start_date must not be later than end_date."
    )