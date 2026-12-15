
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from cloudops.models.alert import Alert

logger = logging.getLogger(__name__)


def dispatch_pending_alerts(
    db: Session,
    enqueue_task: Callable[[str], Any],
    batch_size: int = 100,
) -> dict[str, int]:
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")

    current_time = datetime.now(UTC)

    statement = (
        select(Alert)
        .where(
            Alert.processing_status == "PENDING",
            Alert.resolved_at.is_(None),
            or_(
                Alert.next_retry_at.is_(None),
                Alert.next_retry_at <= current_time,
            ),
        )
        .order_by(
            Alert.next_retry_at,
            Alert.received_at,
            Alert.id,
        )
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    )

    alerts = list(db.scalars(statement).all())

    if not alerts:
        return {
            "claimed": 0,
            "dispatched": 0,
            "failed": 0,
        }

    dispatched = 0
    failed = 0

    try:
        # Keep row locks until publishing finishes. Workers that receive
        # these messages will wait for the transaction to release the rows.
        for alert in alerts:
            try:
                enqueue_task(str(alert.id))
                dispatched += 1

            except Exception:
                failed += 1

                logger.exception(
                    "Failed to dispatch alert %s",
                    alert.id,
                )

        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "claimed": len(alerts),
        "dispatched": dispatched,
        "failed": failed,
    }
