import pytest
from pydantic import ValidationError

from cloudops.core.config import Settings


@pytest.fixture
def production_settings():
    return {
        "database_url": "postgresql+psycopg://test:test@localhost/test",
        "jwt_secret_key": "a" * 64,
        "app_env": "production",
        "debug": False,
        "_env_file": None,
    }


def test_valid_production_configuration_is_accepted(production_settings):
    settings = Settings(**production_settings)

    assert settings.app_env == "production"
    assert settings.debug is False
    assert settings.jwt_algorithm == "HS256"


@pytest.mark.parametrize(
    "overrides",
    [
        {"jwt_secret_key": "short-secret"},
        {"jwt_secret_key": "replace_with_a_secure_random_secret"},
        {"jwt_algorithm": "HS512"},
        {"debug": True},
    ],
)
def test_insecure_production_configuration_is_rejected(
    production_settings,
    overrides,
):
    with pytest.raises(ValidationError):
        Settings(**(production_settings | overrides))


def test_production_environment_is_case_insensitive(production_settings):
    settings = Settings(**(production_settings | {"app_env": "Production"}))

    assert settings.app_env == "Production"


def test_development_configuration_preserves_existing_behavior(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)

    settings = Settings(
        database_url="postgresql+psycopg://test:test@localhost/test",
        jwt_secret_key="test-secret",
        jwt_algorithm="HS512",
        debug=True,
        _env_file=None,
    )

    assert settings.app_env == "development"
    assert settings.jwt_secret_key == "test-secret"
    assert settings.jwt_algorithm == "HS512"
    assert settings.debug is True


@pytest.mark.parametrize(
    "environment",
    ["development", "test", "staging", "production"],
)
def test_supported_application_environments_are_accepted(
    production_settings,
    environment,
):
    settings = Settings(**(production_settings | {"app_env": environment}))

    assert settings.app_env == environment


@pytest.mark.parametrize(
    "environment",
    ["", "testing", "prod", "local", "invalid"],
)
def test_unsupported_application_environments_are_rejected(
    production_settings,
    environment,
):
    with pytest.raises(ValidationError, match="APP_ENV must be one of"):
        Settings(**(production_settings | {"app_env": environment}))
