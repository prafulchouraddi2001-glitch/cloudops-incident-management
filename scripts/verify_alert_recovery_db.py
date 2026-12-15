
from uuid import uuid4

from sqlalchemy import select

from cloudops.core.database import get_session_factory
from cloudops.models.alert import Alert
from cloudops.models.health_check_config import HealthCheckConfig
from cloudops.models.health_check_result import HealthCheckResult
from cloudops.models.incident import Incident
from cloudops.models.incident_event import IncidentEvent
from cloudops.models.service import Service
from cloudops.models.user import User
from cloudops.services.health_check_executor import (
    _resolve_recovered_health_check_alerts,
)


def main():
    db = get_session_factory()()

    try:
        suffix = uuid4().hex[:8]

        # Create an isolated temporary user and service.
        user = User(
            email=f"alert-recovery-{suffix}@example.com",
            password_hash="temporary-smoke-test-not-a-real-password",
            full_name="Temporary Alert Recovery Test",
            is_active=True,
        )
        db.add(user)
        db.flush()

        service = Service(
            name=f"Alert Recovery Test {suffix}",
            slug=f"alert-recovery-{suffix}",
            description="Temporary PostgreSQL alert recovery verification.",
            base_url="http://127.0.0.1:8765",
            owner_id=user.id,
            is_active=True,
        )
        db.add(service)
        db.flush()

        # Two health checks share one correlation key.
        config_one = HealthCheckConfig(
            service_id=service.id,
            name="Recovery Test One",
            correlation_key="shared-recovery-test",
            endpoint_path="/",
            http_method="GET",
            expected_status_code=200,
            interval_seconds=60,
            timeout_seconds=5,
            failure_threshold=3,
            consecutive_failure_count=3,
            is_enabled=True,
        )

        config_two = HealthCheckConfig(
            service_id=service.id,
            name="Recovery Test Two",
            correlation_key="shared-recovery-test",
            endpoint_path="/",
            http_method="GET",
            expected_status_code=200,
            interval_seconds=60,
            timeout_seconds=5,
            failure_threshold=3,
            consecutive_failure_count=3,
            is_enabled=True,
        )

        db.add_all([config_one, config_two])
        db.flush()

        incident = Incident(
            service_id=service.id,
            correlation_key="shared-recovery-test",
            title="Shared recovery verification incident",
            description="Temporary incident for database verification.",
            severity="HIGH",
            status="OPEN",
        )
        db.add(incident)
        db.flush()

        result_one = HealthCheckResult(
            config_id=config_one.id,
            service_id=service.id,
            status="SUCCESS",
            response_time_ms=25,
            http_status_code=200,
        )

        result_two = HealthCheckResult(
            config_id=config_two.id,
            service_id=service.id,
            status="SUCCESS",
            response_time_ms=30,
            http_status_code=200,
        )

        db.add_all([result_one, result_two])
        db.flush()

        now = result_one.checked_at

        alert_one = Alert(
            service_id=service.id,
            incident_id=incident.id,
            health_check_config_id=config_one.id,
            health_check_result_id=result_one.id,
            resolved_at=None,
            source_type="INTERNAL",
            external_event_id=None,
            severity="HIGH",
            title="Recovery test alert one",
            payload={"correlation_key": "shared-recovery-test"},
            processing_status="PROCESSED",
            received_at=now,
            processed_at=now,
        )

        alert_two = Alert(
            service_id=service.id,
            incident_id=incident.id,
            health_check_config_id=config_two.id,
            health_check_result_id=result_two.id,
            resolved_at=None,
            source_type="INTERNAL",
            external_event_id=None,
            severity="HIGH",
            title="Recovery test alert two",
            payload={"correlation_key": "shared-recovery-test"},
            processing_status="PROCESSED",
            received_at=now,
            processed_at=now,
        )

        db.add_all([alert_one, alert_two])
        db.flush()

        print("Temporary test records created.")
        print("Incident:", incident.id)

        # Recovery of the first alert must NOT resolve the incident.
        _resolve_recovered_health_check_alerts(
            db=db,
            config_id=config_one.id,
            result=result_one,
        )

        db.flush()

        assert alert_one.resolved_at is not None
        assert alert_two.resolved_at is None
        assert incident.status == "OPEN"
        assert incident.resolved_at is None

        print("PASS: First alert recovered; incident remains OPEN.")

        # Recovery of the second alert must resolve the incident.
        _resolve_recovered_health_check_alerts(
            db=db,
            config_id=config_two.id,
            result=result_two,
        )

        db.flush()

        assert alert_two.resolved_at is not None
        assert incident.status == "RESOLVED"
        assert incident.resolved_at is not None

        print("PASS: Second alert recovered; incident is RESOLVED.")

        event_types = list(
            db.scalars(
                select(IncidentEvent.event_type).where(
                    IncidentEvent.incident_id == incident.id
                )
            ).all()
        )

        assert event_types.count("ALERT_RECOVERED") == 2
        assert event_types.count("INCIDENT_RESOLVED") == 1

        print("PASS: Incident history contains both recovery events.")
        print("PASS: Exactly one incident resolution event recorded.")
        print("ALL DATABASE RECOVERY CHECKS PASSED.")

    except Exception:
        raise

    finally:
        # This verification is intentionally non-persistent.
        # All temporary records are rolled back, even on success.
        db.rollback()
        db.close()
        print("Temporary database transaction rolled back.")


if __name__ == "__main__":
    main()
