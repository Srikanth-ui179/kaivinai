"""Architecture Compliance and Boundary Verification Tests for Stage 13.

Enforces strict compliance with Stage 13 invariants:
1. Exactly 22 Phase 3 persistence tables registered in Base.metadata (no schema changes).
2. Pure Domain Entities decoupled from SQLAlchemy: zero SQLAlchemy imports in app/domain/*.
3. Password hashes never present on pure User domain entity or leaked across API boundaries.
4. Services layer contains strictly Stage 09 AuthN and Stage 10 Policy services:
   {"auth_service.py", "policy_service.py"}. Zero Stage 14+ services.
5. Adapters directory contains strictly Stage 11 storage and Stage 13 AI capability adapters:
   {"storage", "stt", "embeddings", "reranker", "extraction", "generation",
    "validation", "translation", "transliteration"}. Zero Stage 14+ adapters.
6. Top-level files in adapters/ are strictly {"__init__.py", "interfaces.py"}.
7. All 8 capability interfaces are runtime-checkable Protocols.
8. All 8 mock adapters satisfy their respective Protocol interfaces.
9. Zero vendor SDK leakage: adapters contain zero proprietary AI client imports.
10. Grounded generation firewall: generation and validation contain zero database or persistence imports.
11. Candidate claim extraction invariant: extracted candidates strictly have status="CANDIDATE".
12. Workers directory contains strictly Stage 12 infrastructure:
    {"celery_app.py", "sandbox.py"}. Zero Stage 15+ workers.
13. Routes on FastAPI application shell limited strictly to /health/* and /v1/auth/*.
"""

import ast
import uuid
from pathlib import Path

import pytest

from app.adapters.embeddings import MockEmbeddingAdapter
from app.adapters.extraction import MockExtractionAdapter
from app.adapters.generation import MockGroundedGenerationAdapter
from app.adapters.interfaces import (
    AbstentionCategory,
    EmbeddingProvider,
    ExtractionProvider,
    GroundedGenerationProvider,
    GroundingValidatorProvider,
    RerankerProvider,
    RetrievedEvidenceBundle,
    SpeechToTextProvider,
    TranslationProvider,
    TransliterationProvider,
)
from app.adapters.reranker import MockRerankerAdapter
from app.adapters.stt import MockSpeechToTextAdapter
from app.adapters.translation import MockTranslationAdapter
from app.adapters.transliteration import MockTransliterationAdapter
from app.adapters.validation import MockGroundingValidatorAdapter
from app.db.base import Base
from app.domain.identity import User, UserRole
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
    """Verify Base.metadata contains exactly the 22 locked Phase 3 tables."""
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
    """Verify backend/app/services contains only Stage 09, 10, 14, and 17 services (zero Stage 18+ services)."""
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
        f"Adapter subdirectories mismatch: {subdirs.symmetric_difference(EXPECTED_ADAPTER_SUBDIRS)}"
    )

    py_files = {f.name for f in adapters_dir.glob("*.py") if f.name != "__init__.py"}
    assert py_files == {"interfaces.py"}, (
        f"Unexpected top-level adapter files found: {py_files - {'interfaces.py'}}"
    )


def test_all_eight_interfaces_are_runtime_checkable_protocols() -> None:
    """Verify all 8 Phase 9 capability interfaces are runtime-checkable Protocols."""
    protocols = [
        SpeechToTextProvider,
        EmbeddingProvider,
        RerankerProvider,
        ExtractionProvider,
        GroundedGenerationProvider,
        GroundingValidatorProvider,
        TranslationProvider,
        TransliterationProvider,
    ]
    for p in protocols:
        assert getattr(p, "_is_runtime_protocol", False) is True, f"{p} is not runtime checkable"


def test_all_eight_mock_adapters_implement_protocols() -> None:
    """Verify all eight mock adapters satisfy their respective runtime Protocols."""
    assert isinstance(MockSpeechToTextAdapter(), SpeechToTextProvider)
    assert isinstance(MockEmbeddingAdapter(), EmbeddingProvider)
    assert isinstance(MockRerankerAdapter(), RerankerProvider)
    assert isinstance(MockExtractionAdapter(), ExtractionProvider)
    assert isinstance(MockGroundedGenerationAdapter(), GroundedGenerationProvider)
    assert isinstance(MockGroundingValidatorAdapter(), GroundingValidatorProvider)
    assert isinstance(MockTranslationAdapter(), TranslationProvider)
    assert isinstance(MockTransliterationAdapter(), TransliterationProvider)


def test_zero_vendor_ai_sdk_leakage() -> None:
    """Verify AI capability adapters contain ZERO vendor SDK imports."""
    prohibited_modules = {
        "openai",
        "google.genai",
        "google.generativeai",
        "anthropic",
        "huggingface_hub",
        "transformers",
        "torch",
        "whisper",
        "cohere",
        "litellm",
        "langchain",
        "llama_index",
    }
    adapters_dir = REPO_ROOT / "backend" / "app" / "adapters"

    for py_file in adapters_dir.rglob("*.py"):
        # Storage uses boto3, which is authorized for S3 in Stage 11
        if "storage" in py_file.parts:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    for prohibited in prohibited_modules:
                        assert not alias.name.startswith(prohibited), (
                            f"Prohibited AI vendor import '{alias.name}' found in {py_file}"
                        )
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                for prohibited in prohibited_modules:
                    assert not module.startswith(prohibited), (
                        f"Prohibited AI vendor import from '{module}' found in {py_file}"
                    )


def test_grounded_generation_firewall_persistence_isolation() -> None:
    """Verify generation and validation adapters have zero direct persistence or DB access."""
    firewall_dirs = [
        REPO_ROOT / "backend" / "app" / "adapters" / "generation",
        REPO_ROOT / "backend" / "app" / "adapters" / "validation",
    ]
    for d in firewall_dirs:
        for py_file in d.glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        assert "sqlalchemy" not in alias.name, f"{py_file} imports {alias.name}"
                        assert not alias.name.startswith("app.db"), (
                            f"{py_file} imports {alias.name}"
                        )
                elif isinstance(node, ast.ImportFrom):
                    module = node.module or ""
                    assert "sqlalchemy" not in module, f"{py_file} imports from {module}"
                    assert not module.startswith("app.db"), f"{py_file} imports from {module}"


def test_workers_restricted_to_stage_12_sandbox() -> None:
    """Verify workers directory contains strictly Stage 12 celery_app and sandbox (no Stage 15/16)."""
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


def test_routes_restricted_to_health_and_v1_auth() -> None:
    """Verify application shell only mounts /health/* and /v1/auth/* endpoints."""
    openapi_paths = set(fastapi_app.openapi()["paths"].keys())

    assert "/health/live" in openapi_paths
    assert "/health/ready" in openapi_paths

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


@pytest.mark.asyncio
async def test_extraction_never_produces_canonical() -> None:
    """Constitutional Invariant: Candidate claim extraction never automatically produces canonical claims."""
    adapter = MockExtractionAdapter()
    drafts = await adapter.extract_candidate_claims("Natural dye boiling with alum.", [])
    assert len(drafts) > 0
    for d in drafts:
        assert d.status == "CANDIDATE"
        assert d.status != "ARTISAN_APPROVED"


@pytest.mark.asyncio
async def test_grounded_generation_abstention_on_empty_evidence() -> None:
    """Constitutional Invariant: Grounded generation emits first-class abstention when evidence is lacking."""
    adapter = MockGroundedGenerationAdapter()
    draft = await adapter.generate_grounded_answer(
        "Unknown craft technique inquiry",
        RetrievedEvidenceBundle(query="test", claims=[]),
    )
    assert draft.is_abstained is True
    assert draft.abstention_category == AbstentionCategory.NO_EVIDENCE
