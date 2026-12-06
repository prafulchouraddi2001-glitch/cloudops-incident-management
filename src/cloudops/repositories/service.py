from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudops.models.service import Service
from cloudops.schemas.service import ServiceCreate


def get_service_by_slug(db: Session, slug: str) -> Service | None:
    statement = select(Service).where(Service.slug == slug)

    return db.scalar(statement)


def create_service(db: Session, service_data: ServiceCreate) -> Service:
    service = Service(**service_data.model_dump())

    db.add(service)
    db.flush()
    db.refresh(service)

    return service