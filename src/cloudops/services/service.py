
from uuid import UUID

from sqlalchemy.orm import Session

from cloudops.models.service import Service
from cloudops.repositories.audit import create_audit_log
from cloudops.repositories.service import (
    create_service,
    get_service_by_id,
    get_service_by_slug,
    get_services,
)
from cloudops.schemas.service import ServiceCreate


class ServiceSlugAlreadyExistsError(Exception):
    """Raised when a service slug is already registered."""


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


def list_services(db: Session) -> list[Service]:
    return get_services(db)
