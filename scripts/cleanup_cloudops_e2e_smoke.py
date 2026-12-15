
from uuid import UUID

from sqlalchemy import delete

from cloudops.core.database import get_session_factory
from cloudops.models.alert import Alert
from cloudops.models.health_check_config import HealthCheckConfig
from cloudops.models.health_check_result import HealthCheckResult
from cloudops.models.incident import Incident
from cloudops.models.incident_event import IncidentEvent
from cloudops.models.service import Service
from cloudops.models.user import User

USER_ID = UUID("8fee3888-43dc-4ae8-bc31-767f38c3d302")
SERVICE_ID = UUID("eebf025f-e0d8-4690-94c5-cfa25c67740a")
CONFIG_ID = UUID("c89860b4-8461-4539-9555-aae895b07208")
ALERT_ID = UUID("2dc37afa-de0d-4fb9-b7e6-8c8419d20ab7")
INCIDENT_ID = UUID("95b7c649-3771-4154-b7c8-ebb206e7093b")


def main():
    db = get_session_factory()()

    try:
        user = db.get(User, USER_ID)
        service = db.get(Service, SERVICE_ID)
        config = db.get(HealthCheckConfig, CONFIG_ID)
        alert = db.get(Alert, ALERT_ID)
        incident = db.get(Incident, INCIDENT_ID)

        # Verify that every record belongs to this exact test.
        if not all((user, service, config, alert, incident)):
            raise RuntimeError(
                "Cleanup aborted: one or more expected records are missing."
            )

        if (
            not user.email.startswith("health-smoke-")
            or service.owner_id != USER_ID
            or not service.slug.startswith("health-check-smoke-")
            or config.service_id != SERVICE_ID
            or config.name != "Local HTTP Smoke Test"
            or alert.health_check_config_id != CONFIG_ID
            or alert.service_id != SERVICE_ID
            or alert.incident_id != INCIDENT_ID
            or alert.resolved_at is None
            or incident.service_id != SERVICE_ID
            or incident.status != "RESOLVED"
        ):
            raise RuntimeError(
                "Cleanup aborted: test record identity or state mismatch."
            )

        print("Verified temporary test records.")
        print("Beginning cleanup...")

        result = db.execute(
            delete(IncidentEvent).where(
                IncidentEvent.incident_id == INCIDENT_ID
            )
        )
        print("Incident events deleted:", result.rowcount)

        result = db.execute(
            delete(Alert).where(
                Alert.id == ALERT_ID,
                Alert.health_check_config_id == CONFIG_ID,
                Alert.service_id == SERVICE_ID,
                Alert.incident_id == INCIDENT_ID,
            )
        )
        print("Alerts deleted:", result.rowcount)

        result = db.execute(
            delete(Incident).where(
                Incident.id == INCIDENT_ID,
                Incident.service_id == SERVICE_ID,
            )
        )
        print("Incidents deleted:", result.rowcount)

        result = db.execute(
            delete(HealthCheckResult).where(
                HealthCheckResult.config_id == CONFIG_ID
            )
        )
        print("Health-check results deleted:", result.rowcount)

        result = db.execute(
            delete(HealthCheckConfig).where(
                HealthCheckConfig.id == CONFIG_ID,
                HealthCheckConfig.service_id == SERVICE_ID,
            )
        )
        print("Health-check configurations deleted:", result.rowcount)

        result = db.execute(
            delete(Service).where(
                Service.id == SERVICE_ID,
                Service.owner_id == USER_ID,
            )
        )
        print("Services deleted:", result.rowcount)

        result = db.execute(
            delete(User).where(User.id == USER_ID)
        )
        print("Temporary users deleted:", result.rowcount)

        db.commit()
        print("CLOUDOPS E2E SMOKE TEST CLEANUP SUCCESSFUL.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
