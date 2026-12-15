from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from cloudops.core.security import (
    create_refresh_token,
    hash_refresh_token,
)
from cloudops.models.alert_integration import AlertIntegration
from cloudops.repositories.alert_integration import (
    create_alert_integration,
    get_alert_integration_by_credential_hash,
    get_alert_integration_by_id,
    get_alert_integrations,
    update_alert_integration_credential,
    update_alert_integration_last_used,
)
from cloudops.repositories.alert_integration import (
    deactivate_alert_integration as deactivate_integration_record,
)
from cloudops.repositories.alert_integration import (
    reactivate_alert_integration as reactivate_integration_record,
)
from cloudops.repositories.alert_integration import (
    revoke_alert_integration as revoke_integration_record,
)
from cloudops.repositories.audit import create_audit_log
from cloudops.repositories.service import get_service_by_id


class AlertIntegrationNotFoundError(Exception):
    """Raised when an alert integration does not exist."""


class AlertIntegrationRevokedError(Exception):
    """Raised when an operation is attempted on a revoked integration."""


class AlertIntegrationInactiveError(Exception):
    """Raised when an operation requires an active integration."""


class ServiceNotFoundError(Exception):
    """Raised when the associated service does not exist."""


class ServiceInactiveError(Exception):
    """Raised when an integration is created for an inactive service."""

class InvalidAlertIntegrationCredentialError(Exception):
    """Raised when an integration credential is invalid."""


def create_integration(
    db: Session,
    service_id: UUID,
    name: str,
    source: str,
    actor_id: UUID,
) -> tuple[AlertIntegration, str]:
    service = get_service_by_id(db, service_id)

    if service is None:
        raise ServiceNotFoundError(
            f"Service '{service_id}' was not found."
        )

    if not service.is_active:
        raise ServiceInactiveError(
            f"Service '{service_id}' is inactive."
        )

    credential = create_refresh_token()

    integration = create_alert_integration(
        db=db,
        service_id=service_id,
        name=name,
        source=source,
        credential_hash=hash_refresh_token(credential),
        created_by=actor_id,
    )

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="ALERT_INTEGRATION_CREATED",
        resource_type="ALERT_INTEGRATION",
        resource_id=integration.id,
        metadata={
            "service_id": str(service_id),
            "name": integration.name,
            "source": integration.source,
        },
    )

    return integration, credential


def list_integrations(
    db: Session,
    service_id: UUID,
    limit: int = 100,
    offset: int = 0,
) -> list[AlertIntegration]:
    if get_service_by_id(db, service_id) is None:
        raise ServiceNotFoundError(
            f"Service '{service_id}' was not found."
        )

    return get_alert_integrations(
        db,
        service_id,
        limit=limit,
        offset=offset,
    )


def retrieve_integration(
    db: Session,
    integration_id: UUID,
) -> AlertIntegration:
    integration = get_alert_integration_by_id(db, integration_id)

    if integration is None:
        raise AlertIntegrationNotFoundError(
            f"Alert integration '{integration_id}' was not found."
        )

    return integration


def rotate_integration_credential(
    db: Session,
    integration_id: UUID,
    actor_id: UUID,
) -> tuple[AlertIntegration, str]:
    integration = retrieve_integration(db, integration_id)

    if integration.revoked_at is not None:
        raise AlertIntegrationRevokedError(
            "A revoked integration cannot have its credential rotated."
        )

    credential = create_refresh_token()

    update_alert_integration_credential(
        db=db,
        integration=integration,
        credential_hash=hash_refresh_token(credential),
    )

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="ALERT_INTEGRATION_CREDENTIAL_ROTATED",
        resource_type="ALERT_INTEGRATION",
        resource_id=integration.id,
        metadata={
            "service_id": str(integration.service_id),
        },
    )

    return integration, credential


def deactivate_integration(
    db: Session,
    integration_id: UUID,
    actor_id: UUID,
) -> AlertIntegration:
    integration = retrieve_integration(db, integration_id)

    if integration.revoked_at is not None:
        raise AlertIntegrationRevokedError(
            "A revoked integration cannot be deactivated."
        )

    if not integration.is_active:
        return integration

    deactivate_integration_record(db, integration)

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="ALERT_INTEGRATION_DEACTIVATED",
        resource_type="ALERT_INTEGRATION",
        resource_id=integration.id,
        metadata={
            "service_id": str(integration.service_id),
            "before": {"is_active": True},
            "after": {"is_active": False},
        },
    )

    return integration


def reactivate_integration(
    db: Session,
    integration_id: UUID,
    actor_id: UUID,
) -> AlertIntegration:
    integration = retrieve_integration(db, integration_id)

    if integration.revoked_at is not None:
        raise AlertIntegrationRevokedError(
            "A revoked integration cannot be reactivated."
        )

    if integration.is_active:
        return integration

    reactivate_integration_record(db, integration)

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="ALERT_INTEGRATION_REACTIVATED",
        resource_type="ALERT_INTEGRATION",
        resource_id=integration.id,
        metadata={
            "service_id": str(integration.service_id),
            "before": {"is_active": False},
            "after": {"is_active": True},
        },
    )

    return integration


def revoke_integration(
    db: Session,
    integration_id: UUID,
    actor_id: UUID,
) -> AlertIntegration:
    integration = retrieve_integration(db, integration_id)

    if integration.revoked_at is not None:
        return integration

    revoked_at = datetime.now(UTC)

    revoke_integration_record(
        db=db,
        integration=integration,
        revoked_at=revoked_at,
    )

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="ALERT_INTEGRATION_REVOKED",
        resource_type="ALERT_INTEGRATION",
        resource_id=integration.id,
        metadata={
            "service_id": str(integration.service_id),
            "is_active": False,
            "revoked": True,
        },
    )

    return integration

def authenticate_integration(
    db: Session,
    credential: str,
) -> AlertIntegration:
    if not credential:
        raise InvalidAlertIntegrationCredentialError(
            "Invalid integration credential."
        )

    integration = get_alert_integration_by_credential_hash(
        db=db,
        credential_hash=hash_refresh_token(credential),
    )

    if integration is None:
        raise InvalidAlertIntegrationCredentialError(
            "Invalid integration credential."
        )

    if integration.revoked_at is not None:
        raise AlertIntegrationRevokedError(
            "The integration has been revoked."
        )

    if not integration.is_active:
        raise AlertIntegrationInactiveError(
            "The integration is inactive."
        )

    update_alert_integration_last_used(
        db=db,
        integration=integration,
        used_at=datetime.now(UTC),
    )

    return integration