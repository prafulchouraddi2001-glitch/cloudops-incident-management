
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudops.models.role import Role
from cloudops.models.service import Service
from cloudops.models.user_role import UserRole
from cloudops.repositories.audit import create_audit_log
from cloudops.repositories.service import (
    create_service,
    get_service_by_id,
    get_service_by_slug,
    get_services,
)
from cloudops.repositories.service import (
    deactivate_service as deactivate_service_record,
)
from cloudops.repositories.service import (
    reactivate_service as reactivate_service_record,
)
from cloudops.repositories.service import (
    update_service as update_service_record,
)
from cloudops.repositories.service_operator_assignment import get_assignment
from cloudops.schemas.service import ServiceCreate, ServiceUpdate


class ServiceSlugAlreadyExistsError(Exception):
    """Raised when a service slug is already registered."""


class ServiceNotFoundError(Exception):
    """Raised when the requested service does not exist."""


class ServiceUpdateForbiddenError(Exception):
    """Raised when a user cannot update the requested service."""


def register_service(
    db: Session,
    service_data: ServiceCreate,
    owner_id: UUID,
) -> Service:
    existing_service = get_service_by_slug(db, service_data.slug)

    if existing_service is not None:
        raise ServiceSlugAlreadyExistsError(
            f"A service with slug '{service_data.slug}' already exists."
        )

    service = create_service(
        db=db,
        name=service_data.name,
        slug=service_data.slug,
        description=service_data.description,
        base_url=str(service_data.base_url),
        owner_id=owner_id,
    )

    create_audit_log(
        db=db,
        actor_id=owner_id,
        action="SERVICE_CREATED",
        resource_type="SERVICE",
        resource_id=service.id,
        metadata={
            "name": service.name,
            "slug": service.slug,
        },
    )

    return service


def retrieve_service(db: Session, service_id: UUID) -> Service | None:
    return get_service_by_id(db, service_id)


def list_services(
    db: Session,
    limit: int = 100,
    offset: int = 0,
) -> list[Service]:
    return get_services(
        db,
        limit=limit,
        offset=offset,
    )


def update_service_configuration(
    db: Session,
    service_id: UUID,
    service_data: ServiceUpdate,
    actor_id: UUID,
) -> Service:
    service = get_service_by_id(db, service_id)

    if service is None:
        raise ServiceNotFoundError(
            f"Service '{service_id}' was not found."
        )

    role_statement = (
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == actor_id)
    )

    user_roles = set(db.scalars(role_statement).all())

    if "ADMIN" not in user_roles:
        if "OPERATOR" not in user_roles:
            raise ServiceUpdateForbiddenError(
                "The user does not have permission to update services."
            )

        assignment = get_assignment(
            db=db,
            service_id=service_id,
            operator_id=actor_id,
        )

        if assignment is None:
            raise ServiceUpdateForbiddenError(
                "The operator is not assigned to this service."
            )

    update_data = service_data.model_dump(exclude_unset=True)

    if "slug" in update_data and update_data["slug"] != service.slug:
        existing_service = get_service_by_slug(db, update_data["slug"])

        if existing_service is not None:
            raise ServiceSlugAlreadyExistsError(
                f"A service with slug '{update_data['slug']}' already exists."
            )

    previous_values = {
        field: getattr(service, field)
        for field in update_data
    }

    updated_values = {
        field: (
            str(value)
            if field == "base_url" and value is not None
            else value
        )
        for field, value in update_data.items()
    }

    updated_service = update_service_record(
        db=db,
        service=service,
        service_data=service_data,
    )

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="SERVICE_UPDATED",
        resource_type="SERVICE",
        resource_id=service_id,
        metadata={
            "before": previous_values,
            "after": updated_values,
        },
    )

    return updated_service

def deactivate_service(
    db: Session,
    service_id: UUID,
    actor_id: UUID,
) -> Service:
    service = get_service_by_id(db, service_id)

    if service is None:
        raise ServiceNotFoundError(
            f"Service '{service_id}' was not found."
        )

    if not service.is_active:
        return service

    previous_values = {
        "is_active": service.is_active,
    }

    deactivated_service = deactivate_service_record(
        db=db,
        service=service,
    )

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="SERVICE_DEACTIVATED",
        resource_type="SERVICE",
        resource_id=service_id,
        metadata={
            "before": previous_values,
            "after": {"is_active": False},
        },
    )

    return deactivated_service

def reactivate_service(
    db: Session,
    service_id: UUID,
    actor_id: UUID,
) -> Service:
    service = get_service_by_id(db, service_id)

    if service is None:
        raise ServiceNotFoundError(
            f"Service '{service_id}' was not found."
        )

    if service.is_active:
        return service

    previous_values = {
        "is_active": service.is_active,
    }

    reactivated_service = reactivate_service_record(
        db=db,
        service=service,
    )

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="SERVICE_REACTIVATED",
        resource_type="SERVICE",
        resource_id=service_id,
        metadata={
            "before": previous_values,
            "after": {"is_active": True},
        },
    )

    return reactivated_service