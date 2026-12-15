
from uuid import UUID

from sqlalchemy import delete

from cloudops.core.database import get_session_factory
from cloudops.models.alert import Alert
from cloudops.models.incident import Incident
from cloudops.models.incident_event import IncidentEvent
from cloudops.models.service import Service
from cloudops.models.user import User


USER_ID = UUID("7d18cf2a-bb38-469e-8b0f-48f06fef4bb0")
SERVICE_ID = UUID("a1cd64a9-46d7-47f0-b800-2b945e8012cb")
ALERT_ID = UUID("c5625504-7b6a-4283-b9e0-5c465ccfb007")
INCIDENT_ID = UUID("b2a97141-2436-4a7b-8082-8aa61cae2b97")


def main():
    db = get_session_factory()()

    try:
        counts = {}

        result = db.execute(
            delete(IncidentEvent).where(
                IncidentEvent.incident_id == INCIDENT_ID
            )
        )
        counts["incident_events"] = result.rowcount

        result = db.execute(
            delete(Alert).where(Alert.id == ALERT_ID)
        )
        counts["alerts"] = result.rowcount

        result = db.execute(
            delete(Incident).where(Incident.id == INCIDENT_ID)
        )
        counts["incidents"] = result.rowcount

        result = db.execute(
            delete(Service).where(Service.id == SERVICE_ID)
        )
        counts["services"] = result.rowcount

        result = db.execute(
            delete(User).where(User.id == USER_ID)
        )
        counts["users"] = result.rowcount

        db.commit()

        print("LIVE TRANSIENT RECOVERY CLEANUP COMPLETED")

        for table, count in counts.items():
            print(f"{table}: {count} deleted")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
