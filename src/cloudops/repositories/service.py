from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudops.models.service import Service
from cloudops.schemas.service import ServiceUpdate


def get_service_by_slug(db: Session, slug: str) -> Service | None:
    statement = select(Service).where(Service.slug == slug)

    return db.scalar(statement)


def get_service_by_id(db: Session, service_id: UUID) -> Service | None:
    statement = select(Service).where(Service.id == service_id)

    return db.scalar(statement)


def get_services(
    db: Session,
    limit: int = 100,
    offset: int = 0,
) -> list[Service]:
    statement = (
        select(Service)
        .order_by(
            Service.created_at.desc(),
            Service.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    return list(db.scalars(statement).all())


def create_service(
    db: Session,
    name: str,
    slug: str,
    description: str | None,
    base_url: str,
    owner_id: UUID,
) -> Service:
    service = Service(
        name=name,
        slug=slug,
        description=description,
        base_url=base_url,
        owner_id=owner_id,
    )

    db.add(service)
    db.flush()
    db.refresh(service)

    return service


def update_service(
    db: Session,
    service: Service,
    service_data: ServiceUpdate,
) -> Service:
    update_data = service_data.model_dump(exclude_unset=True)

    if "base_url" in update_data and update_data["base_url"] is not None:
        update_data["base_url"] = str(update_data["base_url"])

    for field, value in update_data.items():
        setattr(service, field, value)

    db.flush()
    db.refresh(service)

    return service


def deactivate_service(
    db: Session,
    service: Service,
) -> Service:
    service.is_active = False

    db.flush()
    db.refresh(service)

    return service


def reactivate_service(
    db: Session,
    service: Service,
) -> Service:
    service.is_active = True

    db.flush()
    db.refresh(service)

    return service
