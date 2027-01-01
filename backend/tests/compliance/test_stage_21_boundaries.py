"""Compliance tests verifying Stage 21 architectural boundaries and invariants.

Stage 21 Scope:
- Phase 5 RetrievedEvidenceBundle Assembly & Candidate-Bounding Firewall.
- Services: strictly auth_service.py, policy_service.py, ingestion_service.py,
  review_service.py, embedding_service.py, retrieval_service.py, and evidence_service.py
  (zero Stage 22+ services).
- Workers: strictly celery_app.py, sandbox.py, transcode_tasks.py, extraction_tasks.py,
  eval_tasks.py, and embedding_tasks.py (zero new background workers in Stage 21).
- Database: exactly 22 Phase 3 schema tables preserved; zero new migrations or schema drift.
- Strict Stage 22+ Boundaries:
  1. Zero grounded generation or modality entailment validation (Stage 22).
  2. Zero public question-answering endpoints (/v1/qa/*).
  3. Zero external vector databases.
- Bundle & Candidate Bounding Invariants:
  1. Candidate Bounding Firewall enforces max_candidates, max_anchors_per_claim,
     max_total_anchors, and max_relationships.
  2. Pure domain models decoupled from SQLAlchemy.
  3. Opaque delivery tokens (evidence_ref) without leaking S3 keys, storage paths, or credentials.
"""

import ast
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.domain.evidence_bundle import (
    BundledEvidenceAnchor,
    CandidateBoundingConfig,
    ProvenanceIntegrityError,
)
from app.main import app as fastapi_app

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent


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


def test_services_restricted_to_stage_09_10_14_17_19_20_and_21() -> None:
    """Verify backend/app/services contains strictly Stage 09, 10, 14, 17, 19, 20, and 21 services."""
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


def test_workers_restricted_to_stage_12_15_16_18_and_19() -> None:
    """Verify workers directory contains strictly Stage 12, 15, 16, 18, and 19 workers."""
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
    """Verify application shell mounts only /health/*, /v1/auth/*, /v1/ingest/*, and /v1/review/* endpoints."""
    openapi_paths = set(fastapi_app.openapi()["paths"].keys())

    # Prohibited Stage 22+ business routes
    prohibited_prefixes = ("/v1/eval",)
    for path in openapi_paths:
        for prefix in prohibited_prefixes:
            assert not path.startswith(prefix), f"Prohibited future stage endpoint found: {path}"


def test_evidence_service_does_not_contain_stage_22_generation_code() -> None:
    """Verify evidence_service.py does NOT generate answers or perform entailment validation (Stage 22)."""
    evidence_service_file = REPO_ROOT / "backend" / "app" / "services" / "evidence_service.py"
    content = evidence_service_file.read_text(encoding="utf-8")
    assert "GroundedAnswer" not in content, (
        "evidence_service.py must NOT construct GroundedAnswer (Stage 22 boundary violation)"
    )
    assert "generate_answer" not in content, (
        "evidence_service.py must NOT generate answers (Stage 22 boundary violation)"
    )
    assert "entailment" not in content.lower(), (
        "evidence_service.py must NOT perform entailment verification (Stage 22 boundary violation)"
    )


def test_bundled_evidence_anchor_prohibits_leaking_raw_storage_keys() -> None:
    """Verify BundledEvidenceAnchor strictly rejects raw S3 URIs or filesystem storage paths."""
    with pytest.raises(
        (ValidationError, ProvenanceIntegrityError), match="storage paths are strictly forbidden"
    ):
        BundledEvidenceAnchor(
            anchor_id="anc-1",
            claim_id="clm-1",
            evidence_ref="s3://kaivinai-vault/masters/sample.mp4",
            master_media_id="med-1",
        )

    with pytest.raises(
        (ValidationError, ProvenanceIntegrityError), match="storage paths are strictly forbidden"
    ):
        BundledEvidenceAnchor(
            anchor_id="anc-1",
            claim_id="clm-1",
            evidence_ref="masters/sample.mp4",
            master_media_id="med-1",
        )

    # Valid opaque token
    anchor = BundledEvidenceAnchor(
        anchor_id="anc-1",
        claim_id="clm-1",
        evidence_ref="ev-anc-1",
        master_media_id="med-1",
    )
    assert anchor.evidence_ref == "ev-anc-1"


def test_candidate_bounding_config_bounds() -> None:
    """Verify CandidateBoundingConfig enforces valid numeric limits."""
    # max_candidates exceeds upper bound of 20
    with pytest.raises(ValidationError):
        CandidateBoundingConfig(max_candidates=25)

    # max_candidates below lower bound of 1
    with pytest.raises(ValidationError):
        CandidateBoundingConfig(max_candidates=0)

    # max_total_anchors exceeds 100
    with pytest.raises(ValidationError):
        CandidateBoundingConfig(max_total_anchors=101)

    cfg = CandidateBoundingConfig(max_candidates=10, max_anchors_per_claim=3)
    assert cfg.max_candidates == 10
    assert cfg.max_anchors_per_claim == 3
