from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cloudops.models.alert import Alert
from cloudops.models.health_check_config import HealthCheckConfig
from cloudops.models.health_check_result import HealthCheckResult
from cloudops.models.service_operator_assignment import ServiceOperatorAssignment
from cloudops.repositories.outbox import create_alert_dispatch_event


def create_health_check_alert(
    db: Session,
    config: HealthCheckConfig,
    result: HealthCheckResult,
) -> Alert:
    alert = Alert(
        service_id=config.service_id,
        health_check_config_id=config.id,
        health_check_result_id=result.id,
        source_type="INTERNAL",
        external_event_id=None,
        severity="HIGH",
        title=f"Health check failed: {config.name}"[:200],
        payload={
            "health_check_name": config.name,
            "endpoint_path": config.endpoint_path,
            "correlation_key": config.correlation_key,
            "failure_count": config.consecutive_failure_count,
            "failure_threshold": config.failure_threshold,
            "result_status": result.status,
            "http_status_code": result.http_status_code,
            "error_message": result.error_message,
        },
        processing_status="PENDING",
    )

    db.add(alert)
    db.flush()

    create_alert_dispatch_event(
        db=db,
        alert_id=alert.id,
        attempt_number=0,
    )

    db.refresh(alert)

    return alert


def get_unresolved_health_check_alerts(
    db: Session,
    config_id: UUID,
) -> list[Alert]:
    statement = (
        select(Alert)
        .where(
            Alert.health_check_config_id == config_id,
            Alert.resolved_at.is_(None),
        )
        .order_by(Alert.received_at.asc())
    )

    return list(db.scalars(statement).all())

def get_alerts(
    db: Session,
    service_id: UUID | None = None,
    incident_id: UUID | None = None,
    severity: str | None = None,
    processing_status: str | None = None,
    source_type: str | None = None,
    operator_id: UUID | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Alert]:
    statement = select(Alert)

    if service_id is not None:
        statement = statement.where(Alert.service_id == service_id)

    if incident_id is not None:
        statement = statement.where(Alert.incident_id == incident_id)

    if severity is not None:
        statement = statement.where(Alert.severity == severity)

    if processing_status is not None:
        statement = statement.where(
            Alert.processing_status == processing_status
        )

    if source_type is not None:
        statement = statement.where(Alert.source_type == source_type)

    if operator_id is not None:
        statement = statement.join(
            ServiceOperatorAssignment,
            ServiceOperatorAssignment.service_id == Alert.service_id,
        ).where(
            ServiceOperatorAssignment.operator_id == operator_id
        )

    if start_date is not None:
        statement = statement.where(
            Alert.received_at >= start_date
        )

    if end_date is not None:
        statement = statement.where(
            Alert.received_at <= end_date
        )

    statement = (
        statement
        .order_by(Alert.received_at.desc(), Alert.id.desc())
        .limit(limit)
        .offset(offset)
    )

    return list(db.scalars(statement).all())


def get_alert_by_id(
    db: Session,
    alert_id: UUID,
) -> Alert | None:
    statement = select(Alert).where(Alert.id == alert_id)
    return db.scalar(statement)

def create_external_alert(
    db: Session,
    integration_id: UUID,
    service_id: UUID,
    external_event_id: str | None,
    severity: str,
    title: str,
    payload: dict,
) -> tuple[Alert, bool]:
    statement = (
        insert(Alert)
        .values(
            integration_id=integration_id,
            service_id=service_id,
            source_type="EXTERNAL",
            external_event_id=external_event_id,
            severity=severity,
            title=title,
            payload=payload,
            processing_status="PENDING",
        )
        .on_conflict_do_nothing(
            index_elements=[
                Alert.integration_id,
                Alert.external_event_id,
            ],
            index_where=(
                Alert.integration_id.is_not(None)
                & Alert.external_event_id.is_not(None)
            ),
        )
        .returning(Alert)
    )

    alert = db.scalars(statement).one_or_none()

    if alert is None:
        if external_event_id is None:
            raise RuntimeError(
                "External alert insertion returned no record."
            )

        alert = db.scalar(
            select(Alert).where(
                Alert.integration_id == integration_id,
                Alert.external_event_id == external_event_id,
            )
        )

        if alert is None:
            raise RuntimeError(
                "Duplicate external alert could not be retrieved."
            )

        return alert, False

    create_alert_dispatch_event(
        db=db,
        alert_id=alert.id,
        attempt_number=0,
    )

    db.refresh(alert)

    return alert, True
