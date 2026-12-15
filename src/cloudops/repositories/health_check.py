from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cloudops.models.health_check_config import HealthCheckConfig
from cloudops.models.health_check_result import HealthCheckResult
from cloudops.schemas.health_check import (
    HealthCheckConfigCreate,
    HealthCheckConfigUpdate,
)


def get_health_check_config_by_id(
    db: Session,
    config_id: UUID,
    service_id: UUID,
) -> HealthCheckConfig | None:
    statement = select(HealthCheckConfig).where(
        HealthCheckConfig.id == config_id,
        HealthCheckConfig.service_id == service_id,
    )
    return db.scalar(statement)


def get_health_check_configs(
    db: Session,
    service_id: UUID,
) -> list[HealthCheckConfig]:
    statement = (
        select(HealthCheckConfig)
        .where(HealthCheckConfig.service_id == service_id)
        .order_by(HealthCheckConfig.created_at.desc())
    )
    return list(db.scalars(statement).all())


def create_health_check_config(
    db: Session,
    service_id: UUID,
    config_data: HealthCheckConfigCreate,
) -> HealthCheckConfig:
    config = HealthCheckConfig(
        service_id=service_id,
        **config_data.model_dump(),
    )
    db.add(config)
    db.flush()
    db.refresh(config)
    return config


def update_health_check_config(
    db: Session,
    config: HealthCheckConfig,
    config_data: HealthCheckConfigUpdate,
) -> HealthCheckConfig:
    update_data = config_data.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(config, field, value)

    db.flush()
    db.refresh(config)
    return config


def delete_health_check_config(
    db: Session,
    config: HealthCheckConfig,
) -> None:
    db.delete(config)
    db.flush()


def create_health_check_result(
    db: Session,
    config_id: UUID,
    service_id: UUID,
    status: str,
    response_time_ms: int | None = None,
    http_status_code: int | None = None,
    error_message: str | None = None,
) -> HealthCheckResult:
    result = HealthCheckResult(
        config_id=config_id,
        service_id=service_id,
        status=status,
        response_time_ms=response_time_ms,
        http_status_code=http_status_code,
        error_message=error_message,
    )
    db.add(result)
    db.flush()
    db.refresh(result)
    return result


def get_health_check_results(
    db: Session,
    service_id: UUID,
    config_id: UUID | None = None,
    limit: int = 100,
    offset: int = 0,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
) -> list[HealthCheckResult]:
    statement = select(HealthCheckResult).where(
        HealthCheckResult.service_id == service_id,
    )

    if config_id is not None:
        statement = statement.where(
            HealthCheckResult.config_id == config_id,
        )

    if start_date is not None:
        statement = statement.where(
            HealthCheckResult.checked_at >= start_date,
        )

    if end_date is not None:
        statement = statement.where(
            HealthCheckResult.checked_at <= end_date,
        )

    statement = (
        statement
        .order_by(
            HealthCheckResult.checked_at.desc(),
            HealthCheckResult.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    return list(db.scalars(statement).all())

def get_health_check_summary(
    db: Session,
    service_id: UUID,
) -> dict:
    statement = select(
        func.count(HealthCheckResult.id).label("total_checks"),
        func.count()
        .filter(HealthCheckResult.status == "SUCCESS")
        .label("successful_checks"),
        func.count()
        .filter(HealthCheckResult.status == "FAILURE")
        .label("failed_checks"),
        func.count()
        .filter(HealthCheckResult.status == "TIMEOUT")
        .label("timed_out_checks"),
        func.avg(HealthCheckResult.response_time_ms).label(
            "average_response_time_ms"
        ),
    ).where(
        HealthCheckResult.service_id == service_id,
    )

    summary = db.execute(statement).one()

    latest_statement = (
        select(
            HealthCheckResult.status,
            HealthCheckResult.checked_at,
        )
        .where(HealthCheckResult.service_id == service_id)
        .order_by(
                HealthCheckResult.checked_at.desc(),
                HealthCheckResult.id.desc(),
            )
        .limit(1)
    )

    latest_result = db.execute(latest_statement).first()

    total_checks = summary.total_checks
    successful_checks = summary.successful_checks

    return {
        "service_id": service_id,
        "latest_status": latest_result.status if latest_result else None,
        "total_checks": total_checks,
        "successful_checks": successful_checks,
        "failed_checks": summary.failed_checks,
        "timed_out_checks": summary.timed_out_checks,
        "success_rate_percent": (
            round(successful_checks / total_checks * 100, 2)
            if total_checks
            else 0.0
        ),
        "average_response_time_ms": (
            float(summary.average_response_time_ms)
            if summary.average_response_time_ms is not None
            else None
        ),
        "last_checked_at": (
            latest_result.checked_at if latest_result else None
        ),
    }