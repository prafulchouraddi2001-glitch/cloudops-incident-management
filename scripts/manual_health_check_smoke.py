from datetime import UTC, datetime, timedelta
from uuid import uuid4

from cloudops.core.database import get_session_factory
from cloudops.models.health_check_config import HealthCheckConfig
from cloudops.models.service import Service
from cloudops.models.user import User


def main():
    db = get_session_factory()()
    suffix = uuid4().hex[:8]
    now = datetime.now(UTC)

    try:
        user = User(
            email=f"health-smoke-{suffix}@example.com",
            password_hash="temporary-smoke-test-not-a-real-password",
            full_name="Temporary Health Check Test",
            is_active=True,
        )
        db.add(user)
        db.flush()

        service = Service(
            name=f"Health Check Smoke Test {suffix}",
            slug=f"health-check-smoke-{suffix}",
            description="Temporary service for health-check runtime verification.",
            base_url="http://127.0.0.1:8765",
            owner_id=user.id,
            is_active=True,
        )
        db.add(service)
        db.flush()

        config = HealthCheckConfig(
            service_id=service.id,
            name="Local HTTP Smoke Test",
            endpoint_path="/",
            http_method="GET",
            expected_status_code=200,
            interval_seconds=60,
            timeout_seconds=5,
            failure_threshold=3,
            consecutive_failure_count=0,
            is_enabled=True,
            next_execution_at=now - timedelta(seconds=5),
        )
        db.add(config)
        db.commit()

        print("TEST USER ID:", user.id)
        print("TEST SERVICE ID:", service.id)
        print("TEST CONFIG ID:", config.id)

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
