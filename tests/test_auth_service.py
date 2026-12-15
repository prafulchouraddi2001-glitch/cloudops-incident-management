
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from cloudops.schemas.auth import UserProfileUpdate, UserRegister
from cloudops.services import auth as auth_service


def test_register_user_success(monkeypatch: pytest.MonkeyPatch) -> None:
    db = MagicMock()
    role = SimpleNamespace(name="VIEWER")
    user = SimpleNamespace(id=uuid4(), email="praful@example.com")

    monkeypatch.setattr(auth_service, "get_user_by_email", lambda *_: None)
    monkeypatch.setattr(auth_service, "get_role_by_name", lambda *_: role)
    monkeypatch.setattr(auth_service, "hash_password", lambda _: "hashed-password")

    create_user = MagicMock(return_value=user)
    monkeypatch.setattr(auth_service, "create_user", create_user)

    create_audit = MagicMock()
    monkeypatch.setattr(auth_service, "create_audit_log", create_audit)

    user_data = UserRegister(
        email="praful@example.com",
        full_name="  Praful Chouraddi  ",
        password="Strong-Test-Password-123!",
    )

    result = auth_service.register_user(db, user_data)

    assert result is user
    assert create_user.call_args.kwargs["full_name"] == "Praful Chouraddi"
    assert create_user.call_args.kwargs["password_hash"] == "hashed-password"
    assert create_user.call_args.kwargs["role"] is role

    create_audit.assert_called_once_with(
        db=db,
        actor_id=user.id,
        action="USER_REGISTERED",
        resource_type="USER",
        resource_id=user.id,
        metadata={"assigned_role": "VIEWER"},
    )


def test_register_user_stores_real_argon2_password_hash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    role = SimpleNamespace(name="VIEWER")
    user = SimpleNamespace(id=uuid4(), email="argon-test@example.com")

    password = "Strong-Argon2-Password-123!"

    monkeypatch.setattr(auth_service, "get_user_by_email", lambda *_: None)
    monkeypatch.setattr(auth_service, "get_role_by_name", lambda *_: role)

    create_user = MagicMock(return_value=user)
    monkeypatch.setattr(auth_service, "create_user", create_user)
    monkeypatch.setattr(auth_service, "create_audit_log", MagicMock())

    user_data = UserRegister(
        email="argon-test@example.com",
        full_name="Argon Test",
        password=password,
    )

    result = auth_service.register_user(db, user_data)

    stored_hash = create_user.call_args.kwargs["password_hash"]

    assert result is user
    assert stored_hash.startswith("$argon2id$")
    assert stored_hash != password
    assert auth_service.verify_password(password, stored_hash)
    assert not auth_service.verify_password("Wrong-Password-123!", stored_hash)


def test_register_user_rejects_duplicate_email(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    existing_user = SimpleNamespace(email="praful@example.com")

    monkeypatch.setattr(
        auth_service,
        "get_user_by_email",
        lambda *_: existing_user,
    )

    user_data = UserRegister(
        email="praful@example.com",
        full_name="Praful",
        password="Strong-Test-Password-123!",
    )

    with pytest.raises(auth_service.UserAlreadyExistsError):
        auth_service.register_user(MagicMock(), user_data)


def test_register_user_rejects_missing_default_role(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(auth_service, "get_user_by_email", lambda *_: None)
    monkeypatch.setattr(auth_service, "get_role_by_name", lambda *_: None)

    user_data = UserRegister(
        email="praful@example.com",
        full_name="Praful",
        password="Strong-Test-Password-123!",
    )

    with pytest.raises(auth_service.DefaultRoleNotConfiguredError):
        auth_service.register_user(MagicMock(), user_data)


def test_login_user_success(monkeypatch: pytest.MonkeyPatch) -> None:
    user = SimpleNamespace(
        id=uuid4(),
        password_hash="stored-hash",
        is_active=True,
    )

    events = []

    def lock_user(*_):
        events.append("user_lock")
        return user

    def create_session_record(**kwargs):
        events.append("create_session")

    monkeypatch.setattr(auth_service, "get_user_by_email", lambda *_: user)
    monkeypatch.setattr(auth_service, "verify_password", lambda *_: True)
    monkeypatch.setattr(auth_service, "lock_user_by_id", lock_user)

    monkeypatch.setattr(
        auth_service,
        "get_settings",
        lambda: SimpleNamespace(
            refresh_token_expire_days=7,
            access_token_expire_minutes=30,
        ),
    )
    monkeypatch.setattr(
        auth_service,
        "create_refresh_token",
        lambda: "refresh-token",
    )
    monkeypatch.setattr(
        auth_service,
        "hash_refresh_token",
        lambda _: "token-hash",
    )
    monkeypatch.setattr(
        auth_service,
        "create_access_token",
        lambda **_: "access-token",
    )

    create_session = MagicMock(side_effect=create_session_record)
    monkeypatch.setattr(
        auth_service,
        "create_refresh_token_session",
        create_session,
    )

    result = auth_service.login_user(
        MagicMock(),
        "praful@example.com",
        "Strong-Test-Password-123!",
    )

    assert result["access_token"] == "access-token"
    assert result["refresh_token"] == "refresh-token"
    assert result["token_type"] == "bearer"
    assert result["expires_in"] == 1800

    create_session.assert_called_once()

    assert events == [
        "user_lock",
        "create_session",
    ]


def test_login_user_rejects_invalid_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()

    user = SimpleNamespace(
        password_hash="stored-hash",
        is_active=True,
    )

    monkeypatch.setattr(auth_service, "get_user_by_email", lambda *_: user)
    monkeypatch.setattr(auth_service, "verify_password", lambda *_: False)

    create_audit = MagicMock()
    monkeypatch.setattr(auth_service, "create_audit_log", create_audit)

    with pytest.raises(auth_service.InvalidCredentialsError):
        auth_service.login_user(
            db,
            "praful@example.com",
            "Wrong-Password",
        )

    create_audit.assert_called_once_with(
        db=db,
        actor_id=None,
        action="AUTHENTICATION_FAILED",
        resource_type="USER",
        resource_id=None,
        metadata={"reason": "INVALID_CREDENTIALS"},
    )


def test_refresh_user_tokens_rotates_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id = uuid4()
    family_id = uuid4()
    replacement_id = uuid4()

    old_session = SimpleNamespace(
        user_id=user_id,
        token_family_id=family_id,
        revoked_at=None,
        expires_at=datetime.now(UTC) + timedelta(days=1),
        replaced_by_id=None,
    )

    new_session = SimpleNamespace(id=replacement_id)
    user = SimpleNamespace(id=user_id, is_active=True)

    events = []

    def initial_session_lookup(*_):
        events.append("initial_lookup")
        return old_session

    def user_lock(*_):
        events.append("user_lock")
        return user

    def locked_session_lookup(*_):
        events.append("session_lock")
        return old_session

    monkeypatch.setattr(
        auth_service,
        "hash_refresh_token",
        lambda _: "old-token-hash",
    )
    monkeypatch.setattr(
        auth_service,
        "create_refresh_token",
        lambda: "new-refresh-token",
    )
    monkeypatch.setattr(
        auth_service,
        "get_settings",
        lambda: SimpleNamespace(
            refresh_token_expire_days=7,
            access_token_expire_minutes=30,
        ),
    )
    monkeypatch.setattr(
        auth_service,
        "create_access_token",
        lambda **_: "new-access-token",
    )
    monkeypatch.setattr(
        auth_service,
        "get_refresh_token_session_by_hash_unlocked",
        initial_session_lookup,
    )
    monkeypatch.setattr(
        auth_service,
        "lock_user_by_id",
        user_lock,
    )
    monkeypatch.setattr(
        auth_service,
        "get_refresh_token_session_by_hash",
        locked_session_lookup,
    )

    def create_session_record(**kwargs):
        events.append("create_session")
        return new_session

    create_session = MagicMock(side_effect=create_session_record)
    monkeypatch.setattr(
        auth_service,
        "create_refresh_token_session",
        create_session,
    )

    db = MagicMock()

    result = auth_service.refresh_user_tokens(db, "old-refresh-token")

    assert result["refresh_token"] == "new-refresh-token"
    assert result["access_token"] == "new-access-token"
    assert old_session.revoked_at is not None
    assert old_session.replaced_by_id == replacement_id
    assert create_session.call_args.kwargs["token_family_id"] == family_id
    assert events == [
        "initial_lookup",
        "user_lock",
        "session_lock",
        "create_session",
    ]


def test_refresh_user_tokens_detects_reuse(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    family_id = uuid4()

    revoked_session = SimpleNamespace(
        revoked_at=datetime.now(UTC),
        token_family_id=family_id,
    )

    monkeypatch.setattr(
        auth_service,
        "get_refresh_token_session_by_hash",
        lambda *_: revoked_session,
    )
    monkeypatch.setattr(
        auth_service,
        "hash_refresh_token",
        lambda _: "old-token-hash",
    )

    revoke_family = MagicMock()
    monkeypatch.setattr(
        auth_service,
        "revoke_refresh_token_family",
        revoke_family,
    )

    create_audit = MagicMock()
    monkeypatch.setattr(
        auth_service,
        "create_audit_log",
        create_audit,
    )

    with pytest.raises(auth_service.RefreshTokenReuseError):
        auth_service.refresh_user_tokens(db, "reused-refresh-token")

    revoke_family.assert_called_once()
    assert revoke_family.call_args.args[1] == family_id

    create_audit.assert_called_once_with(
        db=db,
        actor_id=None,
        action="REFRESH_TOKEN_REUSE_DETECTED",
        resource_type="REFRESH_TOKEN",
        resource_id=None,
        metadata={"reason": "REVOKED_TOKEN_REUSED"},
    )


def test_refresh_user_tokens_rejects_expired_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()

    expired_session = SimpleNamespace(
        revoked_at=None,
        expires_at=datetime.now(UTC) - timedelta(seconds=1),
    )

    monkeypatch.setattr(
        auth_service,
        "get_refresh_token_session_by_hash",
        lambda *_: expired_session,
    )
    monkeypatch.setattr(
        auth_service,
        "hash_refresh_token",
        lambda _: "expired-token-hash",
    )

    create_audit = MagicMock()
    monkeypatch.setattr(
        auth_service,
        "create_audit_log",
        create_audit,
    )

    with pytest.raises(auth_service.InvalidRefreshTokenError):
        auth_service.refresh_user_tokens(db, "expired-refresh-token")

    create_audit.assert_called_once_with(
        db=db,
        actor_id=None,
        action="REFRESH_TOKEN_REFRESH_FAILED",
        resource_type="REFRESH_TOKEN",
        resource_id=None,
        metadata={"reason": "INVALID_OR_EXPIRED_TOKEN"},
    )


def test_logout_user_session_revokes_token_family(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    family_id = uuid4()
    user_id = uuid4()

    token_session = SimpleNamespace(
        token_family_id=family_id,
        user_id=user_id,
    )

    monkeypatch.setattr(
        auth_service,
        "get_refresh_token_session_by_hash",
        lambda *_: token_session,
    )
    monkeypatch.setattr(
        auth_service,
        "hash_refresh_token",
        lambda _: "token-hash",
    )

    revoke_family = MagicMock()
    monkeypatch.setattr(
        auth_service,
        "revoke_refresh_token_family",
        revoke_family,
    )

    audit_log = MagicMock()
    monkeypatch.setattr(
        auth_service,
        "create_audit_log",
        audit_log,
    )

    db = MagicMock()

    auth_service.logout_user_session(db, "refresh-token")

    revoke_family.assert_called_once()
    assert revoke_family.call_args.args[1] == family_id

    audit_log.assert_called_once_with(
        db=db,
        actor_id=user_id,
        action="USER_LOGGED_OUT",
        resource_type="USER",
        resource_id=user_id,
        metadata={},
    )

def test_logout_unknown_token_is_safe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        auth_service,
        "get_refresh_token_session_by_hash",
        lambda *_: None,
    )
    monkeypatch.setattr(
        auth_service,
        "hash_refresh_token",
        lambda _: "unknown-token-hash",
    )

    revoke_family = MagicMock()
    monkeypatch.setattr(
        auth_service,
        "revoke_refresh_token_family",
        revoke_family,
    )

    audit_log = MagicMock()
    monkeypatch.setattr(
        auth_service,
        "create_audit_log",
        audit_log,
    )

    result = auth_service.logout_user_session(
        MagicMock(),
        "unknown-refresh-token",
    )

    assert result is None
    revoke_family.assert_not_called()
    audit_log.assert_not_called()


def test_login_user_rejects_inactive_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = SimpleNamespace(
        password_hash="stored-hash",
        is_active=False,
    )

    monkeypatch.setattr(auth_service, "get_user_by_email", lambda *_: user)
    monkeypatch.setattr(auth_service, "verify_password", lambda *_: True)

    with pytest.raises(auth_service.InvalidCredentialsError):
        auth_service.login_user(
            MagicMock(),
            "praful@example.com",
            "Strong-Test-Password-123!",
        )


def test_refresh_user_tokens_rejects_unknown_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()

    monkeypatch.setattr(
        auth_service,
        "get_refresh_token_session_by_hash_unlocked",
        lambda *_: None,
    )
    monkeypatch.setattr(
        auth_service,
        "hash_refresh_token",
        lambda _: "unknown-token-hash",
    )

    create_audit = MagicMock()
    monkeypatch.setattr(
        auth_service,
        "create_audit_log",
        create_audit,
    )

    with pytest.raises(auth_service.InvalidRefreshTokenError):
        auth_service.refresh_user_tokens(
            db,
            "unknown-refresh-token",
        )

    create_audit.assert_called_once_with(
        db=db,
        actor_id=None,
        action="REFRESH_TOKEN_REFRESH_FAILED",
        resource_type="REFRESH_TOKEN",
        resource_id=None,
        metadata={"reason": "INVALID_OR_EXPIRED_TOKEN"},
    )


def test_refresh_user_tokens_rejects_missing_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    family_id = uuid4()

    token_session = SimpleNamespace(
        user_id=uuid4(),
        token_family_id=family_id,
        revoked_at=None,
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )

    monkeypatch.setattr(
        auth_service,
        "get_refresh_token_session_by_hash",
        lambda *_: token_session,
    )
    monkeypatch.setattr(
        auth_service,
        "get_refresh_token_session_by_hash_unlocked",
        lambda *_: token_session,
    )
    monkeypatch.setattr(
        auth_service,
        "hash_refresh_token",
        lambda _: "token-hash",
    )
    monkeypatch.setattr(
        auth_service,
        "lock_user_by_id",
        lambda *_: None,
    )

    revoke_family = MagicMock()
    monkeypatch.setattr(
        auth_service,
        "revoke_refresh_token_family",
        revoke_family,
    )

    create_audit = MagicMock()
    monkeypatch.setattr(
        auth_service,
        "create_audit_log",
        create_audit,
    )

    with pytest.raises(auth_service.InvalidRefreshTokenError):
        auth_service.refresh_user_tokens(db, "refresh-token")

    revoke_family.assert_called_once()
    assert revoke_family.call_args.args[1] == family_id

    create_audit.assert_called_once_with(
        db=db,
        actor_id=None,
        action="REFRESH_TOKEN_REFRESH_FAILED",
        resource_type="REFRESH_TOKEN",
        resource_id=None,
        metadata={"reason": "INVALID_OR_EXPIRED_TOKEN"},
    )


def test_refresh_user_tokens_rejects_inactive_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = MagicMock()
    family_id = uuid4()

    token_session = SimpleNamespace(
        user_id=uuid4(),
        token_family_id=family_id,
        revoked_at=None,
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )

    inactive_user = SimpleNamespace(
        id=token_session.user_id,
        is_active=False,
    )

    monkeypatch.setattr(
        auth_service,
        "get_refresh_token_session_by_hash_unlocked",
        lambda *_: token_session,
    )
    monkeypatch.setattr(
        auth_service,
        "get_refresh_token_session_by_hash",
        lambda *_: token_session,
    )
    monkeypatch.setattr(
        auth_service,
        "hash_refresh_token",
        lambda _: "token-hash",
    )
    monkeypatch.setattr(
        auth_service,
        "lock_user_by_id",
        lambda *_: inactive_user,
    )

    revoke_family = MagicMock()
    monkeypatch.setattr(
        auth_service,
        "revoke_refresh_token_family",
        revoke_family,
    )

    create_audit = MagicMock()
    monkeypatch.setattr(
        auth_service,
        "create_audit_log",
        create_audit,
    )

    with pytest.raises(auth_service.InvalidRefreshTokenError):
        auth_service.refresh_user_tokens(db, "refresh-token")

    revoke_family.assert_called_once()
    assert revoke_family.call_args.args[1] == family_id

    create_audit.assert_called_once_with(
        db=db,
        actor_id=None,
        action="REFRESH_TOKEN_REFRESH_FAILED",
        resource_type="REFRESH_TOKEN",
        resource_id=None,
        metadata={"reason": "INVALID_OR_EXPIRED_TOKEN"},
    )


def test_update_user_profile_full_name_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = SimpleNamespace(
        id=uuid4(),
        email="praful@example.com",
        full_name="Old Name",
        password_hash="existing-hash",
        roles=["VIEWER"],
    )

    db = MagicMock()

    update_record = MagicMock(
        side_effect=lambda db, user, updates: (
            [setattr(user, field, value) for field, value in updates.items()],
            user,
        )[1],
    )
    monkeypatch.setattr(
        auth_service,
        "update_user_profile_record",
        update_record,
    )

    create_audit = MagicMock()
    monkeypatch.setattr(
        auth_service,
        "create_audit_log",
        create_audit,
    )

    user_data = UserProfileUpdate(full_name="New Name")

    result = auth_service.update_user_profile(
        db,
        user,
        user_data,
    )

    assert result is user
    assert user.full_name == "New Name"
    assert user.email == "praful@example.com"
    assert user.password_hash == "existing-hash"
    assert user.roles == ["VIEWER"]

    update_record.assert_called_once()

    create_audit.assert_called_once_with(
        db=db,
        actor_id=user.id,
        action="USER_PROFILE_UPDATED",
        resource_type="USER",
        resource_id=user.id,
        metadata={"updated_fields": ["full_name"]},
    )


def test_update_user_profile_email_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = SimpleNamespace(
        id=uuid4(),
        email="old@example.com",
        full_name="Praful",
    )

    monkeypatch.setattr(
        auth_service,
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
        auth_service,
        "update_user_profile_record",
        update_record,
    )

    result = auth_service.update_user_profile(
        MagicMock(),
        user,
        UserProfileUpdate(email="new@example.com"),
    )

    assert result.email == "new@example.com"
    assert result.full_name == "Praful"


def test_update_user_profile_both_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = SimpleNamespace(
        id=uuid4(),
        email="old@example.com",
        full_name="Old Name",
    )

    monkeypatch.setattr(
        auth_service,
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
        auth_service,
        "update_user_profile_record",
        update_record,
    )

    result = auth_service.update_user_profile(
        MagicMock(),
        user,
        UserProfileUpdate(
            email="new@example.com",
            full_name="New Name",
        ),
    )

    assert result.email == "new@example.com"
    assert result.full_name == "New Name"


def test_update_user_profile_rejects_duplicate_email(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = SimpleNamespace(
        id=uuid4(),
        email="old@example.com",
        full_name="Praful",
    )
    existing_user = SimpleNamespace(
        id=uuid4(),
        email="new@example.com",
    )

    monkeypatch.setattr(
        auth_service,
        "get_user_by_email",
        lambda *_: existing_user,
    )

    update_record = MagicMock()
    monkeypatch.setattr(
        auth_service,
        "update_user_profile_record",
        update_record,
    )

    with pytest.raises(auth_service.EmailAlreadyInUseError):
        auth_service.update_user_profile(
            MagicMock(),
            user,
            UserProfileUpdate(email="new@example.com"),
        )

    update_record.assert_not_called()
    assert user.email == "old@example.com"


def test_update_user_profile_allows_own_email(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = SimpleNamespace(
        id=uuid4(),
        email="praful@example.com",
        full_name="Praful",
    )

    monkeypatch.setattr(
        auth_service,
        "get_user_by_email",
        lambda *_: user,
    )

    update_record = MagicMock(return_value=user)
    monkeypatch.setattr(
        auth_service,
        "update_user_profile_record",
        update_record,
    )

    result = auth_service.update_user_profile(
        MagicMock(),
        user,
        UserProfileUpdate(email="praful@example.com"),
    )

    assert result is user
    update_record.assert_called_once()


def test_update_user_profile_preserves_password_and_roles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = SimpleNamespace(
        id=uuid4(),
        email="praful@example.com",
        full_name="Old Name",
        password_hash="existing-hash",
        roles=["VIEWER"],
    )

    update_record = MagicMock(
        side_effect=lambda db, user, updates: (
            [setattr(user, field, value) for field, value in updates.items()],
            user,
        )[1],
    )
    monkeypatch.setattr(
        auth_service,
        "update_user_profile_record",
        update_record,
    )

    auth_service.update_user_profile(
        MagicMock(),
        user,
        UserProfileUpdate(full_name="New Name"),
    )

    assert user.password_hash == "existing-hash"
    assert user.roles == ["VIEWER"]
