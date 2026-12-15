from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.services import alert_integration as integration_module


@pytest.fixture
def mock_db() -> MagicMock:
    return MagicMock()


def test_create_integration_success(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    actor_id = uuid4()
    integration_id = uuid4()
    credential = "raw-integration-credential"

    service = SimpleNamespace(id=service_id, is_active=True)
    integration = SimpleNamespace(
        id=integration_id,
        service_id=service_id,
        name="Production",
        source="PROMETHEUS",
    )
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        integration_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )
    monkeypatch.setattr(
        integration_module,
        "create_refresh_token",
        lambda: credential,
    )
    monkeypatch.setattr(
        integration_module,
        "hash_refresh_token",
        lambda token: f"hashed:{token}",
    )

    def fake_create_integration(**kwargs: object):
        captured["creation"] = kwargs
        return integration

    def fake_create_audit_log(**kwargs: object) -> None:
        captured["audit"] = kwargs

    monkeypatch.setattr(
        integration_module,
        "create_alert_integration",
        fake_create_integration,
    )
    monkeypatch.setattr(
        integration_module,
        "create_audit_log",
        fake_create_audit_log,
    )

    result, returned_credential = integration_module.create_integration(
        db=mock_db,
        service_id=service_id,
        name="Production",
        source="PROMETHEUS",
        actor_id=actor_id,
    )

    assert result is integration
    assert returned_credential == credential

    creation = captured["creation"]
    assert creation["credential_hash"] == f"hashed:{credential}"

    audit = captured["audit"]
    assert audit["action"] == "ALERT_INTEGRATION_CREATED"
    assert audit["resource_id"] == integration_id
    assert credential not in str(audit)
    assert f"hashed:{credential}" not in str(audit)


def test_create_integration_rejects_missing_service(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        integration_module,
        "get_service_by_id",
        lambda db, service_id: None,
    )

    with pytest.raises(integration_module.ServiceNotFoundError):
        integration_module.create_integration(
            mock_db,
            uuid4(),
            "Production",
            "PROMETHEUS",
            uuid4(),
        )


def test_create_integration_rejects_inactive_service(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = SimpleNamespace(is_active=False)

    monkeypatch.setattr(
        integration_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )

    with pytest.raises(integration_module.ServiceInactiveError):
        integration_module.create_integration(
            mock_db,
            uuid4(),
            "Production",
            "PROMETHEUS",
            uuid4(),
        )


def test_list_integrations(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service_id = uuid4()
    service = SimpleNamespace(id=service_id)
    integrations = [object(), object()]

    monkeypatch.setattr(
        integration_module,
        "get_service_by_id",
        lambda db, service_id: service,
    )
    monkeypatch.setattr(
        integration_module,
        "get_alert_integrations",
        lambda db, service_id, limit=100, offset=0: integrations,
    )

    result = integration_module.list_integrations(mock_db, service_id)

    assert result == integrations


def test_retrieve_integration_success(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    integration_id = uuid4()
    integration = SimpleNamespace(id=integration_id)

    monkeypatch.setattr(
        integration_module,
        "get_alert_integration_by_id",
        lambda db, integration_id: integration,
    )

    result = integration_module.retrieve_integration(
        mock_db,
        integration_id,
    )

    assert result is integration


def test_retrieve_integration_not_found(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        integration_module,
        "get_alert_integration_by_id",
        lambda db, integration_id: None,
    )

    with pytest.raises(integration_module.AlertIntegrationNotFoundError):
        integration_module.retrieve_integration(mock_db, uuid4())


def test_rotate_integration_credential(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    integration_id = uuid4()
    actor_id = uuid4()
    old_hash = "old-hash"
    credential = "new-raw-credential"

    integration = SimpleNamespace(
        id=integration_id,
        service_id=uuid4(),
        credential_hash=old_hash,
        revoked_at=None,
    )
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        integration_module,
        "get_alert_integration_by_id",
        lambda db, integration_id: integration,
    )
    monkeypatch.setattr(
        integration_module,
        "create_refresh_token",
        lambda: credential,
    )
    monkeypatch.setattr(
        integration_module,
        "hash_refresh_token",
        lambda token: f"hashed:{token}",
    )

    def fake_update(db, integration, credential_hash):
        captured["credential_hash"] = credential_hash
        integration.credential_hash = credential_hash
        return integration

    def fake_audit(**kwargs):
        captured["audit"] = kwargs

    monkeypatch.setattr(
        integration_module,
        "update_alert_integration_credential",
        fake_update,
    )
    monkeypatch.setattr(
        integration_module,
        "create_audit_log",
        fake_audit,
    )

    result, returned_credential = integration_module.rotate_integration_credential(
        mock_db,
        integration_id,
        actor_id,
    )

    assert result is integration
    assert returned_credential == credential
    assert captured["credential_hash"] == f"hashed:{credential}"
    assert integration.credential_hash != old_hash
    assert credential not in str(captured["audit"])
    assert f"hashed:{credential}" not in str(captured["audit"])


def test_rotate_revoked_integration_is_rejected(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    integration = SimpleNamespace(
        id=uuid4(),
        revoked_at=integration_module.datetime.now(integration_module.UTC),
    )

    monkeypatch.setattr(
        integration_module,
        "get_alert_integration_by_id",
        lambda db, integration_id: integration,
    )

    with pytest.raises(integration_module.AlertIntegrationRevokedError):
        integration_module.rotate_integration_credential(
            mock_db,
            integration.id,
            uuid4(),
        )


def test_deactivate_integration(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    integration = SimpleNamespace(
        id=uuid4(),
        service_id=uuid4(),
        is_active=True,
        revoked_at=None,
    )
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        integration_module,
        "get_alert_integration_by_id",
        lambda db, integration_id: integration,
    )

    def fake_deactivate(db, record):
        record.is_active = False
        return record

    monkeypatch.setattr(
        integration_module,
        "deactivate_integration_record",
        fake_deactivate,
    )
    monkeypatch.setattr(
        integration_module,
        "create_audit_log",
        lambda **kwargs: captured.update(kwargs),
    )

    result = integration_module.deactivate_integration(
        mock_db,
        integration.id,
        uuid4(),
    )

    assert result is integration
    assert integration.is_active is False
    assert captured["action"] == "ALERT_INTEGRATION_DEACTIVATED"
    assert captured["resource_id"] == integration.id


def test_reactivate_integration(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    integration = SimpleNamespace(
        id=uuid4(),
        service_id=uuid4(),
        is_active=False,
        revoked_at=None,
    )
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        integration_module,
        "get_alert_integration_by_id",
        lambda db, integration_id: integration,
    )

    def fake_reactivate(db, record):
        record.is_active = True
        return record

    monkeypatch.setattr(
        integration_module,
        "reactivate_integration_record",
        fake_reactivate,
    )
    monkeypatch.setattr(
        integration_module,
        "create_audit_log",
        lambda **kwargs: captured.update(kwargs),
    )

    result = integration_module.reactivate_integration(
        mock_db,
        integration.id,
        uuid4(),
    )

    assert result is integration
    assert integration.is_active is True
    assert captured["action"] == "ALERT_INTEGRATION_REACTIVATED"
    assert captured["resource_id"] == integration.id


def test_reactivate_revoked_integration_is_rejected(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    integration = SimpleNamespace(
        id=uuid4(),
        is_active=False,
        revoked_at=integration_module.datetime.now(integration_module.UTC),
    )

    monkeypatch.setattr(
        integration_module,
        "get_alert_integration_by_id",
        lambda db, integration_id: integration,
    )

    with pytest.raises(integration_module.AlertIntegrationRevokedError):
        integration_module.reactivate_integration(
            mock_db,
            integration.id,
            uuid4(),
        )


def test_revoke_integration(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    integration = SimpleNamespace(
        id=uuid4(),
        service_id=uuid4(),
        is_active=True,
        revoked_at=None,
    )
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        integration_module,
        "get_alert_integration_by_id",
        lambda db, integration_id: integration,
    )

    def fake_revoke(db, integration, revoked_at):
        integration.is_active = False
        integration.revoked_at = revoked_at
        return integration

    monkeypatch.setattr(
        integration_module,
        "revoke_integration_record",
        fake_revoke,
    )
    monkeypatch.setattr(
        integration_module,
        "create_audit_log",
        lambda **kwargs: captured.update(kwargs),
    )

    result = integration_module.revoke_integration(
        mock_db,
        integration.id,
        uuid4(),
    )

    assert result is integration
    assert integration.is_active is False
    assert integration.revoked_at is not None
    assert captured["action"] == "ALERT_INTEGRATION_REVOKED"
    assert captured["resource_id"] == integration.id


def test_revoke_already_revoked_integration_is_idempotent(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    integration = SimpleNamespace(
        id=uuid4(),
        is_active=False,
        revoked_at=integration_module.datetime.now(integration_module.UTC),
    )

    monkeypatch.setattr(
        integration_module,
        "get_alert_integration_by_id",
        lambda db, integration_id: integration,
    )

    audit_called = False

    def unexpected_audit(**kwargs):
        nonlocal audit_called
        audit_called = True

    monkeypatch.setattr(
        integration_module,
        "create_audit_log",
        unexpected_audit,
    )

    result = integration_module.revoke_integration(
        mock_db,
        integration.id,
        uuid4(),
    )

    assert result is integration
    assert audit_called is False


def test_deactivate_already_inactive_integration_is_idempotent(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    integration = SimpleNamespace(
        id=uuid4(),
        is_active=False,
        revoked_at=None,
    )

    monkeypatch.setattr(
        integration_module,
        "get_alert_integration_by_id",
        lambda db, integration_id: integration,
    )

    audit_called = False

    def unexpected_audit(**kwargs):
        nonlocal audit_called
        audit_called = True

    monkeypatch.setattr(
        integration_module,
        "create_audit_log",
        unexpected_audit,
    )

    result = integration_module.deactivate_integration(
        mock_db,
        integration.id,
        uuid4(),
    )

    assert result is integration
    assert audit_called is False


def test_reactivate_already_active_integration_is_idempotent(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    integration = SimpleNamespace(
        id=uuid4(),
        is_active=True,
        revoked_at=None,
    )

    monkeypatch.setattr(
        integration_module,
        "get_alert_integration_by_id",
        lambda db, integration_id: integration,
    )

    audit_called = False

    def unexpected_audit(**kwargs):
        nonlocal audit_called
        audit_called = True

    monkeypatch.setattr(
        integration_module,
        "create_audit_log",
        unexpected_audit,
    )

    result = integration_module.reactivate_integration(
        mock_db,
        integration.id,
        uuid4(),
    )

    assert result is integration
    assert audit_called is False
