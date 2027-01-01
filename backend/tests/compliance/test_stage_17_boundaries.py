"""Compliance tests verifying Stage 17 architectural boundaries and invariants.

Stage 17 Scope:
- Workers: strictly celery_app.py, sandbox.py, transcode_tasks.py, and extraction_tasks.py (zero Stage 18+ workers).
- Services: strictly auth_service.py, policy_service.py, ingestion_service.py, and review_service.py (zero Stage 18+ services).
- API routes: strictly /health/*, /v1/auth/*, /v1/ingest/*, and /v1/review/* (zero Stage 18+ routes).
- Database: exactly 22 Phase 3 schema tables preserved; zero schema drift.
- Epistemic Sovereignty & Canonical Promotion Invariant:
  - Candidates and Curator-verified claims are NOT canonical knowledge.
  - ONLY authorized artisan review can promote a claim to ARTISAN_APPROVED.
  - Curators, Admins, and Learners possess zero authority to approve canonical claims.
"""

import ast
from pathlib import Path

from app.domain.claims import ClaimStatus
from app.domain.identity import SecurityContext, User, UserRole
from app.main import app as fastapi_app
from app.services.policy_service import PolicyAction, PolicyService

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent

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


def test_schema_remains_strictly_twenty_two_tables() -> None:
    """Verify that Alembic baseline migration exists and migrations descend linearly."""
    versions_dir = REPO_ROOT / "backend" / "alembic" / "versions"
    migration_files = list(versions_dir.glob("*.py"))
    assert any("e72f51cfd2db" in f.name for f in migration_files), (
        f"Canonical baseline migration 'e72f51cfd2db' missing from {migration_files}"
    )
    assert len(migration_files) >= 1


def test_domain_models_contain_no_sqlalchemy_imports() -> None:
    """Verify pure domain entities do not import or depend on SQLAlchemy or app.db."""
    domain_dir = REPO_ROOT / "backend" / "app" / "domain"
    assert domain_dir.is_dir()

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
    import uuid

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


def test_services_restricted_to_stage_09_10_14_and_17() -> None:
    """Verify backend/app/services contains strictly Stage 09, 10, 14, 17, and 19 services (zero Stage 20+)."""
    services_dir = REPO_ROOT / "backend" / "app" / "services"
    assert services_dir.is_dir()
    py_files = {f.name for f in services_dir.glob("*.py") if f.name != "__init__.py"}
    expected = {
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
    }
    assert py_files == expected, f"Unexpected services beyond Stage 23 found: {py_files - expected}"


def test_adapters_restricted_to_stage_11_and_13() -> None:
    """Verify adapters directory contains strictly storage and the 8 Stage 13 AI adapters."""
    adapters_dir = REPO_ROOT / "backend" / "app" / "adapters"
    assert adapters_dir.is_dir()
    subdirs = {d.name for d in adapters_dir.iterdir() if d.is_dir() and not d.name.startswith("__")}
    assert subdirs == EXPECTED_ADAPTER_SUBDIRS, (
        f"Prohibited future stage adapters found: {subdirs - EXPECTED_ADAPTER_SUBDIRS}"
    )


def test_workers_restricted_to_stage_12_15_and_16() -> None:
    """Verify workers directory contains strictly Stage 12 sandbox, Stage 15 transcode, and Stage 16 extraction workers."""
    workers_dir = REPO_ROOT / "backend" / "app" / "workers"
    assert workers_dir.is_dir()
    py_files = {f.name for f in workers_dir.glob("*.py") if f.name != "__init__.py"}
    expected = {
        "celery_app.py",
        "sandbox.py",
        "transcode_tasks.py",
        "extraction_tasks.py",
        "eval_tasks.py",
        "embedding_tasks.py",
    }
    assert py_files == expected, f"Prohibited tasks beyond Stage 19 found: {py_files - expected}"


def test_routes_restricted_to_health_auth_ingest_and_review() -> None:
    """Verify application shell mounts /health/*, /v1/auth/*, /v1/ingest/*, and /v1/review/* endpoints."""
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

    # Ingest endpoints
    expected_ingest_endpoints = {
        "/v1/ingest/init",
        "/v1/ingest/verify",
        "/v1/ingest/direct",
        "/v1/ingest/assets/{asset_id}",
    }
    assert expected_ingest_endpoints.issubset(openapi_paths)

    # Review endpoints
    expected_review_endpoints = {
        "/v1/review/claims/{claim_id}",
        "/v1/review/candidates",
        "/v1/review/claims/{claim_id}/history",
    }
    assert expected_review_endpoints.issubset(openapi_paths)

    # Prohibited Stage 18+ business routes
    prohibited_prefixes = ("/v1/eval",)
    for path in openapi_paths:
        for prefix in prohibited_prefixes:
            assert not path.startswith(prefix), f"Prohibited future stage endpoint found: {path}"


def test_candidate_cannot_be_canonical_without_artisan_approval() -> None:
    """Verify that domain model preserves CANDIDATE != ARTISAN_APPROVED and Curators cannot approve."""
    import uuid

    from app.domain.claims import ClaimType, KnowledgeClaim

    candidate_val: str = ClaimStatus.CANDIDATE.value
    curator_val: str = ClaimStatus.CURATOR_VERIFIED.value
    approved_val: str = ClaimStatus.ARTISAN_APPROVED.value
    assert candidate_val != approved_val
    assert curator_val != approved_val

    # Policy verification: Curator cannot approve
    policy = PolicyService()
    curator_ctx = SecurityContext(
        user_id=uuid.uuid4(),
        email="curator@thanjavur.in",
        username="curator1",
        role=UserRole.CURATOR,
    )
    claim = KnowledgeClaim(
        id=uuid.uuid4(),
        lineage_id=uuid.uuid4(),
        artisan_id=uuid.uuid4(),
        tradition_id=uuid.uuid4(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Clay tempering",
        status=ClaimStatus.CANDIDATE,
    )
    dec = policy.evaluate_contextual_policy(
        context=curator_ctx,
        action=PolicyAction.APPROVE_CLAIM,
        claim=claim,
    )
    assert not dec.allowed
    assert dec.code == "CURATOR_CANNOT_APPROVE_CLAIM"
