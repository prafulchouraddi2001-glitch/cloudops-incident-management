
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudops.models.role import Role
from cloudops.models.service_operator_assignment import ServiceOperatorAssignment
from cloudops.models.user import User
from cloudops.models.user_role import UserRole
from cloudops.repositories.audit import create_audit_log
from cloudops.repositories.service import get_service_by_id
from cloudops.repositories.service_operator_assignment import (
    create_assignment,
    delete_assignment,
    get_assignment,
    get_service_assignments,
)


class ServiceNotFoundError(Exception):
    """Raised when the requested service does not exist."""


class OperatorNotFoundError(Exception):
    """Raised when the requested operator does not exist or is inactive."""


class UserIsNotOperatorError(Exception):
    """Raised when the requested user does not have the OPERATOR role."""


class AssignmentAlreadyExistsError(Exception):
    """Raised when the operator is already assigned to the service."""


class AssignmentNotFoundError(Exception):
    """Raised when the requested operator assignment does not exist."""


def assign_operator(
    db: Session,
    service_id: UUID,
    operator_id: UUID,
    assigned_by: UUID,
) -> ServiceOperatorAssignment:
    service = get_service_by_id(db, service_id)

    if service is None:
        raise ServiceNotFoundError("Service not found.")

    operator = db.get(User, operator_id)

    if operator is None or not operator.is_active:
        raise OperatorNotFoundError("Operator not found or inactive.")

    operator_role = db.scalar(
        select(Role.id).where(Role.name == "OPERATOR")
    )

    if operator_role is None:
        raise UserIsNotOperatorError("OPERATOR role is not configured.")

    role_assignment = db.get(
        UserRole,
        (operator_id, operator_role),
    )

    if role_assignment is None:
        raise UserIsNotOperatorError(
            "The selected user does not have the OPERATOR role."
        )

    existing_assignment = get_assignment(
        db,
        service_id,
        operator_id,
    )

    if existing_assignment is not None:
        raise AssignmentAlreadyExistsError(
            "This operator is already assigned to the service."
        )

    assignment = create_assignment(
        db=db,
        service_id=service_id,
        operator_id=operator_id,
        assigned_by=assigned_by,
    )

    create_audit_log(
        db=db,
        actor_id=assigned_by,
        action="SERVICE_OPERATOR_ASSIGNED",
        resource_type="SERVICE",
        resource_id=service_id,
        metadata={
            "operator_id": str(operator_id),
        },
    )

    return assignment


def remove_operator_assignment(
    db: Session,
    service_id: UUID,
    operator_id: UUID,
    removed_by: UUID,
) -> None:
    assignment = get_assignment(
        db,
        service_id,
        operator_id,
    )

    if assignment is None:
        raise AssignmentNotFoundError(
            "The operator is not assigned to this service."
        )

    delete_assignment(db, assignment)

    create_audit_log(
        db=db,
        actor_id=removed_by,
        action="SERVICE_OPERATOR_UNASSIGNED",
        resource_type="SERVICE",
        resource_id=service_id,
        metadata={
            "operator_id": str(operator_id),
        },
    )


def list_service_operators(
    db: Session,
    service_id: UUID,
) -> list[ServiceOperatorAssignment]:
    service = get_service_by_id(db, service_id)

    if service is None:
        raise ServiceNotFoundError("Service not found.")

    return get_service_assignments(db, service_id)
