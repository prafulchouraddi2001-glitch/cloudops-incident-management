import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import delete, select

from cloudops.core.database import get_session_factory
from cloudops.models.alert import Alert
from cloudops.models.health_check_config import HealthCheckConfig
from cloudops.models.health_check_result import HealthCheckResult
from cloudops.models.incident import Incident
from cloudops.models.incident_event import IncidentEvent
from cloudops.models.outbox_event import OutboxEvent
from cloudops.models.service import Service
from cloudops.models.user import User


def main() -> None:
    db = get_session_factory()()

    suffix = uuid4().hex[:10]

    user_id = None
    service_id = None
    config_id = None

    try:
        user = User(
            email=f"live-outbox-{suffix}@example.com",
            password_hash="temporary-live-outbox-test",
            full_name="Temporary Outbox Verification",
            is_active=True,
        )
        db.add(user)
        db.flush()

        service = Service(
            name=f"Live Outbox Test {suffix}",
            slug=f"live-outbox-{suffix}",
            description="Temporary transactional Outbox verification.",
            base_url="http://127.0.0.1:1",
            owner_id=user.id,
            is_active=True,
        )
        db.add(service)
        db.flush()

        config = HealthCheckConfig(
            service_id=service.id,
            name=f"Outbox Verification {suffix}",
            correlation_key=f"live-outbox-{suffix}",
            endpoint_path="/health",
            http_method="GET",
            expected_status_code=200,
            interval_seconds=60,
            timeout_seconds=3,
            failure_threshold=1,
            consecutive_failure_count=0,
            is_enabled=True,
            next_execution_at=datetime.now(UTC) - timedelta(seconds=1),
        )
        db.add(config)
        db.flush()

        user_id = user.id
        service_id = service.id
        config_id = config.id

        db.commit()

        print("LIVE OUTBOX TEST CREATED")
        print("Service ID:", service_id)
        print("Health-check config ID:", config_id)
        print("Endpoint:", service.base_url + config.endpoint_path)
        print("\nWaiting for Beat and Celery to process the health check...")

        deadline = time.monotonic() + 120

        while time.monotonic() < deadline:
            db.expire_all()

            alert = db.scalar(
                select(Alert)
                .where(Alert.health_check_config_id == config_id)
                .order_by(Alert.received_at.desc())
                .limit(1)
            )

            if alert is not None:
                event = db.scalar(
                    select(OutboxEvent).where(
                        OutboxEvent.alert_id == alert.id
                    )
                )

                print(
                    "Alert status:",
                    alert.processing_status,
                    "| Outbox status:",
                    event.status if event else "NOT CREATED",
                )

                if (
                    event is not None
                    and event.status == "PUBLISHED"
                    and alert.processing_status == "PROCESSED"
                    and alert.incident_id is not None
                ):
                    incident = db.get(Incident, alert.incident_id)

                    print("\nLIVE OUTBOX VERIFICATION PASSED")
                    print("Alert ID:", alert.id)
                    print("Outbox event ID:", event.id)
                    print("Outbox status:", event.status)
                    print("Publish attempts:", event.attempt_count)
                    print("Alert status:", alert.processing_status)
                    print("Incident ID:", incident.id)
                    print("Incident status:", incident.status)
                    return

                if alert.processing_status == "FAILED":
                    raise RuntimeError(
                        f"Alert processing failed: {alert.last_error}"
                    )

            time.sleep(1)

        raise TimeoutError(
            "The complete health-check-to-Outbox-to-incident "
            "flow did not finish within 120 seconds."
        )

    finally:
        db.rollback()

        if service_id is not None and user_id is not None:
            print("\nCleaning up temporary verification records...")

            incident_ids = list(
                db.scalars(
                    select(Incident.id).where(
                        Incident.service_id == service_id
                    )
                ).all()
            )

            if incident_ids:
                db.execute(
                    delete(IncidentEvent).where(
                        IncidentEvent.incident_id.in_(incident_ids)
                    )
                )

            db.execute(
                delete(Alert).where(Alert.service_id == service_id)
            )

            if incident_ids:
                db.execute(
                    delete(Incident).where(
                        Incident.id.in_(incident_ids)
                    )
                )

            db.execute(
                delete(HealthCheckResult).where(
                    HealthCheckResult.service_id == service_id
                )
            )

            db.execute(
                delete(HealthCheckConfig).where(
                    HealthCheckConfig.service_id == service_id
                )
            )

            db.execute(
                delete(Service).where(Service.id == service_id)
            )

            db.execute(
                delete(User).where(User.id == user_id)
            )

            db.commit()

            print("Temporary records cleaned up.")

        db.close()


if __name__ == "__main__":
    main()
