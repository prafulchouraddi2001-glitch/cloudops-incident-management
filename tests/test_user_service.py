from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.schemas.users import (
    AdminUserListResponse,
    AdminUserResponse,
    AdminUserUpdate,
    UserRolesUpdate,
    UserStatusUpdate,
)
from cloudops.services import user as user_service


def create_user():
    return SimpleNamespace(
        id=uuid4(),
        email="praful@example.com",
        full_name="Praful Chouraddi",
        is_active=True,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )


def test_list_admin_users_returns_users_with_roles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    user = create_user()

    list_users = MagicMock(return_value=([user], 1))
    get_roles = MagicMock(
        return_value={user.id: ["ADMIN", "OPERATOR"]}
    )

    monkeypatch.setattr(user_service, "list_users", list_users)
    monkeypatch.setattr(
        user_service,
        "get_user_roles_by_ids",
        get_roles,
    )

    actor_id = uuid4()

    result = user_service.list_admin_users(
        db,
        actor_id,
        limit=20,
        offset=0,
        is_active=True,
        search="praful",
    )

    assert isinstance(result, AdminUserListResponse)
    assert result.total == 1
    assert result.limit == 20
    assert result.offset == 0
    assert len(result.items) == 1

    item = result.items[0]
    assert isinstance(item, AdminUserResponse)
    assert item.id == user.id
    assert item.email == user.email
    assert item.roles == ["ADMIN", "OPERATOR"]

    list_users.assert_called_once_with(
        db,
        limit=20,
        offset=0,
        is_active=True,
        search="praful",
    )
    get_roles.assert_called_once_with(db, [user.id])


def test_list_admin_users_handles_empty_results(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()

    monkeypatch.setattr(
        user_service,
        "list_users",
        lambda *_args, **_kwargs: ([], 0),
    )

    get_roles = MagicMock(return_value={})
    monkeypatch.setattr(
        user_service,
        "get_user_roles_by_ids",
        get_roles,
    )

    result = user_service.list_admin_users(db, uuid4())

    assert result.items == []
    assert result.total == 0
    get_roles.assert_called_once_with(db, [])


def test_get_admin_user_returns_user_with_roles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    user = create_user()

    monkeypatch.setattr(
        user_service,
        "get_user_by_id",
        lambda *_: user,
    )
    monkeypatch.setattr(
        user_service,
        "get_user_roles_by_ids",
        lambda *_: {user.id: ["VIEWER"]},
    )

    result = user_service.get_admin_user(db, user.id, uuid4())

    assert isinstance(result, AdminUserResponse)
    assert result.id == user.id
    assert result.roles == ["VIEWER"]


def test_get_admin_user_raises_when_user_does_not_exist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        user_service,
        "get_user_by_id",
        lambda *_: None,
    )

    with pytest.raises(user_service.UserNotFoundError):
        user_service.get_admin_user(MagicMock(), uuid4(), uuid4())

def test_update_admin_user_full_name_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    actor_id = uuid4()
    user = create_user()
    user.password_hash = "existing-hash"

    monkeypatch.setattr(
        user_service,
        "get_user_by_id",
        lambda *_: user,
    )

    update_record = MagicMock(
        side_effect=lambda db, user, updates: (
            [setattr(user, field, value) for field, value in updates.items()],
            user,
        )[1],
    )
    monkeypatch.setattr(
        user_service,
        "update_user_profile_record",
        update_record,
    )

    monkeypatch.setattr(
        user_service,
        "get_user_roles_by_ids",
        lambda *_: {user.id: ["VIEWER"]},
    )

    create_audit = MagicMock()
    monkeypatch.setattr(
        user_service,
        "create_audit_log",
        create_audit,
    )

    result = user_service.update_admin_user(
        db,
        user.id,
        actor_id,
        AdminUserUpdate(full_name="New Name"),
    )

    assert result.full_name == "New Name"
    assert result.roles == ["VIEWER"]
    assert user.password_hash == "existing-hash"

    create_audit.assert_called_once_with(
        db=db,
        actor_id=actor_id,
        action="ADMIN_USER_UPDATED",
        resource_type="USER",
        resource_id=user.id,
        metadata={"updated_fields": ["full_name"]},
    )


def test_update_admin_user_email_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = create_user()

    monkeypatch.setattr(
        user_service,
        "get_user_by_id",
        lambda *_: user,
    )
    monkeypatch.setattr(
        user_service,
        "get_user_by_email",
        lambda *_: None,
    )

    update_record = MagicMock(
        side_effect=lambda db, user, updates: (
            [setattr(user, field, value) for field, value in updates.items()],
            user,
        )[1],
    )
    monkeypatch.setattr(
        user_service,
        "update_user_profile_record",
        update_record,
    )
    monkeypatch.setattr(
        user_service,
        "get_user_roles_by_ids",
        lambda *_: {user.id: ["VIEWER"]},
    )
    monkeypatch.setattr(
        user_service,
        "create_audit_log",
        MagicMock(),
    )

    result = user_service.update_admin_user(
        MagicMock(),
        user.id,
        uuid4(),
        AdminUserUpdate(email="new@example.com"),
    )

    assert result.email == "new@example.com"
    assert result.roles == ["VIEWER"]


def test_update_admin_user_rejects_duplicate_email(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = create_user()
    existing_user = SimpleNamespace(
        id=uuid4(),
        email="new@example.com",
    )

    monkeypatch.setattr(
        user_service,
        "get_user_by_id",
        lambda *_: user,
    )
    monkeypatch.setattr(
        user_service,
        "get_user_by_email",
        lambda *_: existing_user,
    )

    update_record = MagicMock()
    monkeypatch.setattr(
        user_service,
        "update_user_profile_record",
        update_record,
    )

    with pytest.raises(user_service.EmailAlreadyInUseError):
        user_service.update_admin_user(
            MagicMock(),
            user.id,
            uuid4(),
            AdminUserUpdate(email="new@example.com"),
        )

    update_record.assert_not_called()


def test_update_admin_user_rejects_missing_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    update_record = MagicMock()

    monkeypatch.setattr(
        user_service,
        "get_user_by_id",
        lambda *_: None,
    )
    monkeypatch.setattr(
        user_service,
        "update_user_profile_record",
        update_record,
    )

    with pytest.raises(user_service.UserNotFoundError):
        user_service.update_admin_user(
            MagicMock(),
            uuid4(),
            uuid4(),
            AdminUserUpdate(full_name="New Name"),
        )

    update_record.assert_not_called()

def test_update_admin_user_status_activates_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    actor_id = uuid4()
    user = create_user()
    user.is_active = False

    lock_admin = MagicMock(
        return_value=SimpleNamespace(name="ADMIN")
    )
    audit_log = MagicMock()

    monkeypatch.setattr(user_service, "lock_admin_role", lock_admin)
    monkeypatch.setattr(
        user_service,
        "get_user_by_id",
        lambda *_: user,
    )
    monkeypatch.setattr(
        user_service,
        "lock_user_by_id",
        lambda *_: user,
    )
    monkeypatch.setattr(
        user_service,
        "get_user_roles_by_ids",
        lambda *_: {user.id: ["VIEWER"]},
    )
    monkeypatch.setattr(user_service, "create_audit_log", audit_log)

    result = user_service.update_admin_user_status(
        db,
        user.id,
        actor_id,
        UserStatusUpdate(is_active=True),
    )

    assert result.is_active is True
    lock_admin.assert_called_once_with(db)
    db.flush.assert_called_once()
    assert audit_log.call_count == 2
    assert audit_log.call_args_list[0].kwargs["action"] == "ADMIN_USER_ACTIVATED"
    assert audit_log.call_args_list[0].kwargs["metadata"] == {"is_active": True}
    assert audit_log.call_args_list[1].kwargs["action"] == "ADMIN_USER_VIEWED"
    assert audit_log.call_args_list[1].kwargs["metadata"] == {"found": True}

def test_update_admin_user_status_deactivates_user_and_revokes_sessions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    actor_id = uuid4()
    user = create_user()

    lock_admin = MagicMock(
        return_value=SimpleNamespace(name="ADMIN")
    )
    revoke_sessions = MagicMock()
    audit_log = MagicMock()

    monkeypatch.setattr(user_service, "lock_admin_role", lock_admin)
    monkeypatch.setattr(
        user_service,
        "get_user_by_id",
        lambda *_: user,
    )
    monkeypatch.setattr(
        user_service,
        "lock_user_by_id",
        lambda *_: user,
    )
    monkeypatch.setattr(
        user_service,
        "get_user_roles_by_ids",
        lambda *_: {user.id: ["VIEWER"]},
    )
    monkeypatch.setattr(
        user_service,
        "revoke_user_refresh_sessions",
        revoke_sessions,
    )
    monkeypatch.setattr(user_service, "create_audit_log", audit_log)

    result = user_service.update_admin_user_status(
        db,
        user.id,
        actor_id,
        UserStatusUpdate(is_active=False),
    )

    assert result.is_active is False

    lock_admin.assert_called_once_with(db)
    revoke_sessions.assert_called_once()
    assert revoke_sessions.call_args.args[0] is db
    assert revoke_sessions.call_args.args[1] == user.id

    assert audit_log.call_count == 2
    assert audit_log.call_args_list[0].kwargs["action"] == "ADMIN_USER_DEACTIVATED"
    assert audit_log.call_args_list[0].kwargs["metadata"] == {"is_active": False}
    assert audit_log.call_args_list[1].kwargs["action"] == "ADMIN_USER_VIEWED"

def test_update_admin_user_status_prevents_deactivating_last_admin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    actor_id = uuid4()
    user = create_user()

    lock_admin = MagicMock(
        return_value=SimpleNamespace(name="ADMIN")
    )
    count_admins = MagicMock(return_value=1)
    revoke_sessions = MagicMock()
    audit_log = MagicMock()

    monkeypatch.setattr(user_service, "lock_admin_role", lock_admin)
    monkeypatch.setattr(
        user_service,
        "get_user_by_id",
        lambda *_: user,
    )
    monkeypatch.setattr(
        user_service,
        "lock_user_by_id",
        lambda *_: user,
    )
    monkeypatch.setattr(
        user_service,
        "get_user_roles_by_ids",
        lambda *_: {user.id: ["ADMIN"]},
    )
    monkeypatch.setattr(
        user_service,
        "count_active_admins",
        count_admins,
    )
    monkeypatch.setattr(
        user_service,
        "revoke_user_refresh_sessions",
        revoke_sessions,
    )
    monkeypatch.setattr(user_service, "create_audit_log", audit_log)

    with pytest.raises(user_service.LastActiveAdminError):
        user_service.update_admin_user_status(
            db,
            user.id,
            actor_id,
            UserStatusUpdate(is_active=False),
        )

    assert user.is_active is True
    lock_admin.assert_called_once_with(db)
    count_admins.assert_called_once_with(db)
    revoke_sessions.assert_not_called()
    audit_log.assert_not_called()
    db.flush.assert_not_called()

def test_update_admin_user_status_rejects_missing_admin_role(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    user_lock = MagicMock()

    monkeypatch.setattr(
        user_service,
        "lock_admin_role",
        lambda *_: None,
    )
    monkeypatch.setattr(
        user_service,
        "lock_user_by_id",
        user_lock,
    )

    with pytest.raises(user_service.AdminRoleNotConfiguredError):
        user_service.update_admin_user_status(
            db,
            uuid4(),
            uuid4(),
            UserStatusUpdate(is_active=False),
        )

    user_lock.assert_not_called()
    db.flush.assert_not_called()

def test_update_admin_user_status_skips_unchanged_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    actor_id = uuid4()
    user = create_user()

    audit_log = MagicMock()
    revoke_sessions = MagicMock()

    monkeypatch.setattr(
        user_service,
        "lock_admin_role",
        lambda *_: SimpleNamespace(name="ADMIN"),
    )
    monkeypatch.setattr(
        user_service,
        "get_user_by_id",
        lambda *_: user,
    )
    monkeypatch.setattr(
        user_service,
        "lock_user_by_id",
        lambda *_: user,
    )
    monkeypatch.setattr(
        user_service,
        "get_user_roles_by_ids",
        lambda *_: {user.id: ["VIEWER"]},
    )
    monkeypatch.setattr(user_service, "create_audit_log", audit_log)
    monkeypatch.setattr(
        user_service,
        "revoke_user_refresh_sessions",
        revoke_sessions,
    )

    result = user_service.update_admin_user_status(
        db,
        user.id,
        actor_id,
        UserStatusUpdate(is_active=True),
    )

    assert result.id == user.id
    assert result.is_active is True
    audit_log.assert_called_once_with(
        db=db,
        actor_id=actor_id,
        action="ADMIN_USER_VIEWED",
        resource_type="USER",
        resource_id=user.id,
        metadata={"found": True},
    )
    revoke_sessions.assert_not_called()
    db.flush.assert_not_called()

def test_update_admin_user_roles_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    actor_id = uuid4()
    user = create_user()

    admin_role = SimpleNamespace(id=uuid4(), name="ADMIN")
    operator_role = SimpleNamespace(id=uuid4(), name="OPERATOR")

    replace_roles = MagicMock()
    audit_log = MagicMock()

    monkeypatch.setattr(
        user_service,
        "lock_admin_role",
        lambda *_: admin_role,
    )
    monkeypatch.setattr(
        user_service,
        "get_user_by_id",
        lambda *_: user,
    )
    monkeypatch.setattr(
        user_service,
        "get_roles_by_names",
        lambda *_: {
            "ADMIN": admin_role,
            "OPERATOR": operator_role,
        },
    )
    monkeypatch.setattr(
        user_service,
        "get_user_roles_by_ids",
        lambda *_: {user.id: ["VIEWER"]},
    )
    monkeypatch.setattr(
        user_service,
        "replace_user_roles",
        replace_roles,
    )
    monkeypatch.setattr(
        user_service,
        "create_audit_log",
        audit_log,
    )

    result = user_service.update_admin_user_roles(
        db,
        user.id,
        actor_id,
        UserRolesUpdate(roles=["ADMIN", "OPERATOR"]),
    )

    assert result.id == user.id
    replace_roles.assert_called_once_with(
        db,
        user.id,
        [admin_role.id, operator_role.id],
    )
    assert audit_log.call_count == 2
    assert audit_log.call_args_list[0].kwargs["action"] == "ADMIN_USER_ROLES_UPDATED"
    assert audit_log.call_args_list[0].kwargs["metadata"] == {
        "previous_roles": ["VIEWER"],
        "new_roles": ["ADMIN", "OPERATOR"],
    }
    assert audit_log.call_args_list[1].kwargs["action"] == "ADMIN_USER_VIEWED"
    db.flush.assert_called_once()

def test_update_admin_user_roles_rejects_unknown_roles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    user = create_user()

    replace_roles = MagicMock()
    audit_log = MagicMock()

    monkeypatch.setattr(
        user_service,
        "lock_admin_role",
        lambda *_: SimpleNamespace(name="ADMIN"),
    )
    monkeypatch.setattr(
        user_service,
        "get_user_by_id",
        lambda *_: user,
    )
    monkeypatch.setattr(
        user_service,
        "get_roles_by_names",
        lambda *_: {"VIEWER": SimpleNamespace(id=uuid4(), name="VIEWER")},
    )
    monkeypatch.setattr(
        user_service,
        "replace_user_roles",
        replace_roles,
    )
    monkeypatch.setattr(
        user_service,
        "create_audit_log",
        audit_log,
    )

    with pytest.raises(user_service.InvalidUserRolesError):
        user_service.update_admin_user_roles(
            db,
            user.id,
            uuid4(),
            UserRolesUpdate(roles=["ADMIN", "UNKNOWN"]),
        )

    replace_roles.assert_not_called()
    audit_log.assert_not_called()
    db.flush.assert_not_called()

def test_update_admin_user_roles_prevents_removing_last_admin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    user = create_user()

    operator_role = SimpleNamespace(
        id=uuid4(),
        name="OPERATOR",
    )

    replace_roles = MagicMock()
    audit_log = MagicMock()
    count_admins = MagicMock(return_value=1)

    monkeypatch.setattr(
        user_service,
        "lock_admin_role",
        lambda *_: SimpleNamespace(name="ADMIN"),
    )
    monkeypatch.setattr(
        user_service,
        "get_user_by_id",
        lambda *_: user,
    )
    monkeypatch.setattr(
        user_service,
        "get_roles_by_names",
        lambda *_: {"OPERATOR": operator_role},
    )
    monkeypatch.setattr(
        user_service,
        "get_user_roles_by_ids",
        lambda *_: {user.id: ["ADMIN"]},
    )
    monkeypatch.setattr(
        user_service,
        "count_active_admins",
        count_admins,
    )
    monkeypatch.setattr(
        user_service,
        "replace_user_roles",
        replace_roles,
    )
    monkeypatch.setattr(
        user_service,
        "create_audit_log",
        audit_log,
    )

    with pytest.raises(user_service.LastActiveAdminError):
        user_service.update_admin_user_roles(
            db,
            user.id,
            uuid4(),
            UserRolesUpdate(roles=["OPERATOR"]),
        )

    assert user.is_active is True
    count_admins.assert_called_once_with(db)
    replace_roles.assert_not_called()
    audit_log.assert_not_called()
    db.flush.assert_not_called()

def test_update_admin_user_roles_skips_unchanged_roles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    actor_id = uuid4()
    user = create_user()

    viewer_role = SimpleNamespace(
        id=uuid4(),
        name="VIEWER",
    )

    replace_roles = MagicMock()
    audit_log = MagicMock()

    monkeypatch.setattr(
        user_service,
        "lock_admin_role",
        lambda *_: SimpleNamespace(name="ADMIN"),
    )
    monkeypatch.setattr(
        user_service,
        "get_user_by_id",
        lambda *_: user,
    )
    monkeypatch.setattr(
        user_service,
        "get_roles_by_names",
        lambda *_: {"VIEWER": viewer_role},
    )
    monkeypatch.setattr(
        user_service,
        "get_user_roles_by_ids",
        lambda *_: {user.id: ["VIEWER"]},
    )
    monkeypatch.setattr(
        user_service,
        "replace_user_roles",
        replace_roles,
    )
    monkeypatch.setattr(
        user_service,
        "create_audit_log",
        audit_log,
    )

    result = user_service.update_admin_user_roles(
        db,
        user.id,
        actor_id,
        UserRolesUpdate(roles=["VIEWER"]),
    )

    assert result.id == user.id
    replace_roles.assert_not_called()
    audit_log.assert_called_once_with(
        db=db,
        actor_id=actor_id,
        action="ADMIN_USER_VIEWED",
        resource_type="USER",
        resource_id=user.id,
        metadata={"found": True},
    )
    db.flush.assert_not_called()