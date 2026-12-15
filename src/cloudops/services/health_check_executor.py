
from datetime import UTC, datetime, timedelta
from time import perf_counter
from uuid import UUID, uuid4

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cloudops.core.url_security import (
    UnsafeServiceURL,
    resolve_public_service_url,
)
from cloudops.models.alert import Alert
from cloudops.models.health_check_config import HealthCheckConfig
from cloudops.models.health_check_result import HealthCheckResult
from cloudops.models.incident import Incident
from cloudops.models.incident_event import IncidentEvent
from cloudops.models.service import Service
from cloudops.repositories.alert import create_health_check_alert
from cloudops.repositories.audit import create_audit_log
from cloudops.services.notification import (
    create_incident_event_notifications,
)

LEASE_GRACE_SECONDS = 30


class HealthCheckExecutionNotFoundError(Exception):
    pass


class HealthCheckExecutionSkippedError(Exception):
    pass



def _resolve_recovered_health_check_alerts(
    db: Session,
    config_id: UUID,
    result: HealthCheckResult,
) -> None:
    resolved_at = datetime.now(UTC)

    alerts = list(
        db.scalars(
            select(Alert)
            .where(
                Alert.health_check_config_id == config_id,
                Alert.resolved_at.is_(None),
            )
            .order_by(Alert.received_at.asc(), Alert.id.asc())
            .with_for_update()
        ).all()
    )

    if not alerts:
        return

    incident_ids = sorted(
        {
            alert.incident_id
            for alert in alerts
            if alert.incident_id is not None
        },
        key=str,
    )

    incidents = []

    if incident_ids:
        incidents = list(
            db.scalars(
                select(Incident)
                .where(Incident.id.in_(incident_ids))
                .order_by(Incident.id.asc())
                .with_for_update()
            ).all()
        )

    for alert in alerts:
        alert.resolved_at = resolved_at

        # A recovered alert that was never processed must not remain
        # PENDING and be repeatedly dispatched.
        if alert.processing_status == "PENDING":
            alert.processing_status = "PROCESSED"
            alert.processed_at = resolved_at

        if alert.incident_id is None:
            continue

        db.add(
            IncidentEvent(
                incident_id=alert.incident_id,
                actor_id=None,
                event_type="ALERT_RECOVERED",
                previous_status=None,
                new_status=None,
                description=(
                    "Health-check alert automatically recovered."
                ),
                metadata_={
                    "alert_id": str(alert.id),
                    "health_check_config_id": str(config_id),
                    "health_check_result_id": str(result.id),
                    "automated": True,
                },
            )
        )

    db.flush()

    for incident in incidents:
        unresolved_count = db.scalar(
            select(func.count(Alert.id)).where(
                Alert.incident_id == incident.id,
                Alert.resolved_at.is_(None),
            )
        )

        if unresolved_count != 0:
            continue

        if incident.status not in (
            "OPEN",
            "ACKNOWLEDGED",
            "INVESTIGATING",
        ):
            continue

        previous_status = incident.status

        incident.status = "RESOLVED"
        incident.resolved_at = resolved_at

        create_audit_log(
            db=db,
            actor_id=None,
            action="INCIDENT_RESOLVED",
            resource_type="INCIDENT",
            resource_id=incident.id,
            metadata={
                "previous_status": previous_status,
                "new_status": "RESOLVED",
                "health_check_config_id": str(config_id),
                "health_check_result_id": str(result.id),
                "automated": True,
            },
        )

        event = IncidentEvent(
            incident_id=incident.id,
            actor_id=None,
            event_type="INCIDENT_RESOLVED",
            previous_status=previous_status,
            new_status="RESOLVED",
            description=(
                "Incident automatically resolved after all "
                "linked alerts recovered."
            ),
            metadata_={
                "health_check_config_id": str(config_id),
                "health_check_result_id": str(result.id),
                "automated": True,
            },
        )
        db.add(event)

        create_incident_event_notifications(
            db=db,
            incident=incident,
            event=event,
        )


def execute_health_check(
    db: Session,
    config_id: UUID,
    lease_token: UUID,
) -> HealthCheckResult:
    current_time = datetime.now(UTC)

    # Phase 1: Validate and claim the dispatch lease.
    config = db.scalar(
        select(HealthCheckConfig)
        .where(HealthCheckConfig.id == config_id)
        .with_for_update()
    )

    if config is None:
        raise HealthCheckExecutionNotFoundError(
            "Health-check configuration not found."
        )

    if (
        config.execution_lease_token != lease_token
        or config.execution_lease_until is None
        or config.execution_lease_until <= current_time
    ):
        raise HealthCheckExecutionSkippedError(
            "The health-check task has a stale or expired lease."
        )

    if not config.is_enabled:
        config.execution_lease_token = None
        config.execution_lease_until = None
        db.commit()
        raise HealthCheckExecutionSkippedError(
            "Health-check configuration is disabled."
        )

    service = db.get(Service, config.service_id)

    if service is None or not service.is_active:
        config.execution_lease_token = None
        config.execution_lease_until = None
        db.commit()
        raise HealthCheckExecutionSkippedError(
            "The registered service is inactive or unavailable."
        )

    # Snapshot values before committing and releasing the row lock.
    service_id = config.service_id
    url = (
        f"{service.base_url.rstrip('/')}/"
        f"{config.endpoint_path.lstrip('/')}"
    )
    http_method = config.http_method
    expected_status_code = config.expected_status_code
    timeout_seconds = config.timeout_seconds

    execution_token = uuid4()
    config.execution_lease_token = execution_token
    config.execution_lease_until = current_time + timedelta(
        seconds=timeout_seconds + LEASE_GRACE_SECONDS,
    )

    db.commit()

    # Phase 2: Execute the HTTP request without holding a DB transaction.
    status = "FAILURE"
    response_time_ms = None
    http_status_code = None
    error_message = None

    started_at = perf_counter()

    try:
        original_url = httpx.URL(url)
        hostname, validated_ip = resolve_public_service_url(url)
        pinned_url = original_url.copy_with(host=validated_ip)

        with httpx.Client(
            timeout=float(timeout_seconds),
            follow_redirects=False,
            trust_env=False,
        ) as client:
            response = client.request(
                method=http_method,
                url=pinned_url,
                headers={"Host": original_url.netloc.decode("ascii")},
                extensions={"sni_hostname": hostname},
            )

        response_time_ms = round(
            (perf_counter() - started_at) * 1000
        )
        http_status_code = response.status_code

        if response.status_code == expected_status_code:
            status = "SUCCESS"
        else:
            error_message = (
                f"Expected HTTP {expected_status_code}, "
                f"received HTTP {response.status_code}."
            )

    except UnsafeServiceURL as exc:
        response_time_ms = round(
            (perf_counter() - started_at) * 1000
        )
        error_message = str(exc)

    except httpx.TimeoutException:
        response_time_ms = round(
            (perf_counter() - started_at) * 1000
        )
        status = "TIMEOUT"
        error_message = (
            f"Request timed out after {timeout_seconds} seconds."
        )

    except httpx.RequestError as exc:
        response_time_ms = round(
            (perf_counter() - started_at) * 1000
        )
        error_message = str(exc)[:2000] or "HTTP request failed."

    # Phase 3: Finalize only if this execution still owns the lease.
    config = db.scalar(
        select(HealthCheckConfig)
        .where(HealthCheckConfig.id == config_id)
        .with_for_update()
    )

    if config is None:
        raise HealthCheckExecutionSkippedError(
            "The health-check configuration was removed during execution."
        )

    if config.execution_lease_token != execution_token:
        raise HealthCheckExecutionSkippedError(
            "The execution lease was reclaimed before completion."
        )

    previous_failure_count = config.consecutive_failure_count

    if status == "SUCCESS":
        config.consecutive_failure_count = 0
    else:
        config.consecutive_failure_count += 1

    config.execution_lease_token = None
    config.execution_lease_until = None

    result = HealthCheckResult(
        config_id=config_id,
        service_id=service_id,
        status=status,
        response_time_ms=response_time_ms,
        http_status_code=http_status_code,
        error_message=error_message,
    )

    db.add(result)
    db.flush()
    db.refresh(result)

    if status == "SUCCESS":
        _resolve_recovered_health_check_alerts(
            db=db,
            config_id=config_id,
            result=result,
        )

    # Create an alert only when the failure threshold is crossed.
    elif (
        previous_failure_count < config.failure_threshold
        and config.consecutive_failure_count >= config.failure_threshold
    ):
        create_health_check_alert(
            db=db,
            config=config,
            result=result,
        )

    return result
