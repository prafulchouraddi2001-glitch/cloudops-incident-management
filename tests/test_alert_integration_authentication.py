from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.services import alert_integration as integration_module


@pytest.fixture
def mock_db() -> MagicMock:
    return MagicMock()
def test_authenticate_integration_success(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    credential = "valid-integration-credential"
    integration = SimpleNamespace(
        id=uuid4(),
        is_active=True,
        revoked_at=None,
        last_used_at=None,
    )
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        integration_module,
        "hash_refresh_token",
        lambda token: f"hashed:{token}",
    )
    monkeypatch.setattr(
        integration_module,
        "get_alert_integration_by_credential_hash",
        lambda db, credential_hash: integration,
    )

    def fake_update_last_used(db, integration, used_at):
        captured["used_at"] = used_at
        integration.last_used_at = used_at
        return integration

    monkeypatch.setattr(
        integration_module,
        "update_alert_integration_last_used",
        fake_update_last_used,
    )

    result = integration_module.authenticate_integration(
        mock_db,
        credential,
    )

    assert result is integration
    assert integration.last_used_at is not None
    assert captured["used_at"].tzinfo is not None

def test_authenticate_integration_rejects_invalid_credential(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        integration_module,
        "hash_refresh_token",
        lambda token: f"hashed:{token}",
    )
    monkeypatch.setattr(
        integration_module,
        "get_alert_integration_by_credential_hash",
        lambda db, credential_hash: None,
    )

    with pytest.raises(
        integration_module.InvalidAlertIntegrationCredentialError
    ):
        integration_module.authenticate_integration(
            mock_db,
            "invalid-credential",
        )

def test_authenticate_integration_rejects_inactive_integration(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    integration = SimpleNamespace(
        id=uuid4(),
        is_active=False,
        revoked_at=None,
        last_used_at=None,
    )

    monkeypatch.setattr(
        integration_module,
        "hash_refresh_token",
        lambda token: f"hashed:{token}",
    )
    monkeypatch.setattr(
        integration_module,
        "get_alert_integration_by_credential_hash",
        lambda db, credential_hash: integration,
    )

    with pytest.raises(integration_module.AlertIntegrationInactiveError):
        integration_module.authenticate_integration(
            mock_db,
            "inactive-integration-credential",
        )

def test_authenticate_integration_rejects_revoked_integration(
    mock_db: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    integration = SimpleNamespace(
        id=uuid4(),
        is_active=False,
        revoked_at=integration_module.datetime.now(integration_module.UTC),
        last_used_at=None,
    )

    monkeypatch.setattr(
        integration_module,
        "hash_refresh_token",
        lambda token: f"hashed:{token}",
    )
    monkeypatch.setattr(
        integration_module,
        "get_alert_integration_by_credential_hash",
        lambda db, credential_hash: integration,
    )

    with pytest.raises(integration_module.AlertIntegrationRevokedError):
        integration_module.authenticate_integration(
            mock_db,
            "revoked-integration-credential",
        )