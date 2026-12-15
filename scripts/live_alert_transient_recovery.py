
import time
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import text

from cloudops.core.database import get_session_factory
from cloudops.models.alert import Alert
from cloudops.models.incident import Incident
from cloudops.models.service import Service
from cloudops.models.user import User


def main():
    db = get_session_factory()()

    suffix = uuid4().hex[:8]
    function_name = f"cloudops_retry_fail_{suffix}"
    trigger_name = f"trg_cloudops_retry_fail_{suffix}"
    title = f"TEMP_RETRY_FAIL_{suffix}"

    user = None
    service = None
    alert = None
    trigger_installed = False

    try:
        user = User(
            email=f"live-transient-{suffix}@example.com",
            password_hash="temporary-live-test-not-a-real-password",
            full_name="Temporary Live Retry Test",
            is_active=True,
        )

        db.add(user)
        db.flush()

        service = Service(
            name=f"Live Retry Test {suffix}",
            slug=f"live-retry-{suffix}",
            description="Temporary transient failure recovery test.",
            base_url="http://127.0.0.1:8765",
            owner_id=user.id,
            is_active=True,
        )

        db.add(service)
        db.flush()

        # Install a narrowly scoped failure trigger.
        # It only rejects incidents whose title starts with
        # TEMP_RETRY_FAIL_.

        db.execute(
            text(
                f"""
                CREATE FUNCTION {function_name}()
                RETURNS trigger
                LANGUAGE plpgsql
                AS $$
                BEGIN
                    IF NEW.title LIKE 'TEMP_RETRY_FAIL_%' THEN
                        RAISE EXCEPTION
                            'Temporary live retry test failure';
                    END IF;

                    RETURN NEW;
                END;
                $$
                """
            )
        )

        db.execute(
            text(
                f"""
                CREATE TRIGGER {trigger_name}
                BEFORE INSERT ON incidents
                FOR EACH ROW
                EXECUTE FUNCTION {function_name}()
                """
            )
        )

        trigger_installed = True

        alert = Alert(
            service_id=service.id,
            source_type="INTERNAL",
            severity="HIGH",
            title=title,
            payload={
                "error_message": "Live transient failure verification",
                "correlation_key": f"live-transient-{suffix}",
            },
            processing_status="PENDING",
            retry_count=0,
            next_retry_at=None,
            last_error=None,
            resolved_at=None,
            processed_at=None,
        )

        db.add(alert)
        db.commit()

        user_id = user.id
        service_id = service.id
        alert_id = alert.id

        print("\nLIVE TRANSIENT RETRY TEST CREATED")
        print("User ID:", user_id)
        print("Service ID:", service_id)
        print("Alert ID:", alert_id)
        print("Initial retry count: 0")

        print("\nWaiting for Celery to encounter the temporary failure...")

        deadline = time.monotonic() + 60
        failure_detected = False

        while time.monotonic() < deadline:
            db.expire_all()
            current_alert = db.get(Alert, alert_id)

            if current_alert is None:
                raise RuntimeError("Test alert disappeared.")

            if current_alert.retry_count >= 1:
                if current_alert.next_retry_at is None:
                    raise RuntimeError(
                        "Retry count increased without a retry timestamp."
                    )

                failure_detected = True

                print("\nTRANSIENT FAILURE DETECTED")
                print("Retry count:", current_alert.retry_count)
                print("Last error:", current_alert.last_error)
                print("Next retry:", current_alert.next_retry_at)

                break

            if current_alert.processing_status == "FAILED":
                raise RuntimeError(
                    "Alert unexpectedly entered FAILED status."
                )

            time.sleep(0.5)

        if not failure_detected:
            raise TimeoutError(
                "Celery did not record the expected transient failure."
            )

    finally:
        if trigger_installed:
            print("\nRemoving temporary PostgreSQL trigger...")

            db.rollback()

            db.execute(
                text(
                    f"DROP TRIGGER IF EXISTS {trigger_name} "
                    "ON incidents"
                )
            )

            db.execute(
                text(
                    f"DROP FUNCTION IF EXISTS {function_name}()"
                )
            )

            db.commit()
            trigger_installed = False

            print("Temporary trigger and function removed.")

    try:
        print("\nWaiting for the next Celery retry...")

        deadline = time.monotonic() + 60

        while time.monotonic() < deadline:
            db.expire_all()
            current_alert = db.get(Alert, alert_id)

            if current_alert.processing_status == "PROCESSED":
                incident = db.get(
                    Incident,
                    current_alert.incident_id,
                )

                print("\nLIVE RETRY RECOVERY SUCCESSFUL")
                print("Final status:", current_alert.processing_status)
                print("Final retry count:", current_alert.retry_count)
                print("Last error:", current_alert.last_error)
                print("Next retry:", current_alert.next_retry_at)
                print("Incident ID:", incident.id)
                print("Incident status:", incident.status)

                print("\nTEST RECORD IDs")
                print("User:", user_id)
                print("Service:", service_id)
                print("Alert:", alert_id)
                print("Incident:", incident.id)

                return

            if current_alert.processing_status == "FAILED":
                raise RuntimeError(
                    f"Alert permanently failed: {current_alert.last_error}"
                )

            time.sleep(0.5)

        raise TimeoutError(
            "Alert did not recover within the verification window."
        )

    finally:
        db.close()


if __name__ == "__main__":
    main()
