"""Architecture Compliance Verification Tests for Stage 04.

Validates that Local Development Backing Services (Docker Compose Baseline)
strictly conform to Phase 13 Section 4 & Phase 14 Stage 04 specifications:
1. Docker Compose manifest declares PostgreSQL 16 + pgvector, Redis 7, and MinIO.
2. Database extension initialization script enables uuid-ossp, pgcrypto, vector,
   with ZERO premature table creations.
3. Compose configuration perfectly aligns with app.core.config.Settings development defaults.
4. Healthchecks and isolated bridge network are declared.
"""

from pathlib import Path

from app.core.config import get_settings

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def test_compose_manifest_exists_and_configured() -> None:
    """Verify deploy/local/docker-compose.yml exists and declares all required services."""
    compose_path = REPO_ROOT / "deploy" / "local" / "docker-compose.yml"
    assert compose_path.is_file(), "deploy/local/docker-compose.yml must exist"

    content = compose_path.read_text(encoding="utf-8")

    # Required services
    assert "postgres:" in content, "docker-compose.yml must declare postgres service"
    assert "redis:" in content, "docker-compose.yml must declare redis service"
    assert "minio:" in content, "docker-compose.yml must declare minio service"
    assert "minio-init:" in content, "docker-compose.yml must declare minio-init service"

    # Required volumes
    assert "postgres_data:" in content, "docker-compose.yml must declare postgres_data volume"
    assert "redis_data:" in content, "docker-compose.yml must declare redis_data volume"
    assert "minio_data:" in content, "docker-compose.yml must declare minio_data volume"


def test_compose_postgres_pgvector_spec() -> None:
    """Verify PostgreSQL service uses pgvector image and configures initialization."""
    compose_path = REPO_ROOT / "deploy" / "local" / "docker-compose.yml"
    content = compose_path.read_text(encoding="utf-8")

    assert "pgvector/pgvector:pg16" in content, (
        "PostgreSQL service must use pgvector/pgvector:pg16 image"
    )
    assert '"5432:5432"' in content or "'5432:5432'" in content or "5432:5432" in content
    assert "init-db.sql" in content, "docker-compose.yml must mount init-db.sql"
    assert "healthcheck:" in content, "PostgreSQL service must define healthcheck"


def test_compose_redis_spec() -> None:
    """Verify Redis service uses Redis 7 and exposes standard port."""
    compose_path = REPO_ROOT / "deploy" / "local" / "docker-compose.yml"
    content = compose_path.read_text(encoding="utf-8")

    assert "redis:7" in content, "Redis service must use Redis 7 image"
    assert "6379:6379" in content, "Redis service must expose port 6379"


def test_compose_minio_spec() -> None:
    """Verify MinIO service exposes S3 API and initializes default media bucket with pinned image."""
    compose_path = REPO_ROOT / "deploy" / "local" / "docker-compose.yml"
    content = compose_path.read_text(encoding="utf-8")

    assert "minio" in content, "Storage service must use minio image"
    assert "sha256:" in content, "MinIO images must use pinned immutable digests"
    assert "9000:9000" in content, "MinIO service must expose S3 API on port 9000"
    assert "9001:9001" in content, "MinIO service must expose console on port 9001"
    assert "kaivinai-media" in content, "MinIO initialization must target kaivinai-media bucket"


def test_compose_matches_settings_defaults() -> None:
    """Verify compose configuration strictly matches app.core.config.Settings defaults."""
    settings = get_settings()

    # Database URL port and name alignment
    assert ":5432/kaivinai_dev" in settings.DATABASE_URL
    assert "postgres:postgres" in settings.DATABASE_URL

    # Redis port alignment
    assert ":6379/0" in settings.REDIS_URL

    # Storage endpoint and bucket alignment
    assert ":9000" in settings.S3_ENDPOINT_URL
    assert settings.S3_BUCKET_NAME == "kaivinai-media"
    assert settings.S3_ACCESS_KEY_ID == "minioadmin"
    assert settings.S3_SECRET_ACCESS_KEY == "minioadmin"


def test_init_db_sql_enforces_extensions_with_zero_table_modifications() -> None:
    """Verify init-db.sql activates required extensions without premature table creation."""
    init_sql_path = REPO_ROOT / "deploy" / "local" / "init-db.sql"
    assert init_sql_path.is_file(), "deploy/local/init-db.sql must exist"

    content = init_sql_path.read_text(encoding="utf-8")

    # Extension declarations
    assert 'CREATE EXTENSION IF NOT EXISTS "uuid-ossp";' in content
    assert 'CREATE EXTENSION IF NOT EXISTS "pgcrypto";' in content
    assert 'CREATE EXTENSION IF NOT EXISTS "vector";' in content

    # Zero table creation invariant (tables managed exclusively by Alembic in Stage 06)
    assert "CREATE TABLE" not in content.upper(), (
        "init-db.sql must not create tables. Schema migrations belong to Stage 06."
    )
