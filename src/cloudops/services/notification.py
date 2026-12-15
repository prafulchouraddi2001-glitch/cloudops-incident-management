import logging

from sqlalchemy.orm import Session

from cloudops.models.incident import Incident
from cloudops.models.incident_event import IncidentEvent
from cloudops.repositories.notification import (
    create_notification_delivery,
    get_notification_recipients,
)

logger = logging.getLogger(__name__)

NOTIFIABLE_INCIDENT_EVENTS = frozenset(
    {
        "INCIDENT_CREATED",
        "INCIDENT_ACKNOWLEDGED",
        "INCIDENT_INVESTIGATION_STARTED",
        "INCIDENT_ASSIGNED",
        "INCIDENT_RESOLVED",
        "INCIDENT_CLOSED",
    }
)

NOTIFICATION_CHANNEL = "EMAIL"


def create_incident_event_notifications(
    db: Session,
    incident: Incident,
    event: IncidentEvent,
) -> int:
    if event.event_type not in NOTIFIABLE_INCIDENT_EVENTS:
        return 0

    # Persist the incident event before opening the savepoint.
    # A notification failure must not roll back the incident event.
    db.flush()

    try:
        with db.begin_nested():
            recipients = get_notification_recipients(
                db=db,
                service_id=incident.service_id,
            )

            created_count = 0

            for recipient in recipients:
                delivery = create_notification_delivery(
                    db=db,
                    incident_id=incident.id,
                    incident_event_id=event.id,
                    channel=NOTIFICATION_CHANNEL,
                    recipient=recipient,
                )

                if delivery is not None:
                    created_count += 1

            db.flush()

        return created_count

    except Exception:
        logger.exception(
            "Failed to create notifications for incident event %s",
            event.id,
        )
        return 0
