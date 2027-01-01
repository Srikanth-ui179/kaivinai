"""Authoritative strongly-typed configuration engine for Kaivinai.

Enforces fail-fast validation at startup for database, Redis, S3,
and authentication secrets across development, test, staging, and production.
"""

from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

EnvironmentType = Literal["development", "test", "staging", "production"]
LogLevelType = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
LogFormatType = Literal["json", "text"]

INSECURE_DEFAULT_SECRET = "dev-insecure-secret-key-change-in-production-min-32-chars"


class Settings(BaseSettings):
    """Authoritative platform configuration and secrets."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Application & Environment Metadata
    ENVIRONMENT: EnvironmentType = "development"
    PROJECT_NAME: str = "Kaivinai"
    VERSION: str = "0.1.0"
    DEBUG: bool = False
    API_V1_STR: str = "/v1"

    # Security & Authentication Secrets
    SECRET_KEY: str = INSECURE_DEFAULT_SECRET
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "https://kaivinai.vercel.app",
    ]

    # Google OAuth 2.0 Configuration
    GOOGLE_CLIENT_ID: str | None = None
    GOOGLE_CLIENT_SECRET: str | None = None
    GOOGLE_REDIRECT_URI: str | None = None

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: object) -> list[str]:
        if isinstance(v, str):
            if v.startswith("[") and v.endswith("]"):
                import json

                try:
                    parsed = json.loads(v)
                    if isinstance(parsed, list):
                        return [str(i) for i in parsed]
                except Exception:
                    pass
            return [i.strip() for i in v.split(",") if i.strip()]
        elif isinstance(v, list):
            return [str(i) for i in v]
        raise ValueError(f"Invalid CORS_ORIGINS format: {v}")

    # Database Configuration (PostgreSQL 16 + pgvector)
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/kaivinai_dev"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT: float = 30.0
    DB_POOL_RECYCLE: int = 1800
    DB_POOL_PRE_PING: bool = True
    DB_ECHO: bool = False

    # Redis Configuration (Celery Broker & Transient State)
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_MAX_CONNECTIONS: int = 20

    # Worker / Celery Settings
    CELERY_BROKER_URL: str | None = None
    CELERY_RESULT_BACKEND: str | None = None
    CELERY_TASK_TIME_LIMIT: int = 600
    CELERY_TASK_SOFT_TIME_LIMIT: int = 540
    CELERY_RESULT_EXPIRES: int = 3600

    # Storage Backend Selector: 's3' or 'supabase' (defaults to auto-detected)
    STORAGE_BACKEND: Literal["s3", "supabase"] | None = None

    # S3-Compatible Object Storage (MinIO / AWS S3)
    S3_ENDPOINT_URL: str = "http://localhost:9000"
    S3_BUCKET_NAME: str = "kaivinai-media"
    S3_ACCESS_KEY_ID: str | None = None
    S3_SECRET_ACCESS_KEY: str | None = None
    S3_REGION: str = "us-east-1"
    S3_USE_SSL: bool = False

    # Supabase Object Storage
    SUPABASE_URL: str | None = None
    SUPABASE_SERVICE_ROLE_KEY: str | None = None
    SUPABASE_STORAGE_BUCKET: str = "kaivinai-vault"

    @property
    def is_supabase_storage_configured(self) -> bool:
        """Check whether Supabase object storage credentials are configured."""
        return bool(self.SUPABASE_URL and self.SUPABASE_SERVICE_ROLE_KEY)

    @property
    def is_s3_storage_configured(self) -> bool:
        """Check whether S3-compatible object storage credentials are configured."""
        return bool(self.S3_ACCESS_KEY_ID and self.S3_SECRET_ACCESS_KEY)

    @property
    def is_storage_configured(self) -> bool:
        """Check whether any object storage vault (Supabase or S3) is configured."""
        return self.is_supabase_storage_configured or self.is_s3_storage_configured

    @property
    def effective_storage_backend(self) -> Literal["s3", "supabase"]:
        """Resolve effective active storage backend based on explicit choice or available credentials."""
        if self.STORAGE_BACKEND == "supabase":
            return "supabase"
        if self.STORAGE_BACKEND == "s3":
            return "s3"
        if self.is_supabase_storage_configured:
            return "supabase"
        return "s3"

    # Observability & Logging
    LOG_LEVEL: LogLevelType = "INFO"
    LOG_FORMAT: LogFormatType = "json"

    # Grounded Q&A Generation Provider Settings
    GENERATION_PROVIDER: Literal["mock", "gemini"] = "mock"
    GEMINI_API_KEY: str | None = None
    GOOGLE_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-3.8-flash"
    GEMINI_TIMEOUT_SECONDS: float = 30.0

    # Default embedding dimension matches the 1024-dim pgvector tables (claim_embeddings_1024, lesson_manual_chunks).
    EMBEDDING_PROVIDER: Literal["mock", "gemini"] = "mock"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    EMBEDDING_DIMENSION: int = 1024

    # Grounded Q&A Validation Provider Settings
    VALIDATION_PROVIDER: Literal["mock", "deterministic"] = "deterministic"

    @property
    def effective_gemini_api_key(self) -> str | None:
        """Resolve effective Gemini API key checking GEMINI_API_KEY then GOOGLE_API_KEY."""
        import os

        return (
            self.GEMINI_API_KEY
            or self.GOOGLE_API_KEY
            or os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GOOGLE_API_KEY")
        )

    @property
    def is_gemini_configured(self) -> bool:
        """Check whether Gemini API credentials are configured."""
        return bool(self.effective_gemini_api_key)

    @model_validator(mode="after")
    def validate_environment_and_fail_fast(self) -> "Settings":
        """Enforce fail-fast security constraints and driver requirements."""
        # Enforce async driver for PostgreSQL
        if self.DATABASE_URL.startswith("postgresql://"):
            raise ValueError(
                "DATABASE_URL must specify an async driver: 'postgresql+asyncpg://...'"
            )

        # Fall back Celery URLs to REDIS_URL if not explicitly specified
        if self.CELERY_BROKER_URL is None:
            self.CELERY_BROKER_URL = self.REDIS_URL
        if self.CELERY_RESULT_BACKEND is None:
            self.CELERY_RESULT_BACKEND = self.REDIS_URL

        # Fall back development S3 credentials to default MinIO credentials
        if self.ENVIRONMENT == "development":
            if self.S3_ACCESS_KEY_ID is None:
                self.S3_ACCESS_KEY_ID = "minioadmin"
            if self.S3_SECRET_ACCESS_KEY is None:
                self.S3_SECRET_ACCESS_KEY = "minioadmin"

        # Strict fail-fast validations for Staging and Production
        if self.ENVIRONMENT in ("staging", "production"):
            if self.DEBUG:
                raise ValueError(f"DEBUG mode must be False in '{self.ENVIRONMENT}' environment")

            if self.SECRET_KEY == INSECURE_DEFAULT_SECRET or len(self.SECRET_KEY) < 32:
                raise ValueError(
                    f"SECRET_KEY must be a secure random string of at least 32 characters in '{self.ENVIRONMENT}'"
                )

            # S3 credentials: if provided, reject default MinIO credentials and enforce complete pair
            if self.S3_ACCESS_KEY_ID == "minioadmin" or self.S3_SECRET_ACCESS_KEY == "minioadmin":
                raise ValueError(
                    f"Default MinIO credentials are prohibited in '{self.ENVIRONMENT}'"
                )

            if bool(self.S3_ACCESS_KEY_ID) != bool(self.S3_SECRET_ACCESS_KEY):
                raise ValueError(
                    f"Both S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY must be provided if object storage is configured in '{self.ENVIRONMENT}'"
                )

            if bool(self.SUPABASE_URL) != bool(self.SUPABASE_SERVICE_ROLE_KEY):
                raise ValueError(
                    f"Both SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be provided if Supabase storage is configured in '{self.ENVIRONMENT}'"
                )

            if "postgres:postgres" in self.DATABASE_URL:
                raise ValueError(
                    f"Default PostgreSQL credentials (postgres:postgres) are prohibited in '{self.ENVIRONMENT}'"
                )

            if self.GENERATION_PROVIDER == "gemini" and not self.is_gemini_configured:
                raise ValueError(
                    f"GEMINI_API_KEY (or GOOGLE_API_KEY) must be provided when GENERATION_PROVIDER is 'gemini' in '{self.ENVIRONMENT}'"
                )

        return self


@lru_cache
def get_settings() -> Settings:
    """Return a cached singleton instance of Settings."""
    return Settings()
