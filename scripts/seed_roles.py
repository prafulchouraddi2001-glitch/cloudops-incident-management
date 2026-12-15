from sqlalchemy import select

from cloudops.core.database import get_session_factory
from cloudops.models.role import Role

DEFAULT_ROLES = {
    "ADMIN": "Platform administrator",
    "OPERATOR": "Operations management",
    "VIEWER": "Read-only platform access",
}


def seed_roles() -> None:
    session_factory = get_session_factory()

    with session_factory() as db:
        try:
            for role_name, description in DEFAULT_ROLES.items():
                statement = select(Role).where(Role.name == role_name)
                existing_role = db.scalar(statement)

                if existing_role is None:
                    db.add(
                        Role(
                            name=role_name,
                            description=description,
                        )
                    )
                    print(f"Created role: {role_name}")
                else:
                    print(f"Already exists: {role_name}")

            db.commit()

        except Exception:
            db.rollback()
            raise


if __name__ == "__main__":
    seed_roles()
