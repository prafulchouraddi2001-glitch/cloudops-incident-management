
from uuid import UUID

from sqlalchemy import delete

from cloudops.core.database import get_session_factory
from cloudops.models.alert import Alert
from cloudops.models.incident import Incident
from cloudops.models.incident_event import IncidentEvent
from cloudops.models.service import Service
from cloudops.models.user import User

USER_ID = UUID("c1380d99-537f-4e78-83be-1fc1af8d0d88")
SERVICE_ID = UUID("ea5109f7-a1d6-4f1f-9d84-73aae9ccc156")
ALERT_ID = UUID("31474703-b7b7-46de-8b14-9be17551bfe5")
INCIDENT_ID = UUID("6d1d54ad-b8c0-4c50-9926-a400d7af6143")


def main():
    db = get_session_factory()()

    try:
        event_result = db.execute(
            delete(IncidentEvent).where(
                IncidentEvent.incident_id == INCIDENT_ID
            )
        )

        alert_result = db.execute(
            delete(Alert).where(Alert.id == ALERT_ID)
        )

        incident_result = db.execute(
            delete(Incident).where(Incident.id == INCIDENT_ID)
        )

        service_result = db.execute(
            delete(Service).where(Service.id == SERVICE_ID)
        )

        user_result = db.execute(
            delete(User).where(User.id == USER_ID)
        )

        counts = {
            "incident_events": event_result.rowcount,
            "alerts": alert_result.rowcount,
            "incidents": incident_result.rowcount,
            "services": service_result.rowcount,
            "users": user_result.rowcount,
        }

        db.commit()

        print("RECOVERY TEST CLEANUP COMPLETED")
        for table, count in counts.items():
            print(f"{table}: {count} deleted")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
