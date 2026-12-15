
from sqlalchemy import select
from sqlalchemy.orm import Session

from cloudops.core.database import get_engine
from cloudops.models.audit_log import AuditLog
from cloudops.models.role import Role
from cloudops.models.service import Service
from cloudops.models.user import User
from cloudops.models.user_role import UserRole
from cloudops.repositories.service import create_service
from cloudops.schemas.service import ServiceUpdate
from cloudops.services.service import update_service_configuration
from cloudops.services.service_operator_assignment import assign_operator


def main() -> None:
    engine = get_engine()

    service_id = None
    operator_id = None
    operator_role_id = None

    with Session(engine) as db:
        transaction = db.begin()

        try:
            operator = db.scalar(
                select(User).where(
                    User.email == "cloudops-test@example.com"
                )
            )

            operator_role = db.scalar(
                select(Role).where(Role.name == "OPERATOR")
            )

            if operator is None or operator_role is None:
                raise RuntimeError(
                    "Test user or OPERATOR role was not found."
                )

            operator_id = operator.id
            operator_role_id = operator_role.id

            existing_role_assignment = db.get(
                UserRole,
                (operator.id, operator_role.id),
            )

            if existing_role_assignment is not None:
                raise RuntimeError(
                    "Test user already has the OPERATOR role. "
                    "Refusing to modify an existing role assignment."
                )

            existing_service = db.scalar(
                select(Service).where(
                    Service.slug == "temporary-service-update-verification"
                )
            )

            if existing_service is not None:
                raise RuntimeError(
                    "Temporary verification service already exists. "
                    "Refusing to modify existing data."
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
                name="Temporary Update Verification",
                slug="temporary-service-update-verification",
                description="Before update",
                base_url="https://before.example.com",
                owner_id=operator.id,
            )

            service_id = service.id

            assign_operator(
                db=db,
                service_id=service.id,
                operator_id=operator.id,
                assigned_by=operator.id,
            )

            updated_service = update_service_configuration(
                db=db,
                service_id=service.id,
                service_data=ServiceUpdate(
                    name="Updated Verification Service",
                    description="After update",
                    base_url="https://after.example.com",
                ),
                actor_id=operator.id,
            )

            db.refresh(updated_service)

            print(
                "Service name updated:",
                updated_service.name == "Updated Verification Service",
            )
            print(
                "Service description updated:",
                updated_service.description == "After update",
            )
            print(
                "Service URL updated:",
                updated_service.base_url == "https://after.example.com/",
            )

            update_audits = db.scalars(
                select(AuditLog).where(
                    AuditLog.resource_id == service.id,
                    AuditLog.action == "SERVICE_UPDATED",
                )
            ).all()

            print("Service update audit records:", len(update_audits))

            if len(update_audits) != 1:
                raise AssertionError(
                    "Expected exactly one SERVICE_UPDATED audit record."
                )

            audit_metadata = update_audits[0].metadata_

            print(
                "Audit before values:",
                audit_metadata["before"],
            )
            print(
                "Audit after values:",
                audit_metadata["after"],
            )

            if (
                audit_metadata["before"].get("name")
                != "Temporary Update Verification"
                or audit_metadata["after"].get("name")
                != "Updated Verification Service"
            ):
                raise AssertionError(
                    "Audit before-and-after values are incorrect."
                )

            if (
                updated_service.name != "Updated Verification Service"
                or updated_service.description != "After update"
                or updated_service.base_url != "https://after.example.com/"
            ):
                raise AssertionError(
                    "Service update verification failed."
                )

            print("PostgreSQL integration verification: PASSED")

        finally:
            transaction.rollback()

    print("Temporary transaction rolled back.")

    with Session(engine) as verification_db:
        remaining_service = verification_db.scalar(
            select(Service).where(
                Service.slug == "temporary-service-update-verification"
            )
        )

        remaining_audits = []

        if service_id is not None:
            remaining_audits = verification_db.scalars(
                select(AuditLog).where(
                    AuditLog.resource_id == service_id,
                    AuditLog.action == "SERVICE_UPDATED",
                )
            ).all()

        remaining_role_assignment = None

        if operator_id is not None and operator_role_id is not None:
            remaining_role_assignment = verification_db.get(
                UserRole,
                (operator_id, operator_role_id),
            )

        print("Temporary service removed:", remaining_service is None)
        print("Update audit records remaining:", len(remaining_audits))
        print(
            "Temporary OPERATOR role assignment removed:",
            remaining_role_assignment is None,
        )

        if (
            remaining_service is not None
            or remaining_audits
            or remaining_role_assignment is not None
        ):
            raise AssertionError(
                "Rollback verification failed. "
                "Temporary data remains in the database."
            )

    print("Rollback verification: PASSED")
    print("No temporary test data was committed.")


if __name__ == "__main__":
    main()
