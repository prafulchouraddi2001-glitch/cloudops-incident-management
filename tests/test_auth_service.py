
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
    user = SimpleNamespace(email="praful@example.com")

    monkeypatch.setattr(auth_service, "get_user_by_email", lambda *_: None)
    monkeypatch.setattr(auth_service, "get_role_by_name", lambda *_: role)
    monkeypatch.setattr(auth_service, "hash_password", lambda _: "hashed-password")

    create_user = MagicMock(return_value=user)
    monkeypatch.setattr(auth_service, "create_user", create_user)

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

    monkeypatch.setattr(auth_service, "get_user_by_email", lambda *_: user)
    monkeypatch.setattr(auth_service, "verify_password", lambda *_: True)
    monkeypatch.setattr(
        auth_service,
        "get_settings",
        lambda: SimpleNamespace(
            refresh_token_expire_days=7,
            access_token_expire_minutes=30,
        ),
    )
    monkeypatch.setattr(auth_service, "create_refresh_token", lambda: "refresh-token")
    monkeypatch.setattr(auth_service, "hash_refresh_token", lambda _: "token-hash")
    monkeypatch.setattr(auth_service, "create_access_token", lambda **_: "access-token")

    create_session = MagicMock()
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


def test_login_user_rejects_invalid_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = SimpleNamespace(
        password_hash="stored-hash",
        is_active=True,
    )

    monkeypatch.setattr(auth_service, "get_user_by_email", lambda *_: user)
    monkeypatch.setattr(auth_service, "verify_password", lambda *_: False)

    with pytest.raises(auth_service.InvalidCredentialsError):
        auth_service.login_user(
            MagicMock(),
            "praful@example.com",
            "Wrong-Password",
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

    monkeypatch.setattr(
        auth_service,
        "get_refresh_token_session_by_hash",
        lambda *_: old_session,
    )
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

    create_session = MagicMock(return_value=new_session)
    monkeypatch.setattr(
        auth_service,
        "create_refresh_token_session",
        create_session,
    )

    db = MagicMock()
    db.get.return_value = user

    result = auth_service.refresh_user_tokens(db, "old-refresh-token")

    assert result["refresh_token"] == "new-refresh-token"
    assert result["access_token"] == "new-access-token"
    assert old_session.revoked_at is not None
    assert old_session.replaced_by_id == replacement_id
    assert create_session.call_args.kwargs["token_family_id"] == family_id


def test_refresh_user_tokens_detects_reuse(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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

    with pytest.raises(auth_service.RefreshTokenReuseError):
        auth_service.refresh_user_tokens(MagicMock(), "reused-refresh-token")

    revoke_family.assert_called_once()
    assert revoke_family.call_args.args[1] == family_id


def test_refresh_user_tokens_rejects_expired_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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

    with pytest.raises(auth_service.InvalidRefreshTokenError):
        auth_service.refresh_user_tokens(MagicMock(), "expired-refresh-token")


def test_logout_user_session_revokes_token_family(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    family_id = uuid4()

    token_session = SimpleNamespace(token_family_id=family_id)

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

    auth_service.logout_user_session(MagicMock(), "refresh-token")

    revoke_family.assert_called_once()
    assert revoke_family.call_args.args[1] == family_id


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

    result = auth_service.logout_user_session(
        MagicMock(),
        "unknown-refresh-token",
    )

    assert result is None
    revoke_family.assert_not_called()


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

    with pytest.raises(auth_service.InvalidRefreshTokenError):
        auth_service.refresh_user_tokens(
            MagicMock(),
            "unknown-refresh-token",
        )


def test_refresh_user_tokens_rejects_missing_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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
        "hash_refresh_token",
        lambda _: "token-hash",
    )

    db = MagicMock()
    db.get.return_value = None

    revoke_family = MagicMock()
    monkeypatch.setattr(
        auth_service,
        "revoke_refresh_token_family",
        revoke_family,
    )

    with pytest.raises(auth_service.InvalidRefreshTokenError):
        auth_service.refresh_user_tokens(db, "refresh-token")

    revoke_family.assert_called_once()
    assert revoke_family.call_args.args[1] == family_id


def test_refresh_user_tokens_rejects_inactive_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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
        "get_refresh_token_session_by_hash",
        lambda *_: token_session,
    )
    monkeypatch.setattr(
        auth_service,
        "hash_refresh_token",
        lambda _: "token-hash",
    )

    db = MagicMock()
    db.get.return_value = inactive_user

    revoke_family = MagicMock()
    monkeypatch.setattr(
        auth_service,
        "revoke_refresh_token_family",
        revoke_family,
    )

    with pytest.raises(auth_service.InvalidRefreshTokenError):
        auth_service.refresh_user_tokens(db, "refresh-token")

    revoke_family.assert_called_once()
    assert revoke_family.call_args.args[1] == family_id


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

    user_data = UserProfileUpdate(full_name="New Name")

    result = auth_service.update_user_profile(
        MagicMock(),
        user,
        user_data,
    )

    assert result is user
    assert user.full_name == "New Name"
    assert user.email == "praful@example.com"
    assert user.password_hash == "existing-hash"
    assert user.roles == ["VIEWER"]
    update_record.assert_called_once()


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
