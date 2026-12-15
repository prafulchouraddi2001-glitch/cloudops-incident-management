from datetime import UTC
from unittest.mock import MagicMock
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from cloudops.repositories.user import (
    get_roles_by_names,
    get_user_by_id,
    get_user_roles_by_ids,
    list_users,
    lock_user_by_id,
    replace_user_roles,
)


def test_get_user_by_id():
    db = MagicMock()
    user_id = uuid4()
    expected_user = MagicMock()

    db.get.return_value = expected_user

    result = get_user_by_id(db, user_id)

    assert result is expected_user
    db.get.assert_called_once()

def test_lock_user_by_id_uses_for_update():
    db = MagicMock()
    user_id = uuid4()
    expected_user = MagicMock()

    db.scalar.return_value = expected_user

    result = lock_user_by_id(db, user_id)

    assert result is expected_user

    statement = db.scalar.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "FROM users" in sql
    assert "FOR UPDATE" in sql
    assert user_id in compiled.params.values()
    assert statement.get_execution_options()["populate_existing"] is True

def test_list_users_with_active_filter_and_pagination():
    db = MagicMock()
    db.scalar.return_value = 5
    db.scalars.return_value.all.return_value = []

    result, total = list_users(
        db=db,
        limit=25,
        offset=10,
        is_active=True,
    )

    assert result == []
    assert total == 5

    count_statement = db.scalar.call_args.args[0]
    count_sql = str(count_statement.compile(dialect=postgresql.dialect()))

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "users.is_active IS true" in count_sql
    assert "users.is_active IS true" in sql
    assert "ORDER BY users.created_at DESC, users.id DESC" in sql
    assert "LIMIT" in sql
    assert "OFFSET" in sql

    assert 25 in compiled.params.values()
    assert 10 in compiled.params.values()


def test_list_users_with_search_filter():
    db = MagicMock()
    db.scalar.return_value = 2
    db.scalars.return_value.all.return_value = []

    list_users(
        db=db,
        limit=20,
        offset=0,
        search="Praful",
    )

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "users.email ILIKE" in sql
    assert "users.full_name ILIKE" in sql
    assert any(
        "Praful" in str(value)
        for value in compiled.params.values()
    )


def test_list_users_ignores_whitespace_only_search():
    db = MagicMock()
    db.scalar.return_value = 3
    db.scalars.return_value.all.return_value = []

    list_users(
        db=db,
        limit=20,
        offset=0,
        search="   ",
    )

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "ILIKE" not in sql


def test_list_users_escapes_search_wildcards():
    db = MagicMock()
    db.scalar.return_value = 0
    db.scalars.return_value.all.return_value = []

    list_users(
        db=db,
        limit=20,
        offset=0,
        search="user_100%",
    )

    statement = db.scalars.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())

    assert any(
        r"user\_100\%" in str(value)
        for value in compiled.params.values()
    )


def test_get_user_roles_by_ids():
    db = MagicMock()
    user_id = uuid4()

    db.execute.return_value = [
        (user_id, "ADMIN"),
        (user_id, "OPERATOR"),
    ]

    result = get_user_roles_by_ids(db, [user_id])

    assert result == {
        user_id: ["ADMIN", "OPERATOR"],
    }


def test_get_user_roles_by_ids_returns_empty_for_empty_input():
    db = MagicMock()

    result = get_user_roles_by_ids(db, [])

    assert result == {}
    db.execute.assert_not_called()

def test_lock_admin_role_uses_for_update():
    db = MagicMock()
    db.scalar.return_value = None

    from cloudops.repositories.user import lock_admin_role

    result = lock_admin_role(db)

    assert result is None

    statement = db.scalar.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "FROM roles" in sql
    assert "roles.name =" in sql
    assert "FOR UPDATE" in sql
    assert "ADMIN" in compiled.params.values()


def test_count_active_admins_uses_role_and_active_user_filters():
    db = MagicMock()
    db.scalar.return_value = 2

    from cloudops.repositories.user import count_active_admins

    result = count_active_admins(db)

    assert result == 2

    statement = db.scalar.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "JOIN user_roles" in sql
    assert "JOIN roles" in sql
    assert "roles.name =" in sql
    assert "users.is_active IS true" in sql
    assert "ADMIN" in compiled.params.values()

def test_get_roles_by_names():
    db = MagicMock()

    admin_role = MagicMock()
    admin_role.name = "ADMIN"

    operator_role = MagicMock()
    operator_role.name = "OPERATOR"

    db.scalars.return_value.all.return_value = [
        admin_role,
        operator_role,
    ]

    result = get_roles_by_names(
        db,
        ["ADMIN", "OPERATOR"],
    )

    assert result == {
        "ADMIN": admin_role,
        "OPERATOR": operator_role,
    }


def test_get_roles_by_names_returns_empty_for_empty_input():
    db = MagicMock()

    result = get_roles_by_names(db, [])

    assert result == {}
    db.scalars.assert_not_called()


def test_replace_user_roles_deletes_existing_assignments():
    db = MagicMock()

    user_id = uuid4()
    role_ids = [uuid4(), uuid4()]

    replace_user_roles(db, user_id, role_ids)

    delete_statement = db.execute.call_args.args[0]
    compiled = delete_statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "DELETE FROM user_roles" in sql
    assert "user_roles.user_id =" in sql
    assert user_id in compiled.params.values()

    assert db.add_all.called
    assert len(db.add_all.call_args.args[0]) == 2
    db.flush.assert_called_once()
    db.commit.assert_not_called()

def test_revoke_user_refresh_sessions_updates_only_active_sessions():
    from datetime import datetime

    from cloudops.repositories.user import revoke_user_refresh_sessions

    db = MagicMock()
    user_id = uuid4()
    revoked_at = datetime(2026, 12, 13, tzinfo=UTC)

    revoke_user_refresh_sessions(db, user_id, revoked_at)

    statement = db.execute.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "UPDATE refresh_token_sessions SET revoked_at=" in sql
    assert "refresh_token_sessions.user_id =" in sql
    assert "refresh_token_sessions.revoked_at IS NULL" in sql
    assert user_id in compiled.params.values()
    assert revoked_at in compiled.params.values()

    db.commit.assert_not_called()