import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from cloudops.models.health_check_config import HealthCheckConfig
from cloudops.models.service import Service

logger = logging.getLogger(__name__)

LEASE_GRACE_SECONDS = 30


def dispatch_due_health_checks(
    db: Session,
    enqueue_task: Callable[[str, str], Any],
    batch_size: int = 100,
    now: datetime | None = None,
) -> dict[str, int]:
    current_time = now or datetime.now(UTC)

    if current_time.tzinfo is None:
        raise ValueError("now must be timezone-aware")

    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")

    statement = (
        select(HealthCheckConfig)
        .join(Service, Service.id == HealthCheckConfig.service_id)
        .where(
            HealthCheckConfig.is_enabled.is_(True),
            Service.is_active.is_(True),
            HealthCheckConfig.next_execution_at <= current_time,
            or_(
                HealthCheckConfig.execution_lease_token.is_(None),
                HealthCheckConfig.execution_lease_until <= current_time,
            ),
        )
        .order_by(
            HealthCheckConfig.next_execution_at,
            HealthCheckConfig.id,
        )
        .limit(batch_size)
        .with_for_update(
            of=HealthCheckConfig,
            skip_locked=True,
        )
    )

    configs = db.scalars(statement).all()

    if not configs:
        return {
            "claimed": 0,
            "dispatched": 0,
            "failed": 0,
        }

    reservations: list[tuple[UUID, UUID]] = []

    for config in configs:
        lease_token = uuid4()

        config.next_execution_at = current_time + timedelta(
            seconds=config.interval_seconds,
        )

        config.execution_lease_token = lease_token
        config.execution_lease_until = current_time + timedelta(
            seconds=config.timeout_seconds + LEASE_GRACE_SECONDS,
        )

        reservations.append((config.id, lease_token))

    # Commit claims before publishing tasks.
    db.commit()

    dispatched = 0
    failed = 0

    for config_id, lease_token in reservations:
        try:
            enqueue_task(
                str(config_id),
                str(lease_token),
            )
            dispatched += 1

        except Exception:
            failed += 1

            logger.exception(
                "Failed to dispatch health check %s",
                config_id,
            )

            try:
                db.execute(
                    update(HealthCheckConfig)
                    .where(
                        HealthCheckConfig.id == config_id,
                        HealthCheckConfig.execution_lease_token == lease_token,
                    )
                    .values(
                        next_execution_at=current_time,
                        execution_lease_token=None,
                        execution_lease_until=None,
                    )
                )
                db.commit()

            except Exception:
                db.rollback()

                logger.exception(
                    "Failed to restore health check %s after dispatch failure",
                    config_id,
                )

    return {
        "claimed": len(reservations),
        "dispatched": dispatched,
        "failed": failed,
    }
