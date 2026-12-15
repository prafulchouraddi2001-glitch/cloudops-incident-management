
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.services import service_operator_assignment as assignment_module


@pytest.fixture
def mock_db() -> MagicMock:
    return MagicMock()


def test_assign_operator_success(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    operator_id = uuid4()
    admin_id = uuid4()
    role_id = uuid4()

    service = SimpleNamespace(id=service_id)
    operator = SimpleNamespace(is_active=True)
    assignment = SimpleNamespace(
        service_id=service_id,
        operator_id=operator_id,
        assigned_by=admin_id,
    )

    captured: dict[str, object] = {}

    monkeypatch.setattr(
        assignment_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )
    monkeypatch.setattr(
        mock_db,
        "get",
        MagicMock(side_effect=[operator, object()]),
    )
    mock_db.scalar.return_value = role_id

    monkeypatch.setattr(
        assignment_module,
        "get_assignment",
        lambda db, service_id, operator_id: None,
    )
    monkeypatch.setattr(
        assignment_module,
        "create_assignment",
        lambda **kwargs: assignment,
    )

    def fake_create_audit_log(**kwargs: object) -> None:
        captured.update(kwargs)

    monkeypatch.setattr(
        assignment_module,
        "create_audit_log",
        fake_create_audit_log,
    )

    result = assignment_module.assign_operator(
        db=mock_db,
        service_id=service_id,
        operator_id=operator_id,
        assigned_by=admin_id,
    )

    assert result is assignment
    assert captured["actor_id"] == admin_id
    assert captured["action"] == "SERVICE_OPERATOR_ASSIGNED"
    assert captured["resource_type"] == "SERVICE"
    assert captured["resource_id"] == service_id
    assert captured["metadata"] == {
        "operator_id": str(operator_id),
    }


def test_assign_operator_rejects_missing_service(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        assignment_module,
        "get_service_by_id",
        lambda db, service_id: None,
    )

    with pytest.raises(assignment_module.ServiceNotFoundError):
        assignment_module.assign_operator(
            mock_db,
            uuid4(),
            uuid4(),
            uuid4(),
        )

    mock_db.get.assert_not_called()


def test_assign_operator_rejects_inactive_user(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = SimpleNamespace(id=uuid4())
    inactive_operator = SimpleNamespace(is_active=False)

    monkeypatch.setattr(
        assignment_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )
    mock_db.get.return_value = inactive_operator

    with pytest.raises(assignment_module.OperatorNotFoundError):
        assignment_module.assign_operator(
            mock_db,
            service.id,
            uuid4(),
            uuid4(),
        )

    mock_db.scalar.assert_not_called()


def test_assign_operator_rejects_user_without_operator_role(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = SimpleNamespace(id=uuid4())
    operator = SimpleNamespace(is_active=True)

    monkeypatch.setattr(
        assignment_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )
    mock_db.get.side_effect = [operator, None]
    mock_db.scalar.return_value = uuid4()

    with pytest.raises(assignment_module.UserIsNotOperatorError):
        assignment_module.assign_operator(
            mock_db,
            service.id,
            uuid4(),
            uuid4(),
        )

    assert mock_db.get.call_count == 2


def test_assign_operator_rejects_missing_operator_role_configuration(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = SimpleNamespace(id=uuid4())
    operator = SimpleNamespace(is_active=True)

    monkeypatch.setattr(
        assignment_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )
    mock_db.get.return_value = operator
    mock_db.scalar.return_value = None

    with pytest.raises(assignment_module.UserIsNotOperatorError):
        assignment_module.assign_operator(
            mock_db,
            service.id,
            uuid4(),
            uuid4(),
        )


def test_assign_operator_rejects_duplicate_assignment(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    operator_id = uuid4()
    service = SimpleNamespace(id=service_id)
    operator = SimpleNamespace(is_active=True)
    existing_assignment = object()

    monkeypatch.setattr(
        assignment_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )
    mock_db.get.side_effect = [operator, object()]
    mock_db.scalar.return_value = uuid4()

    monkeypatch.setattr(
        assignment_module,
        "get_assignment",
        lambda db, service_id, operator_id: existing_assignment,
    )

    with pytest.raises(assignment_module.AssignmentAlreadyExistsError):
        assignment_module.assign_operator(
            mock_db,
            service_id,
            operator_id,
            uuid4(),
        )

    mock_db.add.assert_not_called()


def test_remove_operator_assignment_success(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    operator_id = uuid4()
    admin_id = uuid4()
    assignment = object()
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        assignment_module,
        "get_assignment",
        lambda db, service_id, operator_id: assignment,
    )

    def fake_delete_assignment(db: object, assignment: object) -> None:
        captured["deleted_assignment"] = assignment

    def fake_create_audit_log(**kwargs: object) -> None:
        captured.update(kwargs)

    monkeypatch.setattr(
        assignment_module,
        "delete_assignment",
        fake_delete_assignment,
    )
    monkeypatch.setattr(
        assignment_module,
        "create_audit_log",
        fake_create_audit_log,
    )

    assignment_module.remove_operator_assignment(
        mock_db,
        service_id,
        operator_id,
        admin_id,
    )

    assert captured["deleted_assignment"] is assignment
    assert captured["actor_id"] == admin_id
    assert captured["action"] == "SERVICE_OPERATOR_UNASSIGNED"
    assert captured["resource_id"] == service_id
    assert captured["metadata"] == {
        "operator_id": str(operator_id),
    }


def test_remove_operator_assignment_rejects_missing_assignment(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        assignment_module,
        "get_assignment",
        lambda db, service_id, operator_id: None,
    )

    with pytest.raises(assignment_module.AssignmentNotFoundError):
        assignment_module.remove_operator_assignment(
            mock_db,
            uuid4(),
            uuid4(),
            uuid4(),
        )


def test_list_service_operators(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    service = SimpleNamespace(id=service_id)
    assignments = [object(), object()]

    monkeypatch.setattr(
        assignment_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )
    monkeypatch.setattr(
        assignment_module,
        "get_service_assignments",
        lambda db, service_id: assignments,
    )

    result = assignment_module.list_service_operators(
        mock_db,
        service_id,
    )

    assert result == assignments
