
from sqlalchemy.orm import Session

from cloudops.core.config import get_settings
from cloudops.repositories.notification import (
    claim_pending_notification_deliveries,
    mark_notification_delivery_failed,
)


def dispatch_pending_notifications(
    db: Session,
    enqueue_task,
) -> dict[str, int]:
    settings = get_settings()

    deliveries = claim_pending_notification_deliveries(
        db=db,
        batch_size=settings.notification_batch_size,
        lease_seconds=settings.notification_lease_seconds,
        max_attempts=settings.notification_max_attempts,
    )

    claimed_deliveries = [
        (delivery.id, delivery.lock_token)
        for delivery in deliveries
    ]

    # Commit delivery leases and attempts before publishing tasks.
    db.commit()

    published = 0
    failed = 0

    for notification_id, lock_token in claimed_deliveries:
        if lock_token is None:
            raise RuntimeError(
                f"Notification {notification_id} has no lock token."
            )

        try:
            enqueue_task(
                str(notification_id),
                str(lock_token),
            )

        except Exception as exc:
            db.rollback()

            # Store only the exception type, never raw broker messages.
            safe_error = (
                f"Notification task publishing failed "
                f"({type(exc).__name__})."
            )

            updated = mark_notification_delivery_failed(
                db=db,
                notification_id=notification_id,
                lock_token=lock_token,
                error_message=safe_error,
                max_attempts=settings.notification_max_attempts,
                retry_delay_seconds=(
                    settings.notification_retry_delay_seconds
                ),
            )

            if not updated:
                db.rollback()
                raise RuntimeError(
                    f"Could not record publishing failure for "
                    f"notification {notification_id}; "
                    "the lease may no longer be owned."
                )

            db.commit()
            failed += 1

        else:
            published += 1

    return {
        "claimed": len(claimed_deliveries),
        "published": published,
        "failed": failed,
    }
