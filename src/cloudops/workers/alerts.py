
import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudops.core.database import get_session_factory
from cloudops.models.alert import Alert
from cloudops.repositories.outbox import create_alert_dispatch_event
from cloudops.services.alert_processor import (
    AlertNotFoundError,
    AlertPermanentProcessingError,
    AlertProcessingSkippedError,
    process_alert,
)
from cloudops.workers.celery_app import celery_app
from cloudops.workers.observability import log_task_outcome_failure

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
BASE_RETRY_DELAY_SECONDS = 10

def _get_safe_processing_error(exc: Exception) -> str:
    if isinstance(exc, AlertPermanentProcessingError):
        return str(exc)

    return (
        f"Unexpected alert processing error ({type(exc).__name__})."
    )

def _record_processing_failure(
    db: Session,
    alert_id: UUID,
    error_message: str,
    permanent: bool = False,
) -> dict:
    statement = (
        select(Alert)
        .where(Alert.id == alert_id)
        .with_for_update()
    )

    alert = db.scalar(statement)

    if alert is None:
        db.rollback()
        return {
            "execution": "SKIPPED",
            "alert_id": str(alert_id),
            "reason": "Alert no longer exists.",
        }

    if alert.resolved_at is not None or alert.processing_status != "PENDING":
        db.rollback()
        return {
            "execution": "SKIPPED",
            "alert_id": str(alert_id),
            "reason": "Alert is no longer eligible for processing.",
        }

    now = datetime.now(UTC)

    alert.last_error = error_message
    alert.next_retry_at = None

    if permanent:
        alert.processing_status = "FAILED"
        alert.processed_at = now

        execution = "FAILED"

    else:
        alert.retry_count += 1

        if alert.retry_count >= MAX_ATTEMPTS:
            alert.processing_status = "FAILED"
            alert.processed_at = now

            execution = "FAILED"

        else:
            delay_seconds = BASE_RETRY_DELAY_SECONDS * (
                2 ** (alert.retry_count - 1)
            )

            alert.next_retry_at = now + timedelta(
                seconds=delay_seconds
            )

            create_alert_dispatch_event(
                db=db,
                alert_id=alert.id,
                attempt_number=alert.retry_count,
                available_at=alert.next_retry_at,
            )

            execution = "RETRY_SCHEDULED"

    db.commit()

    if execution == "FAILED":
        log_task_outcome_failure(
            task_name="cloudops.alerts.process",
            entity_id=str(alert_id),
            attempt_count=alert.retry_count,
        )

    logger.warning(
        "Alert %s processing outcome: %s; retry_count=%s; error=%s",
        alert_id,
        execution,
        alert.retry_count,
        "[REDACTED]" if error_message else None,
    )

    return {
        "execution": execution,
        "alert_id": str(alert_id),
        "retry_count": alert.retry_count,
        "next_retry_at": (
            alert.next_retry_at.isoformat()
            if alert.next_retry_at is not None
            else None
        ),
        "processing_status": alert.processing_status,
        "reason": error_message,
    }


@celery_app.task(name="cloudops.alerts.process")
def process_alert_task(alert_id: str) -> dict:
    try:
        parsed_alert_id = UUID(alert_id)
    except ValueError:
        return {
            "execution": "INVALID",
            "alert_id": alert_id,
            "reason": "Invalid alert UUID.",
        }

    db = get_session_factory()()

    try:
        alert = process_alert(
            db=db,
            alert_id=parsed_alert_id,
        )

        db.commit()

        return {
            "execution": "COMPLETED",
            "alert_id": str(alert.id),
            "incident_id": str(alert.incident_id),
            "processing_status": alert.processing_status,
        }

    except (
        AlertNotFoundError,
        AlertProcessingSkippedError,
    ) as exc:
        db.rollback()

        return {
            "execution": "SKIPPED",
            "alert_id": alert_id,
            "reason": str(exc),
        }

    except AlertPermanentProcessingError as exc:
        db.rollback()

        return _record_processing_failure(
            db=db,
            alert_id=parsed_alert_id,
            error_message=_get_safe_processing_error(exc),
            permanent=True,
        )

    except Exception as exc:
        db.rollback()

        logger.error(
            "Unexpected alert processing failure for alert %s "
            "(error_type=%s)",
            alert_id,
            type(exc).__name__,
        )

        try:
            return _record_processing_failure(
                db=db,
                alert_id=parsed_alert_id,
                error_message=_get_safe_processing_error(exc),
            )
        except Exception:
            db.rollback()
            raise

    finally:
        db.close()
