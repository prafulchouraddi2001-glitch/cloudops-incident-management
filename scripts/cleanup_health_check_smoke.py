from uuid import UUID

from sqlalchemy import delete

from cloudops.core.database import get_session_factory
from cloudops.models.health_check_config import HealthCheckConfig
from cloudops.models.health_check_result import HealthCheckResult
from cloudops.models.service import Service
from cloudops.models.user import User

USER_ID = UUID("a8ffce50-d749-423f-b0ce-edd042fdd506")
SERVICE_ID = UUID("be79a6b4-a7a3-47d1-acd3-438ec904f6c4")
CONFIG_ID = UUID("e2e63aed-5de5-4c7e-a84a-54d263cb8973")


def main():
    db = get_session_factory()()

    try:
        result = db.execute(
            delete(HealthCheckResult).where(
                HealthCheckResult.config_id == CONFIG_ID
            )
        )
        print("Results deleted:", result.rowcount)

        result = db.execute(
            delete(HealthCheckConfig).where(
                HealthCheckConfig.id == CONFIG_ID,
                HealthCheckConfig.service_id == SERVICE_ID,
            )
        )
        print("Configurations deleted:", result.rowcount)

        result = db.execute(
            delete(Service).where(
                Service.id == SERVICE_ID,
                Service.owner_id == USER_ID,
            )
        )
        print("Services deleted:", result.rowcount)

        result = db.execute(
            delete(User).where(User.id == USER_ID)
        )
        print("Temporary users deleted:", result.rowcount)

        db.commit()
        print("Cleanup completed successfully.")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()