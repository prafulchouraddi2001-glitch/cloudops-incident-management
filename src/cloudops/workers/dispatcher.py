from cloudops.core.database import get_session_factory
from cloudops.services.health_check_scheduler import (
    dispatch_due_health_checks,
)
from cloudops.services.notification_dispatcher import (
    dispatch_pending_notifications,
)
from cloudops.services.outbox_dispatcher import dispatch_outbox_events
from cloudops.workers.alerts import process_alert_task
from cloudops.workers.celery_app import celery_app
from cloudops.workers.health_checks import execute_health_check_task
from cloudops.workers.notifications import process_notification_task


@celery_app.task(name="cloudops.health_checks.dispatch_due")
def dispatch_due_health_checks_task() -> dict[str, int]:
    db = get_session_factory()()

    try:
        return dispatch_due_health_checks(
            db=db,
            enqueue_task=execute_health_check_task.delay,
        )
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@celery_app.task(name="cloudops.alerts.dispatch_pending")
def dispatch_pending_alerts_task() -> dict[str, int]:
    db = get_session_factory()()

    try:
        return dispatch_outbox_events(
            db=db,
            enqueue_task=process_alert_task.delay,
        )
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@celery_app.task(name="cloudops.notifications.dispatch_pending")
def dispatch_pending_notifications_task() -> dict[str, int]:
    db = get_session_factory()()

    try:
        return dispatch_pending_notifications(
            db=db,
            enqueue_task=process_notification_task.delay,
        )
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
