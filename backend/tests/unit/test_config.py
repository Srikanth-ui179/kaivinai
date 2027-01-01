"""Unit tests for authoritative typed configuration and fail-fast validation."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings


def test_default_development_settings() -> None:
    """Verify that development default settings initialize cleanly."""
    settings = Settings()
    assert settings.ENVIRONMENT == "development"
    assert settings.PROJECT_NAME == "Kaivinai"
    assert settings.DEBUG is False
    assert "postgresql+asyncpg://" in settings.DATABASE_URL
    assert settings.REDIS_URL == "redis://localhost:6379/0"
    assert settings.CELERY_BROKER_URL == settings.REDIS_URL
    assert settings.CELERY_RESULT_BACKEND == settings.REDIS_URL
    assert settings.S3_BUCKET_NAME == "kaivinai-media"


def test_custom_environment_overrides() -> None:
    """Verify that settings can be customized via constructor parameters."""
    settings = Settings(
        ENVIRONMENT="test",
        PROJECT_NAME="Custom Kaivinai",
        DEBUG=True,
        DB_POOL_SIZE=5,
    )
    assert settings.ENVIRONMENT == "test"
    assert settings.PROJECT_NAME == "Custom Kaivinai"
    assert settings.DEBUG is True
    assert settings.DB_POOL_SIZE == 5


def test_production_fail_fast_on_insecure_default_secret() -> None:
    """Verify fail-fast rejection when production uses default insecure secret."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            ENVIRONMENT="production",
            S3_ACCESS_KEY_ID="prod-key",
            S3_SECRET_ACCESS_KEY="prod-secret",
            DATABASE_URL="postgresql+asyncpg://prod_user:strong_pass@db.internal:5432/kaivinai_prod",
        )
    assert "SECRET_KEY must be a secure random string" in str(exc_info.value)


def test_production_fail_fast_on_short_secret() -> None:
    """Verify fail-fast rejection when production secret is under 32 characters."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="short-secret-under-32-chars",
            S3_ACCESS_KEY_ID="prod-key",
            S3_SECRET_ACCESS_KEY="prod-secret",
            DATABASE_URL="postgresql+asyncpg://prod_user:strong_pass@db.internal:5432/kaivinai_prod",
        )
    assert "SECRET_KEY must be a secure random string" in str(exc_info.value)


def test_production_fail_fast_on_debug_mode() -> None:
    """Verify fail-fast rejection when DEBUG is True in production."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            ENVIRONMENT="production",
            DEBUG=True,
            SECRET_KEY="a" * 32,
            S3_ACCESS_KEY_ID="prod-key",
            S3_SECRET_ACCESS_KEY="prod-secret",
            DATABASE_URL="postgresql+asyncpg://prod_user:strong_pass@db.internal:5432/kaivinai_prod",
        )
    assert "DEBUG mode must be False in 'production' environment" in str(exc_info.value)


def test_production_fail_fast_on_minio_default_credentials() -> None:
    """Verify fail-fast rejection when production retains default MinIO credentials."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="a" * 32,
            S3_ACCESS_KEY_ID="minioadmin",
            S3_SECRET_ACCESS_KEY="minioadmin",
            DATABASE_URL="postgresql+asyncpg://prod_user:strong_pass@db.internal:5432/kaivinai_prod",
        )
    assert "Default MinIO credentials are prohibited" in str(exc_info.value)


def test_production_fail_fast_on_default_postgres_credentials() -> None:
    """Verify fail-fast rejection when production retains default postgres:postgres credentials."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="a" * 32,
            S3_ACCESS_KEY_ID="prod-key",
            S3_SECRET_ACCESS_KEY="prod-secret",
            DATABASE_URL="postgresql+asyncpg://postgres:postgres@db.internal:5432/kaivinai_prod",
        )
    assert "Default PostgreSQL credentials (postgres:postgres) are prohibited" in str(
        exc_info.value
    )


def test_production_valid_configuration() -> None:
    """Verify that a compliant production configuration validates cleanly."""
    settings = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        SECRET_KEY="production-secure-random-token-32-chars-long",
        S3_ENDPOINT_URL="https://s3.ap-south-1.amazonaws.com",
        S3_ACCESS_KEY_ID="prod-access-key-id-1234",
        S3_SECRET_ACCESS_KEY="prod-secret-access-key-5678",
        DATABASE_URL="postgresql+asyncpg://kaivinai_app:complex_db_pass_99@db.internal:5432/kaivinai_prod",
        REDIS_URL="redis://:strong_redis_pwd@redis.internal:6379/0",
    )
    assert settings.ENVIRONMENT == "production"
    assert settings.DEBUG is False
    assert settings.SECRET_KEY == "production-secure-random-token-32-chars-long"
    assert settings.S3_ACCESS_KEY_ID == "prod-access-key-id-1234"


def test_database_url_sync_driver_rejected() -> None:
    """Verify that synchronous postgresql driver without asyncpg is rejected."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(DATABASE_URL="postgresql://user:pass@localhost:5432/mydb")
    assert "DATABASE_URL must specify an async driver" in str(exc_info.value)


def test_get_settings_caching() -> None:
    """Verify that get_settings() returns a cached singleton instance."""
    s1 = get_settings()
    s2 = get_settings()
    assert s1 is s2


def test_cors_origins_parsing_comma_separated() -> None:
    """Verify that CORS_ORIGINS parses comma-separated strings with whitespace."""
    settings = Settings(
        CORS_ORIGINS="https://kaivinai.vercel.app, http://localhost:3000, https://custom.domain.com ",  # type: ignore[arg-type]
    )
    assert settings.CORS_ORIGINS == [
        "https://kaivinai.vercel.app",
        "http://localhost:3000",
        "https://custom.domain.com",
    ]


def test_cors_origins_parsing_json_array() -> None:
    """Verify that CORS_ORIGINS parses JSON array strings."""
    settings = Settings(
        CORS_ORIGINS='["https://kaivinai.vercel.app", "http://localhost:3000"]',  # type: ignore[arg-type]
    )
    assert settings.CORS_ORIGINS == [
        "https://kaivinai.vercel.app",
        "http://localhost:3000",
    ]


def test_managed_stack_production_configuration_validates() -> None:
    """Verify that a compliant managed stack configuration (Supabase, Upstash, Cloudflare R2) validates."""
    settings = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        SECRET_KEY="production-secure-random-token-32-chars-long",
        CORS_ORIGINS=["https://kaivinai.vercel.app"],
        # Supabase asyncpg direct/pooler URL
        DATABASE_URL="postgresql+asyncpg://postgres.projectref:strong_supabase_pass@aws-0-ap-south-1.pooler.supabase.com:5432/postgres",
        # Upstash rediss:// TLS URL
        REDIS_URL="rediss://default:upstash_token_xyz@delicate-cricket-12345.upstash.io:6379",
        # Cloudflare R2 S3-compatible configuration
        S3_ENDPOINT_URL="https://abcdef1234567890.r2.cloudflarestorage.com",
        S3_BUCKET_NAME="kaivinai-vault-production",
        S3_ACCESS_KEY_ID="r2_access_key_id_9876",
        S3_SECRET_ACCESS_KEY="r2_secret_access_key_54321",
        S3_REGION="auto",
        S3_USE_SSL=True,
    )
    assert settings.ENVIRONMENT == "production"
    assert settings.REDIS_URL.startswith("rediss://")
    assert settings.CELERY_BROKER_URL == settings.REDIS_URL
    assert settings.S3_REGION == "auto"
    assert settings.S3_USE_SSL is True
    assert settings.is_storage_configured is True


def test_production_unconfigured_storage_validates() -> None:
    """Verify production starts cleanly on free tier without external S3 credentials."""
    settings = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        SECRET_KEY="production-secure-random-token-32-chars-long",
        DATABASE_URL="postgresql+asyncpg://prod_user:strong_pass@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres",
        REDIS_URL="rediss://default:upstash_token@redis.upstash.io:6379",
        S3_ACCESS_KEY_ID=None,
        S3_SECRET_ACCESS_KEY=None,
    )
    assert settings.ENVIRONMENT == "production"
    assert settings.S3_ACCESS_KEY_ID is None
    assert settings.S3_SECRET_ACCESS_KEY is None
    assert settings.is_storage_configured is False


def test_production_fail_fast_on_partial_storage_credentials() -> None:
    """Verify production fails fast if only one of S3 access key / secret is provided."""
    # Only access key provided
    with pytest.raises(ValidationError) as exc_info1:
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="production-secure-random-token-32-chars-long",
            DATABASE_URL="postgresql+asyncpg://prod_user:strong_pass@db.internal:5432/kaivinai_prod",
            S3_ACCESS_KEY_ID="only-access-key",
            S3_SECRET_ACCESS_KEY=None,
        )
    assert "Both S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY must be provided" in str(exc_info1.value)

    # Only secret key provided
    with pytest.raises(ValidationError) as exc_info2:
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="production-secure-random-token-32-chars-long",
            DATABASE_URL="postgresql+asyncpg://prod_user:strong_pass@db.internal:5432/kaivinai_prod",
            S3_ACCESS_KEY_ID=None,
            S3_SECRET_ACCESS_KEY="only-secret-key",
        )
    assert "Both S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY must be provided" in str(exc_info2.value)


def test_development_defaults_retain_minio_credentials() -> None:
    """Verify development defaults retain minioadmin credentials for local docker-compose."""
    settings = Settings(ENVIRONMENT="development")
    assert settings.S3_ACCESS_KEY_ID == "minioadmin"
    assert settings.S3_SECRET_ACCESS_KEY == "minioadmin"
    assert settings.is_storage_configured is True


def test_supabase_storage_configuration() -> None:
    """Verify Supabase Storage configuration and backend resolution."""
    settings = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        SECRET_KEY="production-secure-random-token-32-chars-long",
        DATABASE_URL="postgresql+asyncpg://prod_user:strong_pass@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres",
        REDIS_URL="rediss://default:token@redis.upstash.io:6379",
        S3_ACCESS_KEY_ID=None,
        S3_SECRET_ACCESS_KEY=None,
        SUPABASE_URL="https://yojxslilnlczdplruqmh.supabase.co",
        SUPABASE_SERVICE_ROLE_KEY="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.test-service-key",
        SUPABASE_STORAGE_BUCKET="kaivinai-vault",
    )
    assert settings.is_supabase_storage_configured is True
    assert settings.is_s3_storage_configured is False
    assert settings.is_storage_configured is True
    assert settings.effective_storage_backend == "supabase"
    assert settings.SUPABASE_STORAGE_BUCKET == "kaivinai-vault"


def test_production_fail_fast_on_partial_supabase_credentials() -> None:
    """Verify production fails fast if only one of SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY is provided."""
    # Only URL provided
    with pytest.raises(ValidationError) as exc_info1:
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="production-secure-random-token-32-chars-long",
            DATABASE_URL="postgresql+asyncpg://prod_user:strong_pass@db.internal:5432/kaivinai_prod",
            S3_ACCESS_KEY_ID=None,
            S3_SECRET_ACCESS_KEY=None,
            SUPABASE_URL="https://yojxslilnlczdplruqmh.supabase.co",
            SUPABASE_SERVICE_ROLE_KEY=None,
        )
    assert "Both SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be provided" in str(
        exc_info1.value
    )

    # Only service role key provided
    with pytest.raises(ValidationError) as exc_info2:
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="production-secure-random-token-32-chars-long",
            DATABASE_URL="postgresql+asyncpg://prod_user:strong_pass@db.internal:5432/kaivinai_prod",
            S3_ACCESS_KEY_ID=None,
            S3_SECRET_ACCESS_KEY=None,
            SUPABASE_URL=None,
            SUPABASE_SERVICE_ROLE_KEY="service-role-secret",
        )
    assert "Both SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be provided" in str(
        exc_info2.value
    )
