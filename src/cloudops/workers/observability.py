import logging
from datetime import UTC, datetime

from celery.signals import task_failure

logger = logging.getLogger(__name__)


@task_failure.connect(weak=False)
def log_task_failure(
    sender=None,
    task_id=None,
    exception=None,
    traceback=None,
    einfo=None,
    **kwargs,
) -> None:
    """Record unexpected Celery task failures as structured logs."""
    task_name = getattr(sender, "name", "unknown")

    logger.error(
        "Background task failed",
        extra={
            "event": "background_task_failed",
            "task_name": task_name,
            "task_id": task_id,
            "exception_type": (
                type(exception).__name__
                if exception is not None
                else "Unknown"
            ),
            "error_message": (
                str(exception)
                if exception is not None
                else "Unknown task failure"
            ),
            "timestamp": datetime.now(UTC).isoformat(),
        },
    )

def log_task_outcome_failure(
    task_name: str,
    entity_id: str,
    attempt_count: int,
) -> None:
    """Record a background task that completed with a permanent failure."""
    logger.error(
        "Background task reached a permanent failure",
        extra={
            "event": "background_task_business_failure",
            "task_name": task_name,
            "entity_id": entity_id,
            "outcome": "FAILED",
            "attempt_count": attempt_count,
            "timestamp": datetime.now(UTC).isoformat(),
        },
    )