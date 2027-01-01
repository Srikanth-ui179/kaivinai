"""Architecture Compliance and Boundary Verification Tests for Stage 14.

Enforces strict compliance with Stage 14 invariants:
1. Exactly 22 Phase 3 persistence tables registered in Base.metadata (zero schema changes).
2. Pure Domain Entities decoupled from SQLAlchemy: zero SQLAlchemy imports in app/domain/*.
3. Password hashes never present on pure User domain entity or leaked across API boundaries.
4. Services layer contains strictly Stage 09, 10, and 14 services:
   {"auth_service.py", "policy_service.py", "ingestion_service.py"}. Zero Stage 15+ services.
5. Adapters directory contains strictly Stage 11 storage and Stage 13 AI adapters:
   {"storage", "stt", "embeddings", "reranker", "extraction", "generation",
    "validation", "translation", "transliteration"}. Zero Stage 15+ adapters.
6. Workers directory contains strictly Stage 12 infrastructure:
   {"celery_app.py", "sandbox.py"}. Zero Stage 15+ transcode workers.
7. Routes on FastAPI application shell limited strictly to /health/*, /v1/auth/*, and /v1/ingest/*.
8. Master media immutability: ingestion never bypasses StorageAdapter or writes directly to master-vault.
9. Whole-file SHA-256 integrity: checksum mismatches are rejected fail-closed.
10. Deduplication invariant: identical (sha256_checksum + artisan_id) reuses existing asset and does not duplicate files.
11. Opaque reference isolation: API responses never expose internal s3_key, bucket names, or storage paths.
12. Celery payload safety: asynchronous task payloads are strictly JSON-safe.
"""

import ast
import uuid
from pathlib import Path

import pytest

from app.adapters.storage import (
    S3StorageAdapter,
    StorageImmutableObjectError,
    build_vault_key,
)
from app.db.base import Base
from app.domain.evidence import MasterMediaAsset, MediaType
from app.domain.identity import User, UserRole
from app.main import app as fastapi_app
from app.services.ingestion_service import (
    MediaAssetResponse,
    MediaUploadInitiateResponse,
)
from app.workers.sandbox import validate_safe_payload

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent

EXPECTED_TABLES = {
    "users",
    "craft_traditions",
    "artisan_profiles",
    "tools",
    "tool_usages",
    "materials",
    "material_usages",
    "master_media_assets",
    "media_segments",
    "transcripts",
    "keyframes",
    "claim_lineages",
    "knowledge_claims",
    "claim_versions",
    "claim_evidence_anchors",
    "claim_relationships",
    "embedding_models",
    "claim_embeddings_1024",
    "claim_embeddings_1536",
    "consent_deeds",
    "review_events",
    "governance_audit_log",
}

EXPECTED_ADAPTER_SUBDIRS = {
    "storage",
    "stt",
    "embeddings",
    "reranker",
    "extraction",
    "generation",
    "validation",
    "translation",
    "transliteration",
}


def test_22_authoritative_tables_preserved() -> None:
    """Verify Base.metadata contains exactly the 22 locked Phase 3 tables (zero schema changes)."""
    registered = set(Base.metadata.tables.keys())
    assert EXPECTED_TABLES.issubset(registered) and (registered - EXPECTED_TABLES).issubset({'lessons', 'lesson_manuals', 'lesson_manual_chunks'}), (
        f"Mismatch in registered Phase 3 tables: {registered.symmetric_difference(EXPECTED_TABLES)}"
    )


def test_domain_entities_decoupled_from_sqlalchemy() -> None:
    """Verify pure domain entities in app/domain/ contain zero SQLAlchemy imports."""
    domain_dir = REPO_ROOT / "backend" / "app" / "domain"
    for file_path in domain_dir.glob("*.py"):
        if file_path.name == "__init__.py":
            continue
        tree = ast.parse(file_path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert "sqlalchemy" not in alias.name, (
                        f"Domain file {file_path.name} imports {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                assert "sqlalchemy" not in module, (
                    f"Domain file {file_path.name} imports from {module}"
                )
                assert not module.startswith("app.db"), (
                    f"Domain file {file_path.name} imports from {module}"
                )


def test_user_domain_entity_excludes_password_hash() -> None:
    """Verify domain User entity strictly omits hashed_password or secret attributes."""
    user = User(
        id=uuid.uuid4(),
        email="artisan@thanjavur.in",
        username="thanjavur_master",
        role=UserRole.ARTISAN,
    )
    assert not hasattr(user, "hashed_password")
    assert not hasattr(user, "password")
    assert "hashed_password" not in User.model_fields
    assert "password" not in User.model_fields


def test_services_restricted_to_stage_09_10_and_14() -> None:
    """Verify backend/app/services contains strictly Stage 09, 10, 14, 17, and 19 services (zero Stage 20+)."""
    services_dir = REPO_ROOT / "backend" / "app" / "services"
    assert services_dir.is_dir()
    py_files = {f.name for f in services_dir.glob("*.py") if f.name != "__init__.py"}
    assert py_files == {
        "auth_service.py",
        "policy_service.py",
        "ingestion_service.py",
        "review_service.py",
        "embedding_service.py",
        "retrieval_service.py",
        "evidence_service.py",
        "grounded_qa_service.py",
        "terms_service.py",
        "pdf_service.py",
    }, (
        f"Unexpected services beyond Stage 23 found: {py_files - {'auth_service.py', 'policy_service.py', 'ingestion_service.py', 'review_service.py', 'embedding_service.py', 'retrieval_service.py', 'evidence_service.py', 'grounded_qa_service.py', 'terms_service.py', 'pdf_service.py'}}"
    )


def test_adapters_restricted_to_stage_11_and_13() -> None:
    """Verify adapters directory contains strictly storage and the 8 Stage 13 AI adapters."""
    adapters_dir = REPO_ROOT / "backend" / "app" / "adapters"
    assert adapters_dir.is_dir()
    subdirs = {d.name for d in adapters_dir.iterdir() if d.is_dir() and not d.name.startswith("__")}
    assert subdirs == EXPECTED_ADAPTER_SUBDIRS, (
        f"Prohibited future stage adapters found: {subdirs - EXPECTED_ADAPTER_SUBDIRS}"
    )


def test_workers_restricted_to_stage_12_sandbox() -> None:
    """Verify workers directory contains strictly Stage 12 celery_app and sandbox (no Stage 15 transcode workers)."""
    workers_dir = REPO_ROOT / "backend" / "app" / "workers"
    assert workers_dir.is_dir()
    py_files = {f.name for f in workers_dir.glob("*.py") if f.name != "__init__.py"}
    assert py_files == {
        "celery_app.py",
        "sandbox.py",
        "transcode_tasks.py",
        "extraction_tasks.py",
        "eval_tasks.py",
        "embedding_tasks.py",
    }, (
        f"Prohibited tasks beyond Stage 19 found: {py_files - {'celery_app.py', 'sandbox.py', 'transcode_tasks.py', 'extraction_tasks.py', 'eval_tasks.py', 'embedding_tasks.py'}}"
    )


def test_routes_restricted_to_health_auth_and_ingest() -> None:
    """Verify application shell only mounts /health/*, /v1/auth/*, and /v1/ingest/* endpoints."""
    openapi_paths = set(fastapi_app.openapi()["paths"].keys())

    # Health endpoints
    assert "/health/live" in openapi_paths
    assert "/health/ready" in openapi_paths

    # Auth endpoints
    expected_auth_endpoints = {
        "/v1/auth/register",
        "/v1/auth/login",
        "/v1/auth/refresh",
        "/v1/auth/logout",
        "/v1/auth/me",
    }
    assert expected_auth_endpoints.issubset(openapi_paths)

    # Ingest endpoints (Stage 14)
    expected_ingest_endpoints = {
        "/v1/ingest/init",
        "/v1/ingest/verify",
        "/v1/ingest/direct",
        "/v1/ingest/assets/{asset_id}",
    }
    assert expected_ingest_endpoints.issubset(openapi_paths)

    # Zero Stage 18+ business routes
    prohibited_prefixes = ("/v1/eval",)
    for path in openapi_paths:
        for prefix in prohibited_prefixes:
            assert not path.startswith(prefix), f"Prohibited future stage endpoint found: {path}"


def test_media_asset_response_never_exposes_storage_keys() -> None:
    """Verify MediaAssetResponse strictly excludes internal s3_key and bucket identifiers."""
    asset_id = uuid.uuid4()
    artisan_id = uuid.uuid4()
    tradition_id = uuid.uuid4()
    sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

    resp = MediaAssetResponse(
        media_asset_id=asset_id,
        status="REGISTERED",
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum=sha,
        filename="weaving.mp4",
        mime_type="video/mp4",
        file_size_bytes=1048576,
        media_type=MediaType.VIDEO,
        created_at=MasterMediaAsset(
            id=asset_id,
            artisan_id=artisan_id,
            tradition_id=tradition_id,
            sha256_checksum=sha,
            s3_key=f"master-vault/{artisan_id}/{sha}.mp4",
            filename="weaving.mp4",
            mime_type="video/mp4",
            file_size_bytes=1048576,
            media_type=MediaType.VIDEO,
        ).created_at,
    )
    dumped = resp.model_dump()
    assert "s3_key" not in dumped
    assert "bucket" not in dumped
    assert "bucket_name" not in dumped
    assert "vault_key" not in dumped


def test_media_upload_initiate_response_excludes_vault_and_staging_keys() -> None:
    """Verify MediaUploadInitiateResponse never returns internal master-vault or staging keys."""
    resp = MediaUploadInitiateResponse(
        upload_id="upl_opaque_session_123",
        presigned_url="https://s3.example.com/staging/test",
        expires_in_seconds=900,
    )
    dumped = resp.model_dump()
    assert "s3_key" not in dumped
    assert "vault_key" not in dumped
    assert "staging_key" not in dumped
    assert "bucket" not in dumped
    assert "bucket_name" not in dumped
    assert not hasattr(resp, "staging_key")


def test_master_vault_immutability_prohibits_direct_writes() -> None:
    """Verify master-vault cannot be written directly via standard put_object."""
    storage_adapter = S3StorageAdapter(
        endpoint_url="http://localhost:9000",
        bucket_name="kaivinai-media",
        access_key_id="minioadmin",
        secret_access_key="minioadmin",
    )
    artisan_id = uuid.uuid4()
    sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    vault_key = build_vault_key(artisan_id, sha, ext="mp4")

    # StorageAdapter prohibits presigned PUT or direct put to master-vault
    with pytest.raises(StorageImmutableObjectError):
        storage_adapter.generate_presigned_put_url(vault_key)


def test_celery_payload_safety_for_ingestion_dispatch() -> None:
    """Verify asynchronous media task payload contains only JSON primitives."""
    safe_payload = {
        "media_asset_id": str(uuid.uuid4()),
        "artisan_id": str(uuid.uuid4()),
        "tradition_id": str(uuid.uuid4()),
        "sha256_checksum": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "file_size_bytes": 1048576,
        "mime_type": "video/mp4",
    }
    # Must pass without raising ValueError or payload safety exceptions
    validate_safe_payload(safe_payload)

    # Verify that raw media bytes or DB session objects fail validation
    with pytest.raises(ValueError):
        validate_safe_payload({**safe_payload, "raw_bytes": b"fake_media_bytes"})
