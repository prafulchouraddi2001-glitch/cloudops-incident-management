
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.schemas.service import ServiceUpdate
from cloudops.services.service import (
    ServiceNotFoundError,
    ServiceSlugAlreadyExistsError,
    ServiceUpdateForbiddenError,
    deactivate_service,
    reactivate_service,
    update_service_configuration,
)


@pytest.fixture
def mock_db() -> MagicMock:
    db = MagicMock()
    db.scalars.return_value.all.return_value = ["ADMIN"]
    return db


@pytest.fixture
def service() -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        name="Payment API",
        slug="payment-api",
        description="Payment processing service",
        base_url="https://payments.example.com",
        is_active=True,
    )


def test_admin_can_update_any_service(
    mock_db: MagicMock,
    service: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cloudops.services import service as service_module

    actor_id = uuid4()
    service_id = service.id
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        service_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )

    def fake_update(**kwargs: object) -> SimpleNamespace:
        update_data = kwargs["service_data"]
        assert isinstance(update_data, ServiceUpdate)

        service.name = update_data.name or service.name
        return service

    monkeypatch.setattr(
        service_module,
        "update_service_record",
        fake_update,
    )

    def fake_audit(**kwargs: object) -> None:
        captured.update(kwargs)

    monkeypatch.setattr(
        service_module,
        "create_audit_log",
        fake_audit,
    )

    result = update_service_configuration(
        db=mock_db,
        service_id=service_id,
        service_data=ServiceUpdate(name="Updated Payment API"),
        actor_id=actor_id,
    )

    assert result is service
    assert service.name == "Updated Payment API"
    assert captured["actor_id"] == actor_id
    assert captured["action"] == "SERVICE_UPDATED"
    assert captured["resource_type"] == "SERVICE"
    assert captured["resource_id"] == service_id
    assert captured["metadata"] == {
        "before": {"name": "Payment API"},
        "after": {"name": "Updated Payment API"},
    }


def test_service_update_rejects_missing_service(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cloudops.services import service as service_module

    monkeypatch.setattr(
        service_module,
        "get_service_by_id",
        lambda db, service_id: None,
    )

    with pytest.raises(ServiceNotFoundError):
        update_service_configuration(
            db=mock_db,
            service_id=uuid4(),
            service_data=ServiceUpdate(name="Updated API"),
            actor_id=uuid4(),
        )


def test_viewer_cannot_update_service(
    mock_db: MagicMock,
    service: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cloudops.services import service as service_module

    mock_db.scalars.return_value.all.return_value = ["VIEWER"]

    monkeypatch.setattr(
        service_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )

    with pytest.raises(ServiceUpdateForbiddenError):
        update_service_configuration(
            db=mock_db,
            service_id=service.id,
            service_data=ServiceUpdate(name="Updated API"),
            actor_id=uuid4(),
        )


def test_duplicate_slug_is_rejected(
    mock_db: MagicMock,
    service: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cloudops.services import service as service_module

    existing_service = SimpleNamespace(id=uuid4())

    monkeypatch.setattr(
        service_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )
    monkeypatch.setattr(
        service_module,
        "get_service_by_slug",
        lambda db, slug: existing_service,
    )

    with pytest.raises(ServiceSlugAlreadyExistsError):
        update_service_configuration(
            db=mock_db,
            service_id=service.id,
            service_data=ServiceUpdate(slug="another-service"),
            actor_id=uuid4(),
        )


def test_unassigned_operator_cannot_update_service(
    mock_db: MagicMock,
    service: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cloudops.services import service as service_module

    mock_db.scalars.return_value.all.return_value = ["OPERATOR"]

    monkeypatch.setattr(
        service_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )
    monkeypatch.setattr(
        service_module,
        "get_assignment",
        lambda db, service_id, operator_id: None,
    )

    with pytest.raises(ServiceUpdateForbiddenError):
        update_service_configuration(
            db=mock_db,
            service_id=service.id,
            service_data=ServiceUpdate(name="Updated API"),
            actor_id=uuid4(),
        )


def test_assigned_operator_can_update_service(
    mock_db: MagicMock,
    service: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cloudops.services import service as service_module

    mock_db.scalars.return_value.all.return_value = ["OPERATOR"]

    operator_id = uuid4()
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        service_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )
    monkeypatch.setattr(
        service_module,
        "get_assignment",
        lambda db, service_id, operator_id: SimpleNamespace(
            service_id=service_id,
            operator_id=operator_id,
        ),
    )

    def fake_update(**kwargs: object) -> SimpleNamespace:
        update_data = kwargs["service_data"]
        service.name = update_data.name
        return service

    monkeypatch.setattr(
        service_module,
        "update_service_record",
        fake_update,
    )

    monkeypatch.setattr(
        service_module,
        "create_audit_log",
        lambda **kwargs: captured.update(kwargs),
    )

    result = update_service_configuration(
        db=mock_db,
        service_id=service.id,
        service_data=ServiceUpdate(name="Updated by Operator"),
        actor_id=operator_id,
    )

    assert result is service
    assert service.name == "Updated by Operator"
    assert captured["actor_id"] == operator_id
    assert captured["action"] == "SERVICE_UPDATED"


def test_assignment_does_not_grant_access_without_operator_role(
    mock_db: MagicMock,
    service: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cloudops.services import service as service_module

    # The user has VIEWER role, despite having an assignment.
    mock_db.scalars.return_value.all.return_value = ["VIEWER"]

    monkeypatch.setattr(
        service_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )
    monkeypatch.setattr(
        service_module,
        "get_assignment",
        lambda db, service_id, operator_id: SimpleNamespace(
            service_id=service_id,
            operator_id=operator_id,
        ),
    )

    with pytest.raises(ServiceUpdateForbiddenError):
        update_service_configuration(
            db=mock_db,
            service_id=service.id,
            service_data=ServiceUpdate(name="Unauthorized Update"),
            actor_id=uuid4(),
        )

def test_admin_can_deactivate_service(
    mock_db: MagicMock,
    service: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cloudops.services import service as service_module

    actor_id = uuid4()
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        service_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )

    def fake_deactivate(**kwargs: object) -> SimpleNamespace:
        service.is_active = False
        return service

    monkeypatch.setattr(
        service_module,
        "deactivate_service_record",
        fake_deactivate,
    )

    monkeypatch.setattr(
        service_module,
        "create_audit_log",
        lambda **kwargs: captured.update(kwargs),
    )

    result = deactivate_service(
        db=mock_db,
        service_id=service.id,
        actor_id=actor_id,
    )

    assert result is service
    assert service.is_active is False
    assert captured["actor_id"] == actor_id
    assert captured["action"] == "SERVICE_DEACTIVATED"
    assert captured["resource_type"] == "SERVICE"
    assert captured["resource_id"] == service.id
    assert captured["metadata"] == {
        "before": {"is_active": True},
        "after": {"is_active": False},
    }


def test_deactivating_already_inactive_service_does_not_create_audit(
    mock_db: MagicMock,
    service: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cloudops.services import service as service_module

    service.is_active = False

    monkeypatch.setattr(
        service_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )

    deactivate_record = MagicMock()

    monkeypatch.setattr(
        service_module,
        "deactivate_service_record",
        deactivate_record,
    )

    create_audit = MagicMock()

    monkeypatch.setattr(
        service_module,
        "create_audit_log",
        create_audit,
    )

    result = deactivate_service(
        db=mock_db,
        service_id=service.id,
        actor_id=uuid4(),
    )

    assert result is service
    assert service.is_active is False
    deactivate_record.assert_not_called()
    create_audit.assert_not_called()


def test_deactivate_service_rejects_missing_service(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cloudops.services import service as service_module

    monkeypatch.setattr(
        service_module,
        "get_service_by_id",
        lambda db, service_id: None,
    )

    with pytest.raises(ServiceNotFoundError):
        deactivate_service(
            db=mock_db,
            service_id=uuid4(),
            actor_id=uuid4(),
        )


def test_deactivation_does_not_physically_delete_service(
    mock_db: MagicMock,
    service: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cloudops.services import service as service_module

    monkeypatch.setattr(
        service_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )

    def fake_deactivate(**kwargs: object) -> SimpleNamespace:
        service.is_active = False
        return service

    monkeypatch.setattr(
        service_module,
        "deactivate_service_record",
        fake_deactivate,
    )
    monkeypatch.setattr(
        service_module,
        "create_audit_log",
        lambda **kwargs: None,
    )

    result = deactivate_service(
        db=mock_db,
        service_id=service.id,
        actor_id=uuid4(),
    )

    assert result is service
    assert result.id == service.id
    assert result.is_active is False


def test_admin_can_reactivate_service(
    mock_db: MagicMock,
    service: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cloudops.services import service as service_module

    service.is_active = False
    actor_id = uuid4()
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        service_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )

    def fake_reactivate(**kwargs: object) -> SimpleNamespace:
        service.is_active = True
        return service

    monkeypatch.setattr(
        service_module,
        "reactivate_service_record",
        fake_reactivate,
    )

    monkeypatch.setattr(
        service_module,
        "create_audit_log",
        lambda **kwargs: captured.update(kwargs),
    )

    result = reactivate_service(
        db=mock_db,
        service_id=service.id,
        actor_id=actor_id,
    )

    assert result is service
    assert service.is_active is True
    assert captured["actor_id"] == actor_id
    assert captured["action"] == "SERVICE_REACTIVATED"
    assert captured["resource_type"] == "SERVICE"
    assert captured["resource_id"] == service.id
    assert captured["metadata"] == {
        "before": {"is_active": False},
        "after": {"is_active": True},
    }


def test_reactivating_already_active_service_does_not_create_audit(
    mock_db: MagicMock,
    service: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cloudops.services import service as service_module

    monkeypatch.setattr(
        service_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )

    reactivate_record = MagicMock()
    create_audit = MagicMock()

    monkeypatch.setattr(
        service_module,
        "reactivate_service_record",
        reactivate_record,
    )
    monkeypatch.setattr(
        service_module,
        "create_audit_log",
        create_audit,
    )

    result = reactivate_service(
        db=mock_db,
        service_id=service.id,
        actor_id=uuid4(),
    )

    assert result is service
    assert service.is_active is True
    reactivate_record.assert_not_called()
    create_audit.assert_not_called()


def test_reactivate_service_rejects_missing_service(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from cloudops.services import service as service_module

    monkeypatch.setattr(
        service_module,
        "get_service_by_id",
        lambda db, service_id: None,
    )

    with pytest.raises(ServiceNotFoundError):
        reactivate_service(
            db=mock_db,
            service_id=uuid4(),
            actor_id=uuid4(),
        )
