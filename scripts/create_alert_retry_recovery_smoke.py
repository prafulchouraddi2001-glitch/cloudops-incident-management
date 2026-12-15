
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from cloudops.core.database import get_session_factory
from cloudops.models.alert import Alert
from cloudops.models.service import Service
from cloudops.models.user import User


def main():
    db = get_session_factory()()

    try:
        suffix = uuid4().hex[:8]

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
            description="Temporary alert retry recovery verification.",
            base_url="http://127.0.0.1:8765",
            owner_id=user.id,
            is_active=True,
        )

        db.add(service)
        db.flush()

        alert = Alert(
            service_id=service.id,
            source_type="INTERNAL",
            severity="HIGH",
            title=f"Temporary recovery test alert {suffix}",
            payload={
                "error_message": (
                    "Live retry-and-recovery verification"
                ),
                "correlation_key": (
                    f"live-retry-recovery-{suffix}"
                ),
            },
            processing_status="PENDING",
            retry_count=1,
            next_retry_at=datetime.now(UTC) - timedelta(seconds=5),
            last_error="Simulated previous transient failure.",
            resolved_at=None,
            processed_at=None,
        )

        db.add(alert)
        db.flush()

        user_id = user.id
        service_id = service.id
        alert_id = alert.id

        db.commit()

        print("\nTEMPORARY RECOVERY TEST RECORDS CREATED")
        print("User ID:", user_id)
        print("Service ID:", service_id)
        print("Alert ID:", alert_id)
        print("Initial status:", alert.processing_status)
        print("Initial retry count:", alert.retry_count)
        print("Retry already due:", alert.next_retry_at)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
