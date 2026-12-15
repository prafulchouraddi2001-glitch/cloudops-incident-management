from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.schemas.health_check import (
    HealthCheckConfigCreate,
    HealthCheckConfigUpdate,
)
from cloudops.services import health_check as health_module


@pytest.fixture
def mock_db() -> MagicMock:
    return MagicMock()


def test_create_health_check_success_for_admin(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    actor_id = uuid4()
    config = SimpleNamespace(
        id=uuid4(),
        name="Payment API Health",
        endpoint_path="/health",
        http_method="GET",
        interval_seconds=60,
        timeout_seconds=10,
    )
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        health_module,
        "get_service_by_id",
        lambda db, service_id: SimpleNamespace(is_active=True),
    )
    mock_db.scalars.return_value.all.return_value = ["ADMIN"]

    monkeypatch.setattr(
        health_module,
        "get_health_check_configs",
        lambda db, service_id: [],
    )
    monkeypatch.setattr(
        health_module,
        "create_config_record",
        lambda **kwargs: config,
    )
    monkeypatch.setattr(
        health_module,
        "create_audit_log",
        lambda **kwargs: captured.update(kwargs),
    )

    result = health_module.create_health_check(
        db=mock_db,
        service_id=service_id,
        config_data=HealthCheckConfigCreate(
            name="Payment API Health",
            endpoint_path="/health",
            interval_seconds=60,
            timeout_seconds=10,
        ),
        actor_id=actor_id,
    )

    assert result is config
    assert captured["actor_id"] == actor_id
    assert captured["action"] == "HEALTH_CHECK_CONFIG_CREATED"
    assert captured["resource_type"] == "HEALTH_CHECK_CONFIG"
    assert captured["resource_id"] == config.id


def test_create_health_check_rejects_missing_service(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        health_module,
        "get_service_by_id",
        lambda db, service_id: None,
    )

    with pytest.raises(health_module.HealthCheckServiceNotFoundError):
        health_module.create_health_check(
            mock_db,
            uuid4(),
            HealthCheckConfigCreate(
                name="Payment API Health",
                endpoint_path="/health",
                interval_seconds=60,
                timeout_seconds=10,
            ),
            uuid4(),
        )


def test_create_health_check_rejects_inactive_service(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        health_module,
        "get_service_by_id",
        lambda db, service_id: SimpleNamespace(is_active=False),
    )

    with pytest.raises(health_module.HealthCheckServiceInactiveError):
        health_module.create_health_check(
            mock_db,
            uuid4(),
            HealthCheckConfigCreate(
                name="Payment API Health",
                endpoint_path="/health",
                interval_seconds=60,
                timeout_seconds=10,
            ),
            uuid4(),
        )

    mock_db.scalars.assert_not_called()


def test_create_health_check_rejects_unassigned_operator(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        health_module,
        "get_service_by_id",
        lambda db, service_id: SimpleNamespace(is_active=True),
    )
    mock_db.scalars.return_value.all.return_value = ["OPERATOR"]

    monkeypatch.setattr(
        health_module,
        "get_assignment",
        lambda **kwargs: None,
    )

    with pytest.raises(health_module.HealthCheckPermissionError):
        health_module.create_health_check(
            mock_db,
            uuid4(),
            HealthCheckConfigCreate(
                name="Payment API Health",
                endpoint_path="/health",
                interval_seconds=60,
                timeout_seconds=10,
            ),
            uuid4(),
        )


def test_create_health_check_rejects_duplicate_name(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    existing_config = SimpleNamespace(
        id=uuid4(),
        name="Payment API Health",
    )

    monkeypatch.setattr(
        health_module,
        "get_service_by_id",
        lambda db, service_id: SimpleNamespace(is_active=True),
    )
    mock_db.scalars.return_value.all.return_value = ["ADMIN"]

    monkeypatch.setattr(
        health_module,
        "get_health_check_configs",
        lambda db, service_id: [existing_config],
    )

    with pytest.raises(health_module.HealthCheckConfigAlreadyExistsError):
        health_module.create_health_check(
            mock_db,
            service_id,
            HealthCheckConfigCreate(
                name="Payment API Health",
                endpoint_path="/health",
                interval_seconds=60,
                timeout_seconds=10,
            ),
            uuid4(),
        )


def test_update_health_check_validates_existing_timeout(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    config_id = uuid4()
    config = SimpleNamespace(
        id=config_id,
        service_id=service_id,
        name="Payment API Health",
        interval_seconds=60,
        timeout_seconds=45,
    )

    monkeypatch.setattr(
        health_module,
        "get_service_by_id",
        lambda db, service_id: SimpleNamespace(is_active=True),
    )
    mock_db.scalars.return_value.all.return_value = ["ADMIN"]

    monkeypatch.setattr(
        health_module,
        "get_health_check_config_by_id",
        lambda **kwargs: config,
    )

    with pytest.raises(ValueError, match="cannot exceed"):
        health_module.update_health_check(
            mock_db,
            service_id,
            config_id,
            HealthCheckConfigUpdate(interval_seconds=30),
            uuid4(),
        )


def test_update_health_check_success_records_audit(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    config_id = uuid4()
    actor_id = uuid4()
    config = SimpleNamespace(
        id=config_id,
        service_id=service_id,
        name="Payment API Health",
        interval_seconds=60,
        timeout_seconds=10,
    )
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        health_module,
        "get_service_by_id",
        lambda db, service_id: SimpleNamespace(is_active=True),
    )
    mock_db.scalars.return_value.all.return_value = ["ADMIN"]

    monkeypatch.setattr(
        health_module,
        "get_health_check_config_by_id",
        lambda **kwargs: config,
    )
    monkeypatch.setattr(
        health_module,
        "update_config_record",
        lambda **kwargs: config,
    )
    monkeypatch.setattr(
        health_module,
        "create_audit_log",
        lambda **kwargs: captured.update(kwargs),
    )

    result = health_module.update_health_check(
        mock_db,
        service_id,
        config_id,
        HealthCheckConfigUpdate(interval_seconds=120),
        actor_id,
    )

    assert result is config
    assert captured["actor_id"] == actor_id
    assert captured["action"] == "HEALTH_CHECK_CONFIG_UPDATED"
    assert captured["metadata"]["before"] == {"interval_seconds": 60}
    assert captured["metadata"]["after"] == {"interval_seconds": 120}


def test_delete_health_check_records_audit_and_deletes_config(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    config_id = uuid4()
    actor_id = uuid4()
    config = SimpleNamespace(
        id=config_id,
        name="Payment API Health",
        endpoint_path="/health",
    )
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        health_module,
        "get_service_by_id",
        lambda db, service_id: SimpleNamespace(is_active=True),
    )
    mock_db.scalars.return_value.all.return_value = ["ADMIN"]

    monkeypatch.setattr(
        health_module,
        "get_health_check_config_by_id",
        lambda **kwargs: config,
    )
    monkeypatch.setattr(
        health_module,
        "create_audit_log",
        lambda **kwargs: captured.update(kwargs),
    )
    monkeypatch.setattr(
        health_module,
        "delete_config_record",
        lambda db, config: captured.update({"deleted": config}),
    )

    health_module.delete_health_check(
        mock_db,
        service_id,
        config_id,
        actor_id,
    )

    assert captured["deleted"] is config
    assert captured["actor_id"] == actor_id
    assert captured["action"] == "HEALTH_CHECK_CONFIG_DELETED"


def test_list_health_checks_rejects_unassigned_operator(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    actor_id = uuid4()

    monkeypatch.setattr(
        health_module,
        "get_service_by_id",
        lambda db, service_id: SimpleNamespace(is_active=True),
    )
    mock_db.scalars.return_value.all.return_value = ["OPERATOR"]

    monkeypatch.setattr(
        health_module,
        "get_assignment",
        lambda **kwargs: None,
    )

    with pytest.raises(health_module.HealthCheckPermissionError):
        health_module.list_health_checks(
            mock_db,
            service_id,
            actor_id,
        )


def test_list_health_checks_rejects_unassigned_operator_with_viewer_role(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    actor_id = uuid4()

    monkeypatch.setattr(
        health_module,
        "get_service_by_id",
        lambda db, service_id: SimpleNamespace(is_active=True),
    )
    mock_db.scalars.return_value.all.return_value = ["OPERATOR", "VIEWER"]

    monkeypatch.setattr(
        health_module,
        "get_assignment",
        lambda **kwargs: None,
    )

    with pytest.raises(health_module.HealthCheckPermissionError):
        health_module.list_health_checks(
            mock_db,
            service_id,
            actor_id,
        )


def test_list_health_checks_allows_viewer(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    actor_id = uuid4()
    configs = [SimpleNamespace(id=uuid4())]

    monkeypatch.setattr(
        health_module,
        "get_service_by_id",
        lambda db, service_id: SimpleNamespace(is_active=True),
    )
    mock_db.scalars.return_value.all.return_value = ["VIEWER"]

    monkeypatch.setattr(
        health_module,
        "get_health_check_configs",
        lambda db, service_id: configs,
    )

    result = health_module.list_health_checks(
        mock_db,
        service_id,
        actor_id,
    )

    assert result == configs


def test_list_health_check_results_rejects_unassigned_operator(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    actor_id = uuid4()

    monkeypatch.setattr(
        health_module,
        "get_service_by_id",
        lambda db, service_id: SimpleNamespace(is_active=True),
    )
    mock_db.scalars.return_value.all.return_value = ["OPERATOR"]

    monkeypatch.setattr(
        health_module,
        "get_assignment",
        lambda **kwargs: None,
    )

    with pytest.raises(health_module.HealthCheckPermissionError):
        health_module.list_health_check_results(
            db=mock_db,
            service_id=service_id,
            actor_id=actor_id,
        )


def test_get_service_health_summary_rejects_unassigned_operator(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    actor_id = uuid4()

    monkeypatch.setattr(
        health_module,
        "get_service_by_id",
        lambda db, service_id: SimpleNamespace(is_active=True),
    )
    mock_db.scalars.return_value.all.return_value = ["OPERATOR"]

    monkeypatch.setattr(
        health_module,
        "get_assignment",
        lambda **kwargs: None,
    )

    with pytest.raises(health_module.HealthCheckPermissionError):
        health_module.get_service_health_summary(
            db=mock_db,
            service_id=service_id,
            actor_id=actor_id,
        )


def test_retrieve_health_check_rejects_unassigned_operator(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    config_id = uuid4()
    actor_id = uuid4()

    monkeypatch.setattr(
        health_module,
        "get_service_by_id",
        lambda db, service_id: SimpleNamespace(is_active=True),
    )
    mock_db.scalars.return_value.all.return_value = ["OPERATOR"]

    monkeypatch.setattr(
        health_module,
        "get_assignment",
        lambda **kwargs: None,
    )

    with pytest.raises(health_module.HealthCheckPermissionError):
        health_module.retrieve_health_check(
            db=mock_db,
            service_id=service_id,
            config_id=config_id,
            actor_id=actor_id,
        )
