from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudops.models.role import Role
from cloudops.models.service import Service
from cloudops.models.user_role import UserRole
from cloudops.repositories.audit import create_audit_log
from cloudops.repositories.health_check import (
    create_health_check_config as create_config_record,
)
from cloudops.repositories.health_check import (
    delete_health_check_config as delete_config_record,
)
from cloudops.repositories.health_check import (
    get_health_check_config_by_id,
    get_health_check_configs,
    get_health_check_results,
    get_health_check_summary,
)
from cloudops.repositories.health_check import (
    update_health_check_config as update_config_record,
)
from cloudops.repositories.service import get_service_by_id
from cloudops.repositories.service_operator_assignment import get_assignment
from cloudops.schemas.health_check import (
    HealthCheckConfigCreate,
    HealthCheckConfigUpdate,
)


class HealthCheckServiceNotFoundError(Exception):
    """Raised when the requested service does not exist."""


class HealthCheckServiceInactiveError(Exception):
    """Raised when health-check configuration targets an inactive service."""


class HealthCheckPermissionError(Exception):
    """Raised when a user cannot configure health checks for a service."""


class HealthCheckConfigNotFoundError(Exception):
    """Raised when the requested health-check configuration does not exist."""


class HealthCheckConfigAlreadyExistsError(Exception):
    """Raised when a health-check name already exists for the service."""


def _get_service(
    db: Session,
    service_id: UUID,
) -> Service:
    service = get_service_by_id(db, service_id)

    if service is None:
        raise HealthCheckServiceNotFoundError(f"Service '{service_id}' was not found.")

    return service


def _ensure_configuration_permission(
    db: Session,
    service_id: UUID,
    actor_id: UUID,
) -> None:
    role_statement = (
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == actor_id)
    )

    user_roles = set(db.scalars(role_statement).all())

    if "ADMIN" in user_roles:
        return

    if "OPERATOR" not in user_roles:
        raise HealthCheckPermissionError(
            "The user does not have permission to configure health checks."
        )

    assignment = get_assignment(
        db=db,
        service_id=service_id,
        operator_id=actor_id,
    )

    if assignment is None:
        raise HealthCheckPermissionError("The operator is not assigned to this service.")


def _ensure_read_permission(
    db: Session,
    service_id: UUID,
    actor_id: UUID,
) -> None:
    role_statement = (
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == actor_id)
    )

    user_roles = set(db.scalars(role_statement).all())

    if "ADMIN" in user_roles:
        return

    if "OPERATOR" in user_roles:
        assignment = get_assignment(
            db=db,
            service_id=service_id,
            operator_id=actor_id,
        )

        if assignment is not None:
            return

        raise HealthCheckPermissionError(
            "The user does not have permission to read health checks for this service."
        )

    if "VIEWER" in user_roles:
        return

    raise HealthCheckPermissionError(
        "The user does not have permission to read health checks for this service."
    )


def _ensure_active_service(service: Service) -> None:
    if not service.is_active:
        raise HealthCheckServiceInactiveError(
            "Health-check configurations cannot be changed for an inactive service."
        )


def _ensure_unique_name(
    db: Session,
    service_id: UUID,
    name: str,
    exclude_config_id: UUID | None = None,
) -> None:
    configs = get_health_check_configs(db, service_id)

    for config in configs:
        if config.name == name and config.id != exclude_config_id:
            raise HealthCheckConfigAlreadyExistsError(
                f"A health check named '{name}' already exists for this service."
            )


def create_health_check(
    db: Session,
    service_id: UUID,
    config_data: HealthCheckConfigCreate,
    actor_id: UUID,
):
    service = _get_service(db, service_id)
    _ensure_active_service(service)
    _ensure_configuration_permission(db, service_id, actor_id)

    _ensure_unique_name(
        db=db,
        service_id=service_id,
        name=config_data.name,
    )

    config = create_config_record(
        db=db,
        service_id=service_id,
        config_data=config_data,
    )

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="HEALTH_CHECK_CONFIG_CREATED",
        resource_type="HEALTH_CHECK_CONFIG",
        resource_id=config.id,
        metadata={
            "service_id": str(service_id),
            "name": config.name,
            "endpoint_path": config.endpoint_path,
            "http_method": config.http_method,
            "interval_seconds": config.interval_seconds,
            "timeout_seconds": config.timeout_seconds,
        },
    )

    return config


def list_health_checks(
    db: Session,
    service_id: UUID,
    actor_id: UUID,
):
    _get_service(db, service_id)
    _ensure_read_permission(db, service_id, actor_id)

    return get_health_check_configs(db, service_id)


def retrieve_health_check(
    db: Session,
    service_id: UUID,
    config_id: UUID,
    actor_id: UUID,
):
    _get_service(db, service_id)
    _ensure_read_permission(db, service_id, actor_id)

    config = get_health_check_config_by_id(
        db=db,
        config_id=config_id,
        service_id=service_id,
    )

    if config is None:
        raise HealthCheckConfigNotFoundError(
            f"Health-check configuration '{config_id}' was not found."
        )

    return config


def update_health_check(
    db: Session,
    service_id: UUID,
    config_id: UUID,
    config_data: HealthCheckConfigUpdate,
    actor_id: UUID,
):
    service = _get_service(db, service_id)
    _ensure_active_service(service)
    _ensure_configuration_permission(db, service_id, actor_id)

    config = retrieve_health_check(
        db,
        service_id,
        config_id,
        actor_id,
    )

    update_data = config_data.model_dump(exclude_unset=True)

    new_interval = update_data.get(
        "interval_seconds",
        config.interval_seconds,
    )
    new_timeout = update_data.get(
        "timeout_seconds",
        config.timeout_seconds,
    )

    if new_timeout > new_interval:
        raise ValueError("timeout_seconds cannot exceed interval_seconds.")

    if "name" in update_data:
        _ensure_unique_name(
            db=db,
            service_id=service_id,
            name=update_data["name"],
            exclude_config_id=config_id,
        )

    previous_values = {field: getattr(config, field) for field in update_data}

    updated_values = dict(update_data)

    updated_config = update_config_record(
        db=db,
        config=config,
        config_data=config_data,
    )

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="HEALTH_CHECK_CONFIG_UPDATED",
        resource_type="HEALTH_CHECK_CONFIG",
        resource_id=config_id,
        metadata={
            "service_id": str(service_id),
            "before": previous_values,
            "after": updated_values,
        },
    )

    return updated_config


def delete_health_check(
    db: Session,
    service_id: UUID,
    config_id: UUID,
    actor_id: UUID,
) -> None:
    service = _get_service(db, service_id)
    _ensure_active_service(service)
    _ensure_configuration_permission(db, service_id, actor_id)

    config = retrieve_health_check(
        db,
        service_id,
        config_id,
        actor_id,
    )

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="HEALTH_CHECK_CONFIG_DELETED",
        resource_type="HEALTH_CHECK_CONFIG",
        resource_id=config_id,
        metadata={
            "service_id": str(service_id),
            "name": config.name,
            "endpoint_path": config.endpoint_path,
        },
    )

    delete_config_record(db, config)


def list_health_check_results(
    db: Session,
    service_id: UUID,
    actor_id: UUID,
    config_id: UUID | None = None,
    limit: int = 100,
    offset: int = 0,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
):
    _get_service(db, service_id)
    _ensure_read_permission(db, service_id, actor_id)

    if config_id is not None:
        retrieve_health_check(db, service_id, config_id, actor_id)

    if start_date is not None and end_date is not None:
        if start_date > end_date:
            raise ValueError("start_date must not be later than end_date.")

    return get_health_check_results(
        db=db,
        service_id=service_id,
        config_id=config_id,
        limit=limit,
        offset=offset,
        start_date=start_date,
        end_date=end_date,
    )


def get_service_health_summary(
    db: Session,
    service_id: UUID,
    actor_id: UUID,
) -> dict:
    _get_service(db, service_id)
    _ensure_read_permission(db, service_id, actor_id)

    return get_health_check_summary(
        db=db,
        service_id=service_id,
    )
