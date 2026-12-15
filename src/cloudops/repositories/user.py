from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from cloudops.models.refresh_token_session import RefreshTokenSession
from cloudops.models.role import Role
from cloudops.models.user import User
from cloudops.models.user_role import UserRole


def get_user_by_id(
    db: Session,
    user_id: UUID,
) -> User | None:
    return db.get(User, user_id)

def lock_user_by_id(
    db: Session,
    user_id: UUID,
) -> User | None:
    statement = (
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )

    return db.scalar(statement)

def list_users(
    db: Session,
    *,
    limit: int,
    offset: int,
    is_active: bool | None = None,
    search: str | None = None,
) -> tuple[list[User], int]:
    filters = []

    if is_active is not None:
        filters.append(User.is_active.is_(is_active))

    normalized_search = search.strip() if search else None

    if normalized_search:
        escaped_search = (
            normalized_search
            .replace("\\", "\\\\")
            .replace("%", r"\%")
            .replace("_", r"\_")
        )
        search_pattern = f"%{escaped_search}%"

        filters.append(
            or_(
                User.email.ilike(search_pattern, escape="\\"),
                User.full_name.ilike(search_pattern, escape="\\"),
            )
        )

    count_statement = select(func.count(User.id))

    if filters:
        count_statement = count_statement.where(*filters)

    total = db.scalar(count_statement) or 0

    statement = select(User)

    if filters:
        statement = statement.where(*filters)

    statement = (
        statement
        .order_by(User.created_at.desc(), User.id.desc())
        .limit(limit)
        .offset(offset)
    )

    users = list(db.scalars(statement).all())

    return users, total


def get_user_roles_by_ids(
    db: Session,
    user_ids: list[UUID],
) -> dict[UUID, list[str]]:
    if not user_ids:
        return {}

    statement = (
        select(UserRole.user_id, Role.name)
        .join(Role, Role.id == UserRole.role_id)
        .where(UserRole.user_id.in_(user_ids))
        .order_by(UserRole.user_id, Role.name)
    )

    result: dict[UUID, list[str]] = {
        user_id: [] for user_id in user_ids
    }

    for user_id, role_name in db.execute(statement):
        result[user_id].append(role_name)

    return result

def lock_admin_role(db: Session) -> Role | None:
    statement = (
        select(Role)
        .where(Role.name == "ADMIN")
        .with_for_update()
    )

    return db.scalar(statement)


def count_active_admins(db: Session) -> int:
    statement = (
        select(func.count(User.id))
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(
            Role.name == "ADMIN",
            User.is_active.is_(True),
        )
    )

    return db.scalar(statement) or 0

def get_roles_by_names(
    db: Session,
    role_names: list[str],
) -> dict[str, Role]:
    if not role_names:
        return {}

    statement = select(Role).where(Role.name.in_(role_names))

    roles = db.scalars(statement).all()

    return {role.name: role for role in roles}


def replace_user_roles(
    db: Session,
    user_id: UUID,
    role_ids: list[UUID],
) -> None:
    delete_statement = delete(UserRole).where(
        UserRole.user_id == user_id
    )
    db.execute(delete_statement)

    db.add_all(
        [
            UserRole(
                user_id=user_id,
                role_id=role_id,
            )
            for role_id in role_ids
        ]
    )

    db.flush()

def revoke_user_refresh_sessions(
    db: Session,
    user_id: UUID,
    revoked_at: datetime,
) -> None:
    statement = (
        update(RefreshTokenSession)
        .where(
            RefreshTokenSession.user_id == user_id,
            RefreshTokenSession.revoked_at.is_(None),
        )
        .values(revoked_at=revoked_at)
    )

    db.execute(statement)