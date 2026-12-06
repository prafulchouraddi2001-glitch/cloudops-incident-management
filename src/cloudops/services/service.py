from sqlalchemy.orm import Session

from cloudops.models.service import Service
from cloudops.repositories.service import create_service, get_service_by_slug
from cloudops.schemas.service import ServiceCreate


class ServiceSlugAlreadyExistsError(Exception):
    """Raised when a service slug is already registered."""


def register_service(db: Session, service_data: ServiceCreate) -> Service:
    existing_service = get_service_by_slug(db, service_data.slug)

    if existing_service is not None:
        raise ServiceSlugAlreadyExistsError(
            f"A service with slug '{service_data.slug}' already exists."
        )

    return create_service(db, service_data)