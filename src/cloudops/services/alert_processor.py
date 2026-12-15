
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudops.models.alert import Alert
from cloudops.models.alert_integration import AlertIntegration
from cloudops.models.health_check_config import HealthCheckConfig
from cloudops.models.incident import Incident
from cloudops.models.incident_event import IncidentEvent
from cloudops.models.service import Service
from cloudops.repositories.audit import create_audit_log
from cloudops.services.notification import (
    create_incident_event_notifications,
)


class AlertNotFoundError(Exception):
    """Raised when an alert cannot be found."""


class AlertProcessingSkippedError(Exception):
    """Raised when an alert is not eligible for processing."""


class AlertPermanentProcessingError(Exception):
    """Raised when an alert cannot succeed through retrying."""


class AlertServiceNotFoundError(Exception):
    """Raised when the alert's registered service cannot be found."""


def _get_alert_for_processing(
    db: Session,
    alert_id: UUID,
) -> Alert:
    statement = (
        select(Alert)
        .where(Alert.id == alert_id)
        .with_for_update()
    )

    alert = db.scalar(statement)

    if alert is None:
        raise AlertNotFoundError(f"Alert '{alert_id}' was not found.")

    if alert.resolved_at is not None:
        raise AlertProcessingSkippedError(
            f"Alert '{alert_id}' has already recovered."
        )

    if alert.processing_status != "PENDING":
        raise AlertProcessingSkippedError(
            f"Alert '{alert_id}' is not pending processing."
        )

    if (
        alert.next_retry_at is not None
        and alert.next_retry_at > datetime.now(UTC)
    ):
        raise AlertProcessingSkippedError(
            f"Alert '{alert_id}' is not due for retry yet."
        )

    return alert


def _get_correlation_key(
    db: Session,
    alert: Alert,
) -> str | None:
    if not isinstance(alert.payload, dict):
        raise AlertPermanentProcessingError(
            "Alert payload must be a JSON object."
        )

    if alert.health_check_config_id is not None:
        config = db.get(
            HealthCheckConfig,
            alert.health_check_config_id,
        )

        if config is None:
            raise AlertPermanentProcessingError(
                "The health-check configuration no longer exists."
            )

        return config.correlation_key

    correlation_key = alert.payload.get("correlation_key")

    if correlation_key is None:
        return None

    if not isinstance(correlation_key, str) or not correlation_key.strip():
        raise AlertPermanentProcessingError(
            "Alert correlation_key must be a non-empty string."
        )

    if len(correlation_key) > 150:
        raise AlertPermanentProcessingError(
            "Alert correlation_key cannot exceed 150 characters."
        )

    return correlation_key


def _lock_alert_service(
    db: Session,
    service_id: UUID,
) -> Service:
    statement = (
        select(Service)
        .where(Service.id == service_id)
        .with_for_update()
    )

    service = db.scalar(statement)

    if service is None:
        raise AlertServiceNotFoundError(
            f"Service '{service_id}' was not found."
        )

    return service


def _find_active_incident(
    db: Session,
    service_id: UUID,
    correlation_key: str,
) -> Incident | None:
    statement = (
        select(Incident)
        .where(
            Incident.service_id == service_id,
            Incident.correlation_key == correlation_key,
            Incident.status.in_(
                ["OPEN", "ACKNOWLEDGED", "INVESTIGATING"]
            ),
        )
        .with_for_update()
    )

    return db.scalar(statement)


def _create_incident(
    db: Session,
    alert: Alert,
    correlation_key: str | None,
) -> Incident:
    incident = Incident(
        service_id=alert.service_id,
        correlation_key=correlation_key,
        title=alert.title,
        description=alert.payload.get("error_message"),
        severity=alert.severity,
        status="OPEN",
    )

    db.add(incident)
    db.flush()

    create_audit_log(
        db=db,
        actor_id=None,
        action="INCIDENT_CREATED",
        resource_type="INCIDENT",
        resource_id=incident.id,
        metadata={
            "alert_id": str(alert.id),
            "service_id": str(alert.service_id),
            "source_type": alert.source_type,
            "automated": True,
        },
    )

    event = IncidentEvent(
        incident_id=incident.id,
        actor_id=None,
        event_type="INCIDENT_CREATED",
        previous_status=None,
        new_status=None,
        description="Incident automatically created from an alert.",
        metadata_={
            "alert_id": str(alert.id),
            "source_type": alert.source_type,
            "automated": True,
        },
    )
    db.add(event)
    db.flush()

    create_incident_event_notifications(
        db=db,
        incident=incident,
        event=event,
    )

    return incident


def _record_alert_correlation(
    db: Session,
    alert: Alert,
    incident: Incident,
    incident_created: bool,
) -> None:
    alert.incident_id = incident.id
    alert.processing_status = "PROCESSED"
    alert.processed_at = datetime.now(UTC)
    alert.next_retry_at = None
    alert.last_error = None

    db.add(
        IncidentEvent(
            incident_id=incident.id,
            actor_id=None,
            event_type="ALERT_CORRELATED",
            previous_status=None,
            new_status=None,
            description="Alert linked to an incident.",
            metadata_={
                "alert_id": str(alert.id),
                "incident_created": incident_created,
                "source_type": alert.source_type,
                "severity": alert.severity,
            },
        )
    )

    db.flush()


def process_alert(
    db: Session,
    alert_id: UUID,
) -> Alert:
    alert = _get_alert_for_processing(
        db=db,
        alert_id=alert_id,
    )

    _lock_alert_service(
        db=db,
        service_id=alert.service_id,
    )

    correlation_key = _get_correlation_key(
        db=db,
        alert=alert,
    )

    if alert.source_type == "EXTERNAL":
        integration = db.get(
            AlertIntegration,
            alert.integration_id,
        )

        if integration is None or not integration.is_active:
            raise AlertPermanentProcessingError(
                "The alert integration is inactive or unavailable."
            )

    incident = None

    if correlation_key is not None:
        incident = _find_active_incident(
            db=db,
            service_id=alert.service_id,
            correlation_key=correlation_key,
        )

    incident_created = incident is None

    if incident is None:
        incident = _create_incident(
            db=db,
            alert=alert,
            correlation_key=correlation_key,
        )

    _record_alert_correlation(
        db=db,
        alert=alert,
        incident=incident,
        incident_created=incident_created,
    )

    return alert
