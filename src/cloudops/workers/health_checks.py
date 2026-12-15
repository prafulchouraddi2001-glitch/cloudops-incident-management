from uuid import UUID

from cloudops.core.database import get_session_factory
from cloudops.services.health_check_executor import (
    HealthCheckExecutionNotFoundError,
    HealthCheckExecutionSkippedError,
    execute_health_check,
)
from cloudops.workers.celery_app import celery_app


@celery_app.task(
    name="cloudops.health_checks.execute",
)
def execute_health_check_task(
    config_id: str,
    lease_token: str,
) -> dict:
    db = get_session_factory()()

    try:
        result = execute_health_check(
            db=db,
            config_id=UUID(config_id),
            lease_token=UUID(lease_token),
        )

        db.commit()

        return {
            "execution": "COMPLETED",
            "result_id": str(result.id),
            "config_id": str(result.config_id),
            "service_id": str(result.service_id),
            "status": result.status,
            "response_time_ms": result.response_time_ms,
            "http_status_code": result.http_status_code,
        }

    except (
        HealthCheckExecutionNotFoundError,
        HealthCheckExecutionSkippedError,
    ) as exc:
        db.rollback()

        return {
            "execution": "SKIPPED",
            "config_id": config_id,
            "reason": str(exc),
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()
