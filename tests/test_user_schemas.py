import pytest
from pydantic import ValidationError

from cloudops.schemas.users import (
    AdminUserUpdate,
    UserRolesUpdate,
    UserStatusUpdate,
)


def test_admin_user_update_accepts_valid_partial_update() -> None:
    update = AdminUserUpdate(full_name="Praful Chouraddi")

    assert update.full_name == "Praful Chouraddi"


def test_admin_user_update_normalizes_full_name() -> None:
    update = AdminUserUpdate(full_name="  Praful Chouraddi  ")

    assert update.full_name == "Praful Chouraddi"


def test_admin_user_update_rejects_empty_payload() -> None:
    with pytest.raises(ValidationError):
        AdminUserUpdate()


def test_admin_user_update_rejects_null_email() -> None:
    with pytest.raises(ValidationError):
        AdminUserUpdate(email=None)


def test_admin_user_update_rejects_whitespace_name() -> None:
    with pytest.raises(ValidationError):
        AdminUserUpdate(full_name="   ")


def test_user_status_update_accepts_boolean() -> None:
    update = UserStatusUpdate(is_active=False)

    assert update.is_active is False


def test_user_roles_update_normalizes_role_names() -> None:
    update = UserRolesUpdate(roles=["admin", "Operator"])

    assert update.roles == ["ADMIN", "OPERATOR"]


def test_user_roles_update_rejects_duplicate_roles() -> None:
    with pytest.raises(ValidationError):
        UserRolesUpdate(roles=["ADMIN", "admin"])


def test_user_roles_update_rejects_empty_roles() -> None:
    with pytest.raises(ValidationError):
        UserRolesUpdate(roles=[])


def test_user_roles_update_rejects_more_than_three_roles() -> None:
    with pytest.raises(ValidationError):
        UserRolesUpdate(
            roles=["ADMIN", "OPERATOR", "VIEWER", "CUSTOM"],
        )


def test_user_roles_update_rejects_empty_role_name() -> None:
    with pytest.raises(ValidationError):
        UserRolesUpdate(roles=["ADMIN", "  "])
