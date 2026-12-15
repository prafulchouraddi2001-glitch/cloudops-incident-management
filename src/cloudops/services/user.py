from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from cloudops.repositories.audit import create_audit_log
from cloudops.repositories.auth import (
    get_user_by_email,
)
from cloudops.repositories.auth import (
    update_user_profile as update_user_profile_record,
)
from cloudops.repositories.user import (
    count_active_admins,
    get_roles_by_names,
    get_user_by_id,
    get_user_roles_by_ids,
    list_users,
    lock_admin_role,
    lock_user_by_id,
    replace_user_roles,
    revoke_user_refresh_sessions,
)
from cloudops.schemas.users import (
    AdminUserListResponse,
    AdminUserResponse,
    AdminUserUpdate,
    UserRolesUpdate,
    UserStatusUpdate,
)


class UserNotFoundError(Exception):
    """Raised when the requested user does not exist."""

class EmailAlreadyInUseError(Exception):
    """Raised when another account already uses the email address."""

class AdminRoleNotConfiguredError(Exception):
    """Raised when the ADMIN role is missing."""


class LastActiveAdminError(Exception):
    """Raised when an operation would remove the last active administrator."""

class InvalidUserRolesError(Exception):
    """Raised when one or more requested roles do not exist."""


def _build_admin_user_response(
    user,
    roles: list[str],
) -> AdminUserResponse:
    return AdminUserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        roles=roles,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def list_admin_users(
    db: Session,
    actor_id: UUID,
    *,
    limit: int = 50,
    offset: int = 0,
    is_active: bool | None = None,
    search: str | None = None,
) -> AdminUserListResponse:
    users, total = list_users(
        db,
        limit=limit,
        offset=offset,
        is_active=is_active,
        search=search,
    )

    roles_by_user = get_user_roles_by_ids(
        db,
        [user.id for user in users],
    )

    items = [
        _build_admin_user_response(
            user,
            roles_by_user.get(user.id, []),
        )
        for user in users
    ]

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="ADMIN_USERS_VIEWED",
        resource_type="USER",
        resource_id=None,
        metadata={"result_count": len(items)},
    )

    return AdminUserListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


def get_admin_user(
    db: Session,
    user_id: UUID,
    actor_id: UUID,
) -> AdminUserResponse:
    user = get_user_by_id(db, user_id)

    if user is None:
        raise UserNotFoundError("User not found.")

    roles_by_user = get_user_roles_by_ids(db, [user.id])

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="ADMIN_USER_VIEWED",
        resource_type="USER",
        resource_id=user.id,
        metadata={"found": True},
    )

    return _build_admin_user_response(
        user,
        roles_by_user.get(user.id, []),
    )

def update_admin_user(
    db: Session,
    user_id: UUID,
    actor_id: UUID,
    user_data: AdminUserUpdate,
) -> AdminUserResponse:
    user = get_user_by_id(db, user_id)

    if user is None:
        raise UserNotFoundError("User not found.")

    updates = user_data.model_dump(exclude_unset=True)

    if "email" in updates:
        email = str(updates["email"])
        existing_user = get_user_by_email(db, email)

        if existing_user is not None and existing_user.id != user.id:
            raise EmailAlreadyInUseError(
                "An account with this email address already exists."
            )

        updates["email"] = email

    updated_user = update_user_profile_record(
        db=db,
        user=user,
        updates=updates,
    )

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="ADMIN_USER_UPDATED",
        resource_type="USER",
        resource_id=user.id,
        metadata={
            "updated_fields": sorted(updates.keys()),
        },
    )

    roles_by_user = get_user_roles_by_ids(db, [updated_user.id])

    return _build_admin_user_response(
        updated_user,
        roles_by_user.get(updated_user.id, []),
    )

def update_admin_user_status(
    db: Session,
    user_id: UUID,
    actor_id: UUID,
    status_data: UserStatusUpdate,
) -> AdminUserResponse:
    new_status = status_data.is_active

    admin_role = lock_admin_role(db)

    if admin_role is None:
        raise AdminRoleNotConfiguredError(
            "ADMIN role is not configured."
        )

    user = lock_user_by_id(db, user_id)

    if user is None:
        raise UserNotFoundError("User not found.")

    if user.is_active == new_status:
        return get_admin_user(db, user_id, actor_id)

    roles_by_user = get_user_roles_by_ids(db, [user.id])
    current_roles = roles_by_user.get(user.id, [])

    if user.is_active and not new_status and "ADMIN" in current_roles:
        if count_active_admins(db) <= 1:
            raise LastActiveAdminError(
                "The last active administrator cannot be deactivated."
            )

    user.is_active = new_status

    if not new_status:
        revoke_user_refresh_sessions(
            db,
            user.id,
            datetime.now(UTC),
        )

    db.flush()

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action=(
            "ADMIN_USER_ACTIVATED"
            if new_status
            else "ADMIN_USER_DEACTIVATED"
        ),
        resource_type="USER",
        resource_id=user.id,
        metadata={"is_active": new_status},
    )

    return get_admin_user(db, user_id, actor_id)

def update_admin_user_roles(
    db: Session,
    user_id: UUID,
    actor_id: UUID,
    roles_data: UserRolesUpdate,
) -> AdminUserResponse:
    admin_role = lock_admin_role(db)

    if admin_role is None:
        raise AdminRoleNotConfiguredError(
            "ADMIN role is not configured."
        )

    user = get_user_by_id(db, user_id)

    if user is None:
        raise UserNotFoundError("User not found.")

    requested_roles = sorted(roles_data.roles)
    roles_by_name = get_roles_by_names(db, requested_roles)

    if set(roles_by_name) != set(requested_roles):
        missing_roles = sorted(set(requested_roles) - set(roles_by_name))
        raise InvalidUserRolesError(
            f"Unknown roles: {', '.join(missing_roles)}."
        )

    current_roles = get_user_roles_by_ids(db, [user.id]).get(
        user.id, []
    )

    if set(current_roles) == set(requested_roles):
        return get_admin_user(db, user_id, actor_id)
    if (
        user.is_active
        and "ADMIN" in current_roles
        and "ADMIN" not in requested_roles
        and count_active_admins(db) <= 1
    ):
        raise LastActiveAdminError(
            "The last active administrator cannot lose the ADMIN role."
        )

    role_ids = [
        roles_by_name[role_name].id
        for role_name in requested_roles
    ]

    replace_user_roles(db, user.id, role_ids)

    db.flush()

    create_audit_log(
        db=db,
        actor_id=actor_id,
        action="ADMIN_USER_ROLES_UPDATED",
        resource_type="USER",
        resource_id=user.id,
        metadata={
            "previous_roles": sorted(current_roles),
            "new_roles": requested_roles,
        },
    )

    return get_admin_user(db, user_id, actor_id)