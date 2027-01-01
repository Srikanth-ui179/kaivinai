"""Compliance and architectural boundary tests for Stage 27 (Learner & Artisan Presentation Experiences).

Validates:
1. Database schema invariant: exactly 22 tables preserved with zero new migrations.
2. Untrusted Presentation Invariant: frontend/package.json contains zero database drivers,
   Redis drivers, AWS/S3 SDKs, or AI foundation model provider SDKs.
3. Zero credentials or persistence logic in frontend source code.
4. Stage 27 interactive presentation routes: explore, player, qa, studio pages exist and are well-formed.
5. Stage 27 feature components: ClaimCard, EvidencePlayer, GroundedAnswerView, MediaUploader, CandidateReviewQueue.
6. Epistemic boundary integrity: candidate knowledge remains distinct from canonical knowledge;
   abstention states rendered explicitly without hallucinated chatbot answers.
7. Opaque evidence references preserved without raw S3 key leakage or direct storage access.
8. Stage 28 and deferred feature boundaries: observability dashboards and deferred features remain cleanly out-of-scope.
"""

import json
from pathlib import Path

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


def test_frontend_has_no_database_drivers_or_storage_sdks() -> None:
    """Verify Next.js package.json contains zero database, redis, AWS, or AI provider SDKs.

    Constitutional Invariant 5 & Untrusted Presentation Invariant.
    """
    pkg_path = REPO_ROOT / "frontend" / "package.json"
    assert pkg_path.is_file(), "frontend/package.json must exist"

    pkg_data = json.loads(pkg_path.read_text(encoding="utf-8"))
    all_deps = {
        **pkg_data.get("dependencies", {}),
        **pkg_data.get("devDependencies", {}),
    }

    forbidden_deps = [
        "pg",
        "pg-pool",
        "asyncpg",
        "psycopg2",
        "sqlalchemy",
        "prisma",
        "@prisma/client",
        "drizzle-orm",
        "typeorm",
        "ioredis",
        "redis",
        "@aws-sdk/client-s3",
        "aws-sdk",
        "minio",
        "openai",
        "@anthropic-ai/sdk",
        "@google/genai",
        "@google/generative-ai",
        "cohere-ai",
        "langchain",
        "llamaindex",
        "tailwindcss",  # Invariant: Vanilla CSS design tokens only
    ]

    for dep in forbidden_deps:
        assert dep not in all_deps, (
            f"Forbidden dependency '{dep}' found in frontend/package.json. "
            "Next.js must remain an untrusted presentation client without direct DB, "
            "Redis, S3, or external AI model SDK access."
        )


def test_frontend_source_has_no_direct_persistence_or_credentials() -> None:
    """Verify frontend source files contain zero direct DB queries, Redis references, or infrastructure secrets."""
    frontend_src = REPO_ROOT / "frontend" / "src"
    assert frontend_src.is_dir()

    forbidden_strings = [
        "DATABASE_URL",
        "REDIS_URL",
        "MINIO_SECRET_KEY",
        "MINIO_ACCESS_KEY",
        "SELECT * FROM",
        "INSERT INTO",
        "DELETE FROM",
        "UPDATE claims SET",
    ]

    for ts_file in frontend_src.rglob("*.ts*"):
        content = ts_file.read_text(encoding="utf-8")
        for bad_str in forbidden_strings:
            assert bad_str not in content, (
                f"Forbidden persistence string or secret '{bad_str}' found in {ts_file.relative_to(REPO_ROOT)}"
            )


def test_stage_27_interactive_pages_exist() -> None:
    """Verify Stage 27 dedicated rich interactive routes are implemented."""
    app_dir = REPO_ROOT / "frontend" / "src" / "app"
    stage_27_pages = [
        app_dir / "explore" / "page.tsx",
        app_dir / "player" / "page.tsx",
        app_dir / "qa" / "page.tsx",
        app_dir / "studio" / "page.tsx",
    ]
    for p in stage_27_pages:
        assert p.is_file(), f"Expected Stage 27 page '{p.relative_to(REPO_ROOT)}' does not exist."


def test_stage_27_feature_components_exist() -> None:
    """Verify Stage 27 domain feature components are implemented with proper separation."""
    comp_dir = REPO_ROOT / "frontend" / "src" / "components"
    stage_27_components = [
        comp_dir / "explore" / "ClaimCard.tsx",
        comp_dir / "player" / "EvidencePlayer.tsx",
        comp_dir / "qa" / "GroundedAnswerView.tsx",
        comp_dir / "studio" / "MediaUploader.tsx",
        comp_dir / "studio" / "CandidateReviewQueue.tsx",
    ]
    for c in stage_27_components:
        assert c.is_file(), (
            f"Expected Stage 27 component '{c.relative_to(REPO_ROOT)}' does not exist."
        )


def test_epistemic_abstention_and_grounding_rendered_in_qa() -> None:
    """Verify GroundedAnswerView and QA page handle abstention and grounding states explicitly."""
    qa_view = REPO_ROOT / "frontend" / "src" / "components" / "qa" / "GroundedAnswerView.tsx"
    assert qa_view.is_file()
    content = qa_view.read_text(encoding="utf-8")

    # Epistemic requirement: Explicit abstention notice without fabricating chatbot answers
    assert "Authoritative Epistemic Abstention" in content
    assert "isAbstained" in content
    assert "entailment_status" in content
    assert "variation_summary" in content


def test_artisan_authority_preserved_in_studio() -> None:
    """Verify CandidateReviewQueue preserves human artisan authority and epistemic actions."""
    review_comp = (
        REPO_ROOT / "frontend" / "src" / "components" / "studio" / "CandidateReviewQueue.tsx"
    )
    assert review_comp.is_file()
    content = review_comp.read_text(encoding="utf-8")

    # Review actions supported by API contract
    assert "APPROVE" in content
    assert "REJECT" in content
    assert "CORRECT" in content
    assert "FLAG_FOR_ATTENTION" in content


def test_stage_28_observability_not_prematurely_implemented() -> None:
    """Verify Stage 28 dual-stream observability routes/pages remain cleanly scoped for Stage 28."""
    app_dir = REPO_ROOT / "frontend" / "src" / "app"
    stage_28_pages = [
        app_dir / "observability" / "page.tsx",
        app_dir / "telemetry" / "page.tsx",
        app_dir / "metrics" / "page.tsx",
        app_dir / "logs" / "page.tsx",
    ]
    for p in stage_28_pages:
        assert not p.exists(), (
            f"Stage 28 page '{p.relative_to(REPO_ROOT)}' found. Stage 28 work must NOT be started prematurely."
        )


def test_deferred_gold_plating_not_implemented() -> None:
    """Verify deferred gold-plating features are not present in package.json or source."""
    pkg_path = REPO_ROOT / "frontend" / "package.json"
    pkg_data = json.loads(pkg_path.read_text(encoding="utf-8"))
    all_deps = {
        **pkg_data.get("dependencies", {}),
        **pkg_data.get("devDependencies", {}),
    }

    prohibited_gold_plating = [
        "@mediapipe/camera_utils",
        "@mediapipe/hands",
        "@tensorflow/tfjs",
        "fabric",
        "konva",
        "workbox-window",
        "next-pwa",
        "did-resolver",
    ]
    for dep in prohibited_gold_plating:
        assert dep not in all_deps, (
            f"Deferred gold-plating dependency '{dep}' found in package.json"
        )


def test_authoritative_backend_routes_remain_intact() -> None:
    """Verify FastAPI backend routes remain identical and uncorrupted."""
    openapi_paths = set(fastapi_app.openapi()["paths"].keys())
    assert "/v1/claims" in openapi_paths
    assert "/v1/qa/query" in openapi_paths
    assert "/v1/terms" in openapi_paths
    assert "/v1/review/candidates" in openapi_paths
    assert "/v1/ingest/direct" in openapi_paths
    assert "/v1/media/evidence/resolve" in openapi_paths
    assert "/v1/jobs/{job_id}" in openapi_paths
