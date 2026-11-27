"""Application configuration loaded from environment variables.

Secrets are never hard-coded. In production, startup fails fast with a clear
message if a required value is missing or obviously insecure.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_SECRETS = {"", "change-me", "changeme", "secret", "dev-secret-change-me"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Application
    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "Flyer Worldwide Express CRM"
    frontend_base_url: str = "http://localhost:3000"
    backend_base_url: str = "http://localhost:8000"
    log_level: str = "INFO"
    log_json: bool = True

    # Database
    database_url: str = Field(default="postgresql+psycopg://flyer:flyer_dev_only@127.0.0.1:54329/flyer")
    database_pool_size: int = 10
    database_max_overflow: int = 10

    # Auth
    auth_secret_key: str = "dev-secret-change-me"
    auth_access_token_minutes: int = 15
    auth_refresh_token_days: int = 7
    auth_cookie_secure: bool = False
    auth_cookie_domain: str | None = None
    auth_max_failed_logins: int = 5
    auth_lockout_minutes: int = 15
    password_reset_token_minutes: int = 30
    portal_invite_token_hours: int = 72

    # CORS (only needed if frontend is served from a different origin)
    cors_allowed_origins: str = ""

    # Rate limiting
    redis_url: str | None = None
    rate_limit_login_per_minute: int = 10
    rate_limit_public_tracking_per_minute: int = 30
    rate_limit_public_enquiry_per_hour: int = 10

    # Object storage
    storage_backend: Literal["local", "s3"] = "local"
    storage_local_path: str = "./var/storage"
    s3_endpoint_url: str | None = None
    s3_region: str = "auto"
    s3_bucket: str | None = None
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    upload_max_bytes: int = 15 * 1024 * 1024
    signed_url_seconds: int = 300

    # Email
    email_provider: Literal["console", "smtp", "disabled"] = "console"
    email_from: str = "Flyer Worldwide Express <no-reply@example.invalid>"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = True

    # SMS / WhatsApp (not implemented; placeholder for provider adapters)
    sms_provider: Literal["disabled"] = "disabled"

    # Carriers
    carrier_fixture_adapter_enabled: bool = False  # dev/test only; never enable in production

    # Optional AI assistant
    ai_assistant_enabled: bool = False
    ai_provider: Literal["none", "anthropic"] = "none"
    ai_api_key: str | None = None
    ai_model: str = "claude-sonnet-5-5"
    ai_allow_customer_data_external: bool = False

    # Background worker
    worker_poll_seconds: int = 15
    tracking_sync_interval_minutes: int = 60

    @field_validator("database_url")
    @classmethod
    def _db_driver(cls, v: str) -> str:
        if v.startswith("postgresql://"):
            v = v.replace("postgresql://", "postgresql+psycopg://", 1)
        return v

    @model_validator(mode="after")
    def _production_guards(self) -> "Settings":
        if self.app_env in ("production", "staging"):
            problems = []
            if self.auth_secret_key in INSECURE_SECRETS or len(self.auth_secret_key) < 32:
                problems.append("AUTH_SECRET_KEY must be a random value of at least 32 characters")
            if not self.auth_cookie_secure:
                problems.append("AUTH_COOKIE_SECURE must be true (HTTPS only)")
            if "flyer_dev_only" in self.database_url:
                problems.append("DATABASE_URL uses the development password")
            if self.carrier_fixture_adapter_enabled:
                problems.append("CARRIER_FIXTURE_ADAPTER_ENABLED must be false outside development")
            if self.storage_backend == "s3" and not (self.s3_bucket and self.s3_access_key_id and self.s3_secret_access_key):
                problems.append("S3_BUCKET / S3_ACCESS_KEY_ID / S3_SECRET_ACCESS_KEY are required for STORAGE_BACKEND=s3")
            if self.email_provider == "smtp" and not self.smtp_host:
                problems.append("SMTP_HOST is required when EMAIL_PROVIDER=smtp")
            if problems:
                raise ValueError("Invalid production configuration: " + "; ".join(problems))
        if self.ai_assistant_enabled and self.ai_provider == "anthropic" and not self.ai_api_key:
            raise ValueError("AI_API_KEY is required when AI_PROVIDER=anthropic")
        return self

    @property
    def is_production(self) -> bool:
        return self.app_env in ("production", "staging")

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
