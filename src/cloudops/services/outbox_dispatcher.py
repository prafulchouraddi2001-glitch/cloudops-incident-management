
from uuid import UUID

from sqlalchemy.orm import Session

from cloudops.repositories.outbox import (
    claim_pending_outbox_events,
    mark_outbox_event_failed,
    mark_outbox_event_published,
)


def dispatch_outbox_events(
    db: Session,
    enqueue_task,
    batch_size: int = 100,
    lease_seconds: int = 60,
) -> dict[str, int]:
    events = claim_pending_outbox_events(
        db=db,
        batch_size=batch_size,
        lease_seconds=lease_seconds,
    )

    claimed_events = [
        (
            event.id,
            event.locked_until,
            event.payload,
        )
        for event in events
    ]

    # Commit leases before publishing to the broker.
    db.commit()

    published = 0
    failed = 0

    for event_id, lease_until, payload in claimed_events:
        if lease_until is None:
            raise RuntimeError(
                f"Outbox event {event_id} has no lease expiry."
            )

        try:
            if not isinstance(payload, dict):
                raise ValueError("Outbox event payload must be an object.")

            alert_id = payload.get("alert_id")

            if not isinstance(alert_id, str):
                raise ValueError(
                    "Outbox event payload must contain a string alert_id."
                )

            # Validate the alert identifier before publishing.
            alert_id = str(UUID(alert_id))

            enqueue_task(alert_id)

        except Exception as exc:
            db.rollback()

            updated = mark_outbox_event_failed(
                db=db,
                event_id=event_id,
                lease_until=lease_until,
                error_message=str(exc),
            )

            if not updated:
                db.rollback()
                raise RuntimeError(
                    f"Could not record failure for outbox event {event_id}; "
                    "the lease may no longer be owned."
                )

            db.commit()
            failed += 1

        else:
            updated = mark_outbox_event_published(
                db=db,
                event_id=event_id,
                lease_until=lease_until,
            )

            if not updated:
                db.rollback()
                raise RuntimeError(
                    f"Could not mark outbox event {event_id} as published; "
                    "the lease may no longer be owned."
                )

            db.commit()
            published += 1

    return {
        "claimed": len(claimed_events),
        "published": published,
        "failed": failed,
    }
