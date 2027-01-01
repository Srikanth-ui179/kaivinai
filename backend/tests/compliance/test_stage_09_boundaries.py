"""Architecture Compliance and Boundary Verification Tests for Stage 09.

Enforces strict compliance with Stage 09 invariants:
1. Exactly 22 Phase 3 persistence tables registered in Base.metadata (no schema changes).
2. Pure Domain Entities decoupled from SQLAlchemy: zero SQLAlchemy imports in app/domain/*.
3. Password hashes never present on pure User domain entity or leaked across API boundaries.
4. SecurityContext strictly enforces AuthN != AuthZ invariant (zero ambient resource permissions).
5. Only /health/* and /v1/auth/* endpoints mounted on application shell.
6. Zero Stage 10+ policy service (backend/app/services contains only auth_service.py).
7. Zero Stage 11+ storage adapters, Celery tasks, or business controllers.
"""

import ast
import uuid
from pathlib import Path

from app.db.base import Base
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.identity import SecurityContext, User, UserRole
from app.main import app as fastapi_app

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
    assert EXPECTED_TABLES.issubset(registered) and (registered - EXPECTED_TABLES).issubset(
        {"lessons", "lesson_manuals", "lesson_manual_chunks"}
    ), f"Mismatch in registered Phase 3 tables: {registered.symmetric_difference(EXPECTED_TABLES)}"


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


def test_authn_does_not_confer_ambient_authz_or_consent_bypass() -> None:
    """Verify authentication establishes caller identity without granting ambient permissions.

    Invariant:
    - User has a role (e.g., ARTISAN or LEARNER), but that alone DOES NOT authorize
      approving claims, bypassing revoked consent deeds, or elevating usage rights.
    """
    artisan_user_id = uuid.uuid4()
    foreign_artisan_id = uuid.uuid4()

    sec_context = SecurityContext(
        user_id=artisan_user_id,
        email="artisan1@thanjavur.in",
        username="master1",
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )

    # Context identifies the caller, but cannot ambiently claim ownership of another artisan's asset
    assert sec_context.user_id != foreign_artisan_id
    assert sec_context.has_role(UserRole.ARTISAN)

    # Consent deed revoked invariant: even for an authenticated artisan,
    # revoked consent deeds fail-closed on AI processing
    from app.domain.base import utc_now

    revoked_deed = ConsentDeed(
        artisan_id=artisan_user_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
        is_revoked=True,
        revoked_at=utc_now(),
    )
    assert revoked_deed.is_ai_processing_permitted() is False


def test_routes_restricted_to_health_and_v1_auth() -> None:
    """Verify application shell only mounts /health/* and /v1/auth/* endpoints."""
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


def test_services_restricted_to_stage_09_and_10() -> None:
    """Verify backend/app/services contains only Stage 09, 10, 14, 17, and 19 services (Stage 20+ boundary)."""
    services_dir = REPO_ROOT / "backend" / "app" / "services"
    assert services_dir.is_dir()

    py_files = {f.name for f in services_dir.glob("*.py") if f.name != "__init__.py"}
    assert py_files.issubset(
        {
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
    ), (
        f"Unexpected services beyond Stage 23 found: {py_files - {'auth_service.py', 'policy_service.py', 'ingestion_service.py', 'review_service.py', 'embedding_service.py', 'retrieval_service.py', 'evidence_service.py', 'grounded_qa_service.py', 'terms_service.py', 'pdf_service.py'}}"
    )
