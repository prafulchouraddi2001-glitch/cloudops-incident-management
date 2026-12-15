
from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudops.core.database import get_engine
from cloudops.models.audit_log import AuditLog
from cloudops.models.role import Role
from cloudops.models.user import User
from cloudops.models.user_role import UserRole
from cloudops.repositories.service import create_service
from cloudops.services.service_operator_assignment import (
    assign_operator,
    remove_operator_assignment,
)


def main() -> None:
    engine = get_engine()

    with Session(engine) as db:
        transaction = db.begin()

        try:
            operator = db.scalar(
                select(User)
                .where(User.email == "cloudops-test@example.com")
            )

            operator_role = db.scalar(
                select(Role).where(Role.name == "OPERATOR")
            )

            if operator is None or operator_role is None:
                raise RuntimeError(
                    "Test user or OPERATOR role was not found."
                )

            db.add(
                UserRole(
                    user_id=operator.id,
                    role_id=operator_role.id,
                )
            )
            db.flush()

            service = create_service(
                db=db,
                name="Temporary Assignment Verification",
                slug="temporary-assignment-verification",
                description="Temporary database integration test",
                base_url="https://verification.example.com",
                owner_id=operator.id,
            )

            assignment = assign_operator(
                db=db,
                service_id=service.id,
                operator_id=operator.id,
                assigned_by=operator.id,
            )

            print(
                "Assignment created:",
                assignment.service_id == service.id
                and assignment.operator_id == operator.id,
            )

            assignment_audit = db.scalars(
                select(AuditLog).where(
                    AuditLog.resource_id == service.id,
                    AuditLog.action == "SERVICE_OPERATOR_ASSIGNED",
                )
            ).all()

            print("Assignment audit records:", len(assignment_audit))

            remove_operator_assignment(
                db=db,
                service_id=service.id,
                operator_id=operator.id,
                removed_by=operator.id,
            )

            remaining_assignment = db.get(
                type(assignment),
                (service.id, operator.id),
            )

            removal_audit = db.scalars(
                select(AuditLog).where(
                    AuditLog.resource_id == service.id,
                    AuditLog.action == "SERVICE_OPERATOR_UNASSIGNED",
                )
            ).all()

            print(
                "Assignment removed:",
                remaining_assignment is None,
            )
            print("Removal audit records:", len(removal_audit))

            if (
                len(assignment_audit) != 1
                or remaining_assignment is not None
                or len(removal_audit) != 1
            ):
                raise AssertionError(
                    "Database integration verification failed."
                )

            print("Integration verification: PASSED")

        finally:
            transaction.rollback()

    print("Transaction rolled back; no test data committed.")


if __name__ == "__main__":
    main()
