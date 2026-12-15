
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
            email=f"alert-retry-{suffix}@example.com",
            password_hash="temporary-smoke-test-not-a-real-password",
            full_name="Temporary Alert Retry Test",
            is_active=True,
        )

        db.add(user)
        db.flush()

        service = Service(
            name=f"Alert Retry Test {suffix}",
            slug=f"alert-retry-{suffix}",
            description="Temporary alert retry verification service.",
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
            title=f"Temporary retry test alert {suffix}",
            payload="temporary-invalid-retry-test-payload",
            processing_status="PENDING",
            retry_count=0,
            next_retry_at=None,
            last_error=None,
            resolved_at=None,
            processed_at=None,
        )

        db.add(alert)
        db.flush()

        alert_id = alert.id
        service_id = service.id
        user_id = user.id

        db.commit()

        print("TEMPORARY RETRY TEST RECORDS CREATED")
        print("User ID:", user_id)
        print("Service ID:", service_id)
        print("Alert ID:", alert_id)
        print("Initial status:", alert.processing_status)
        print("Initial retry count:", alert.retry_count)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
