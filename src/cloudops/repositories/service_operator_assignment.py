
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudops.models.service_operator_assignment import ServiceOperatorAssignment


def get_assignment(
    db: Session,
    service_id: UUID,
    operator_id: UUID,
) -> ServiceOperatorAssignment | None:
    return db.get(
        ServiceOperatorAssignment,
        (service_id, operator_id),
    )


def get_service_assignments(
    db: Session,
    service_id: UUID,
) -> list[ServiceOperatorAssignment]:
    statement = (
        select(ServiceOperatorAssignment)
        .where(ServiceOperatorAssignment.service_id == service_id)
        .order_by(ServiceOperatorAssignment.created_at.asc())
    )

    return list(db.scalars(statement).all())


def get_operator_assignments(
    db: Session,
    operator_id: UUID,
) -> list[ServiceOperatorAssignment]:
    statement = (
        select(ServiceOperatorAssignment)
        .where(ServiceOperatorAssignment.operator_id == operator_id)
        .order_by(ServiceOperatorAssignment.created_at.asc())
    )

    return list(db.scalars(statement).all())


def create_assignment(
    db: Session,
    service_id: UUID,
    operator_id: UUID,
    assigned_by: UUID,
) -> ServiceOperatorAssignment:
    assignment = ServiceOperatorAssignment(
        service_id=service_id,
        operator_id=operator_id,
        assigned_by=assigned_by,
    )

    db.add(assignment)
    db.flush()
    db.refresh(assignment)

    return assignment


def delete_assignment(
    db: Session,
    assignment: ServiceOperatorAssignment,
) -> None:
    db.delete(assignment)
    db.flush()
