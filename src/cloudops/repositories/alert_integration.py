from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudops.models.alert_integration import AlertIntegration


def create_alert_integration(
    db: Session,
    service_id: UUID,
    name: str,
    source: str,
    credential_hash: str,
    created_by: UUID,
) -> AlertIntegration:
    integration = AlertIntegration(
        service_id=service_id,
        name=name,
        source=source,
        credential_hash=credential_hash,
        created_by=created_by,
    )

    db.add(integration)
    db.flush()
    db.refresh(integration)

    return integration


def get_alert_integration_by_id(
    db: Session,
    integration_id: UUID,
) -> AlertIntegration | None:
    statement = select(AlertIntegration).where(
        AlertIntegration.id == integration_id
    )

    return db.scalar(statement)


def get_alert_integration_by_credential_hash(
    db: Session,
    credential_hash: str,
) -> AlertIntegration | None:
    statement = select(AlertIntegration).where(
        AlertIntegration.credential_hash == credential_hash
    )

    return db.scalar(statement)


def get_alert_integrations(
    db: Session,
    service_id: UUID,
    limit: int = 100,
    offset: int = 0,
) -> list[AlertIntegration]:
    statement = (
        select(AlertIntegration)
        .where(AlertIntegration.service_id == service_id)
        .order_by(
            AlertIntegration.created_at.desc(),
            AlertIntegration.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    return list(db.scalars(statement).all())


def update_alert_integration_credential(
    db: Session,
    integration: AlertIntegration,
    credential_hash: str,
) -> AlertIntegration:
    integration.credential_hash = credential_hash

    db.flush()
    db.refresh(integration)

    return integration


def update_alert_integration_last_used(
    db: Session,
    integration: AlertIntegration,
    used_at: datetime,
) -> AlertIntegration:
    integration.last_used_at = used_at

    db.flush()

    return integration


def deactivate_alert_integration(
    db: Session,
    integration: AlertIntegration,
) -> AlertIntegration:
    integration.is_active = False

    db.flush()
    db.refresh(integration)

    return integration


def reactivate_alert_integration(
    db: Session,
    integration: AlertIntegration,
) -> AlertIntegration:
    integration.is_active = True

    db.flush()
    db.refresh(integration)

    return integration


def revoke_alert_integration(
    db: Session,
    integration: AlertIntegration,
    revoked_at: datetime,
) -> AlertIntegration:
    integration.is_active = False
    integration.revoked_at = revoked_at

    db.flush()
    db.refresh(integration)

    return integration
