
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudops.models.service import Service


def get_service_by_slug(db: Session, slug: str) -> Service | None:
    statement = select(Service).where(Service.slug == slug)

    return db.scalar(statement)


def get_service_by_id(db: Session, service_id: UUID) -> Service | None:
    statement = select(Service).where(Service.id == service_id)

    return db.scalar(statement)


def get_services(db: Session) -> list[Service]:
    statement = select(Service).order_by(Service.created_at.desc())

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
