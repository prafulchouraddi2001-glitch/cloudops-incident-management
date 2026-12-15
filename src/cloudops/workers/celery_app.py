
from celery import Celery

import cloudops.workers.observability  # noqa: F401
from cloudops.core.config import get_settings
from cloudops.core.logging import configure_logging

settings = get_settings()

configure_logging(settings.log_level)

celery_app = Celery(
    "cloudops",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "cloudops.workers.health_checks",
        "cloudops.workers.dispatcher",
        "cloudops.workers.alerts",
        "cloudops.workers.notifications",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    worker_hijack_root_logger=False,

    # Reliability and worker recovery
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_acks_on_failure_or_timeout=True,
    worker_prefetch_multiplier=1,

    beat_schedule={
        "dispatch-due-health-checks": {
            "task": "cloudops.health_checks.dispatch_due",
            "schedule": 10.0,
        },
        "dispatch-pending-alerts": {
            "task": "cloudops.alerts.dispatch_pending",
            "schedule": 10.0,
        },
        "dispatch-pending-notifications": {
            "task": "cloudops.notifications.dispatch_pending",
            "schedule": 10.0,
        },
    },
)
