from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "CloudOps"
    app_env: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    database_url: str
    redis_url: str = "redis://localhost:6379/0"

    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_production_security(self):
        environment = self.app_env.strip().lower()
        supported_environments = {
            "development",
            "test",
            "staging",
            "production",
        }

        if environment not in supported_environments:
            raise ValueError("APP_ENV must be one of: development, test, staging, production")

        if environment != "production":
            return self

        if self.debug:
            raise ValueError("DEBUG must be false in production")

        if self.jwt_algorithm != "HS256":
            raise ValueError("JWT_ALGORITHM must be HS256 in production")

        secret = self.jwt_secret_key

        if len(secret.encode("utf-8")) < 32:
            raise ValueError("JWT_SECRET_KEY must contain at least 32 bytes in production")

        insecure_secrets = {
            "change_me",
            "replace_with_a_secure_random_secret",
            "secret",
            "test-secret",
            "your-secret-key",
            "changeme",
        }

        if secret.strip().lower() in insecure_secrets:
            raise ValueError("JWT_SECRET_KEY must not use a known placeholder in production")

        return self

    # Email notifications
    smtp_host: str = "localhost"
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_sender_email: str = "no-reply@cloudops.local"
    smtp_use_tls: bool = True
    smtp_timeout_seconds: int = 10

    # Notification delivery
    notification_max_attempts: int = 5
    notification_retry_delay_seconds: int = 60
    notification_batch_size: int = 100
    notification_lease_seconds: int = 60

    # External alert ingestion rate limiting
    alert_ingestion_rate_limit_requests: int = 60
    alert_ingestion_rate_limit_window_seconds: int = 60


@lru_cache
def get_settings() -> Settings:
    return Settings()
