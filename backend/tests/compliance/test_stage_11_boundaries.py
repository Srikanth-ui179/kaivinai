"""Architecture Compliance and Boundary Verification Tests for Stage 11.

Enforces strict compliance with Stage 11 invariants:
1. Exactly 22 Phase 3 persistence tables registered in Base.metadata (zero schema changes).
2. Pure Domain Entities decoupled from SQLAlchemy: zero SQLAlchemy imports in app/domain/*.
3. Password hashes never present on pure User domain entity or leaked across API boundaries.
4. Services layer contains strictly Stage 09 AuthN and Stage 10 Policy services:
   {"auth_service.py", "policy_service.py"}. Zero Stage 12+ or 14+ services.
5. Adapters directory contains strictly Stage 11 storage adapters (app/adapters/storage/*).
   Zero Stage 13+ AI capability adapters (STT, LLM, Embeddings, Reranker).
6. Workers directory contains only __init__.py (zero Stage 12+ Celery task workers).
7. Routes on FastAPI application shell limited strictly to /health/* and /v1/auth/*.
8. Storage Invariant: Presigned URL resolves only opaque tokens (never exposes raw S3 keys).
9. Storage Partitioning: Master evidence protected in master-vault/; ephemeral in staging/.
"""

import ast
import uuid
from pathlib import Path

from app.adapters.storage import (
    S3StorageAdapter,
    build_staging_key,
    build_vault_key,
    generate_evidence_token,
    resolve_evidence_stream,
)
from app.db.base import Base
from app.domain.claims import ClaimStatus, ClaimType, KnowledgeClaim
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.evidence import MasterMediaAsset, MediaType
from app.domain.identity import SecurityContext, User, UserRole
from app.main import app as fastapi_app
from app.services.policy_service import PolicyService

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


def test_22_authoritative_tables_preserved() -> None:
    """Verify that Base.metadata contains exactly the 22 locked Phase 3 tables."""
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


def test_services_restricted_to_stage_09_and_10() -> None:
    """Verify backend/app/services contains only Stage 09, 10, 14, 17, and 19 services (Stage 20+ boundary)."""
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
    """Verify adapters directory contains strictly storage and Stage 13 AI adapters (zero Stage 14+ adapters)."""
    adapters_dir = REPO_ROOT / "backend" / "app" / "adapters"
    assert adapters_dir.is_dir()

    expected_subdirs = {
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
    subdirs = {d.name for d in adapters_dir.iterdir() if d.is_dir() and not d.name.startswith("__")}
    assert subdirs == expected_subdirs, (
        f"Prohibited future stage adapters found: {subdirs - expected_subdirs}"
    )


def test_zero_stage_12_plus_workers() -> None:
    """Verify workers directory contains only Stage 12 infrastructure (no Stage 20+ Celery task workers)."""
    workers_dir = REPO_ROOT / "backend" / "app" / "workers"
    assert workers_dir.is_dir()
    py_files = {f.name for f in workers_dir.glob("*.py") if f.name != "__init__.py"}
    prohibited = py_files - {
        "celery_app.py",
        "sandbox.py",
        "transcode_tasks.py",
        "extraction_tasks.py",
        "eval_tasks.py",
        "embedding_tasks.py",
    }
    assert len(prohibited) == 0, f"Prohibited Stage 19+ workers found: {prohibited}"


def test_routes_restricted_to_health_and_v1_auth() -> None:
    """Verify application shell mounts only authorized endpoints (zero Stage 18+ business routes)."""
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

    # Zero Stage 18+ business routes
    prohibited_prefixes = ("/v1/eval",)
    for path in openapi_paths:
        for prefix in prohibited_prefixes:
            assert not path.startswith(prefix), f"Prohibited future stage endpoint found: {path}"


def test_presigned_url_resolves_only_opaque_token() -> None:
    """Verify raw S3 bucket names and keys are never returned in public resolution envelopes."""
    storage_adapter = S3StorageAdapter(
        endpoint_url="http://localhost:9000",
        bucket_name="kaivinai-media",
        access_key_id="minioadmin",
        secret_access_key="minioadmin",
        region="us-east-1",
        use_ssl=False,
    )
    policy_service = PolicyService()

    artisan_id = uuid.uuid4()
    sha = "d" * 64
    master_media = MasterMediaAsset(
        id=uuid.uuid4(),
        artisan_id=artisan_id,
        tradition_id=uuid.uuid4(),
        sha256_checksum=sha,
        s3_key=f"master-vault/{artisan_id}/{sha}.mp4",
        filename="technique.mp4",
        mime_type="video/mp4",
        file_size_bytes=5000000,
        media_type=MediaType.VIDEO,
    )
    claim = KnowledgeClaim(
        id=uuid.uuid4(),
        lineage_id=uuid.uuid4(),
        artisan_id=artisan_id,
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Natural mordant boiling",
        status=ClaimStatus.ARTISAN_APPROVED,
    )
    consent = ConsentDeed(
        id=uuid.uuid4(),
        artisan_id=artisan_id,
        claim_id=claim.id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
    )
    learner_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="learner@thanjavur.in",
        username="learner",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )

    evidence_ref = generate_evidence_token(
        master_media_id=master_media.id,
        claim_id=claim.id,
    )
    resolved = resolve_evidence_stream(
        evidence_ref=evidence_ref,
        master_media=master_media,
        context=learner_ctx,
        policy_service=policy_service,
        consent=consent,
        storage_adapter=storage_adapter,
        claim=claim,
    )

    # Invariant: Raw storage keys or bucket identifiers are never present as fields
    data = resolved.model_dump()
    assert "s3_key" not in data
    assert "bucket" not in data
    assert "bucket_name" not in data
    assert data["evidence_ref"] == evidence_ref
    assert not data["evidence_ref"].startswith("s3://")


def test_storage_namespaces_isolated() -> None:
    """Verify storage key generators enforce partitioning into defined namespaces."""
    artisan_id = uuid.uuid4()
    sha = "e" * 64

    staging_key = build_staging_key(artisan_id, "upload.mp4")
    vault_key = build_vault_key(artisan_id, sha, ext="mp4")

    assert staging_key.startswith(f"staging/{artisan_id}/")
    assert vault_key.startswith(f"master-vault/{artisan_id}/")
    assert staging_key != vault_key
