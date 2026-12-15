from unittest.mock import MagicMock

from sqlalchemy.dialects import postgresql

from cloudops.repositories.auth import (
    get_refresh_token_session_by_hash,
    get_refresh_token_session_by_hash_unlocked,
)


def test_get_refresh_token_session_by_hash_unlocked_does_not_lock():
    db = MagicMock()
    db.scalar.return_value = None

    result = get_refresh_token_session_by_hash_unlocked(
        db,
        "test-token-hash",
    )

    assert result is None

    statement = db.scalar.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "FROM refresh_token_sessions" in sql
    assert "FOR UPDATE" not in sql
    assert "test-token-hash" in compiled.params.values()


def test_get_refresh_token_session_by_hash_uses_for_update():
    db = MagicMock()
    db.scalar.return_value = None

    result = get_refresh_token_session_by_hash(
        db,
        "test-token-hash",
    )

    assert result is None

    statement = db.scalar.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "FROM refresh_token_sessions" in sql
    assert "FOR UPDATE" in sql
    assert "test-token-hash" in compiled.params.values()
    assert statement.get_execution_options()["populate_existing"] is True
