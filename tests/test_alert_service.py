from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.services import alert as alert_service


@pytest.fixture
def mock_db():
    return MagicMock()


def test_admin_can_list_all_alerts(mock_db, monkeypatch):
    alerts = [object(), object()]

    monkeypatch.setattr(
        alert_service,
        "_get_user_roles",
        lambda db, user_id: {"ADMIN"},
    )
    monkeypatch.setattr(
        alert_service,
        "get_alerts",
        lambda **kwargs: alerts,
    )

    result = alert_service.list_alerts(
        db=mock_db,
        actor_id=uuid4(),
    )

    assert result == alerts


def test_operator_listing_is_scoped_to_assigned_services(
    mock_db,
    monkeypatch,
):
    operator_id = uuid4()
    captured = {}

    monkeypatch.setattr(
        alert_service,
        "_get_user_roles",
        lambda db, user_id: {"OPERATOR"},
    )

    def mock_get_alerts(**kwargs):
        captured.update(kwargs)
        return []

    monkeypatch.setattr(
        alert_service,
        "get_alerts",
        mock_get_alerts,
    )

    alert_service.list_alerts(
        db=mock_db,
        actor_id=operator_id,
    )

    assert captured["operator_id"] == operator_id


def test_viewer_can_list_alerts(mock_db, monkeypatch):
    captured = {}

    monkeypatch.setattr(
        alert_service,
        "_get_user_roles",
        lambda db, user_id: {"VIEWER"},
    )

    def mock_get_alerts(**kwargs):
        captured.update(kwargs)
        return []

    monkeypatch.setattr(
        alert_service,
        "get_alerts",
        mock_get_alerts,
    )

    alert_service.list_alerts(
        db=mock_db,
        actor_id=uuid4(),
    )

    assert captured["operator_id"] is None


def test_user_without_role_cannot_list_alerts(mock_db, monkeypatch):
    monkeypatch.setattr(
        alert_service,
        "_get_user_roles",
        lambda db, user_id: set(),
    )

    with pytest.raises(alert_service.AlertPermissionError):
        alert_service.list_alerts(
            db=mock_db,
            actor_id=uuid4(),
        )


def test_admin_can_retrieve_alert(mock_db, monkeypatch):
    alert = SimpleNamespace(
        id=uuid4(),
        service_id=uuid4(),
    )

    monkeypatch.setattr(
        alert_service,
        "get_alert_by_id",
        lambda db, alert_id: alert,
    )
    monkeypatch.setattr(
        alert_service,
        "_get_user_roles",
        lambda db, user_id: {"ADMIN"},
    )

    result = alert_service.retrieve_alert(
        db=mock_db,
        alert_id=alert.id,
        actor_id=uuid4(),
    )

    assert result is alert


def test_operator_can_retrieve_alert_from_assigned_service(
    mock_db,
    monkeypatch,
):
    alert = SimpleNamespace(
        id=uuid4(),
        service_id=uuid4(),
    )

    monkeypatch.setattr(
        alert_service,
        "get_alert_by_id",
        lambda db, alert_id: alert,
    )
    monkeypatch.setattr(
        alert_service,
        "_get_user_roles",
        lambda db, user_id: {"OPERATOR"},
    )
    monkeypatch.setattr(
        alert_service,
        "get_assignment",
        lambda **kwargs: object(),
    )

    result = alert_service.retrieve_alert(
        db=mock_db,
        alert_id=alert.id,
        actor_id=uuid4(),
    )

    assert result is alert


def test_operator_cannot_retrieve_unassigned_alert(
    mock_db,
    monkeypatch,
):
    alert = SimpleNamespace(
        id=uuid4(),
        service_id=uuid4(),
    )

    monkeypatch.setattr(
        alert_service,
        "get_alert_by_id",
        lambda db, alert_id: alert,
    )
    monkeypatch.setattr(
        alert_service,
        "_get_user_roles",
        lambda db, user_id: {"OPERATOR"},
    )
    monkeypatch.setattr(
        alert_service,
        "get_assignment",
        lambda **kwargs: None,
    )

    with pytest.raises(alert_service.AlertPermissionError):
        alert_service.retrieve_alert(
            db=mock_db,
            alert_id=alert.id,
            actor_id=uuid4(),
        )


def test_viewer_can_retrieve_alert(mock_db, monkeypatch):
    alert = SimpleNamespace(
        id=uuid4(),
        service_id=uuid4(),
    )

    monkeypatch.setattr(
        alert_service,
        "get_alert_by_id",
        lambda db, alert_id: alert,
    )
    monkeypatch.setattr(
        alert_service,
        "_get_user_roles",
        lambda db, user_id: {"VIEWER"},
    )

    result = alert_service.retrieve_alert(
        db=mock_db,
        alert_id=alert.id,
        actor_id=uuid4(),
    )

    assert result is alert


def test_retrieve_missing_alert_raises_not_found(
    mock_db,
    monkeypatch,
):
    monkeypatch.setattr(
        alert_service,
        "get_alert_by_id",
        lambda db, alert_id: None,
    )

    with pytest.raises(alert_service.AlertNotFoundError):
        alert_service.retrieve_alert(
            db=mock_db,
            alert_id=uuid4(),
            actor_id=uuid4(),
        )
