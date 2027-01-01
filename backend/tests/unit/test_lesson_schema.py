"""Targeted unit tests for Lesson, LessonManual, and LessonManualChunk schemas.

Validates:
1. Pure domain entity invariants (validation rules, immutability, lifecycle states, dimension checks).
2. SQLAlchemy ORM metadata and structural constraints (primary keys, composite FKs, partial unique index, HNSW index).
3. Database engine-level enforcement in an in-memory session (cross-lesson chunk prevention, active manual uniqueness, version uniqueness, cascade deletes).
4. Alembic migration lineage and security posture (down_revision = e72f51cfd2db, RLS enablement, PostgREST privilege revocation).
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from pydantic import ValidationError
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.db.models.craft import ArtisanProfile, CraftTradition
from app.db.models.embedding import EmbeddingModel
from app.db.models.identity import User
from app.db.models.lesson import Lesson as LessonORM
from app.db.models.lesson import LessonManual as LessonManualORM
from app.db.models.lesson import LessonManualChunk as LessonManualChunkORM
from app.db.models.media import MasterMediaAsset
from app.domain.lessons import (
    Lesson,
    LessonDifficulty,
    LessonManual,
    LessonManualChunk,
    LessonStatus,
    ManualStatus,
)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
MIGRATION_PATH = (
    REPO_ROOT / "backend" / "alembic" / "versions" / "f2c4b8a1d0e9_lesson_manual_rag_schema.py"
)


# ---------------------------------------------------------------------------
# SQLite Compiler Adaptations for In-Memory ORM Engine Tests
# ---------------------------------------------------------------------------
@compiles(Vector, "sqlite")
def _compile_vector_sqlite(type_, compiler, **kw):  # type: ignore[no-untyped-def]
    return "BLOB"


@pytest.fixture
def in_memory_db_session() -> Generator[Any, None, None]:
    """Create an isolated in-memory SQLite database session with PRAGMA foreign_keys enabled."""
    engine = sa.create_engine("sqlite:///:memory:")

    @sa.event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def db_prerequisites(in_memory_db_session: Any) -> dict[str, Any]:
    """Seed foundational User, CraftTradition, ArtisanProfile, MasterMediaAsset, and EmbeddingModel."""
    session = in_memory_db_session

    user = User(
        id=uuid.uuid4(),
        email="artisan@example.com",
        username="masterpotter",
        hashed_password="hashed_pw_placeholder",
        role="artisan",
    )
    session.add(user)
    session.flush()

    craft = CraftTradition(
        id=uuid.uuid4(),
        name="Traditional Pottery",
        code="pottery",
        origin_region="Tamil Nadu",
    )
    session.add(craft)
    session.flush()

    artisan = ArtisanProfile(
        id=uuid.uuid4(),
        user_id=user.id,
        tradition_id=craft.id,
        full_name="Master Craftsperson",
    )
    session.add(artisan)
    session.flush()

    media_1 = MasterMediaAsset(
        id=uuid.uuid4(),
        artisan_id=artisan.id,
        tradition_id=craft.id,
        sha256_checksum="a" * 64,
        s3_key="vault/manual1.pdf",
        filename="manual1.pdf",
        mime_type="application/pdf",
        file_size_bytes=102400,
        media_type="DOCUMENT",
    )
    media_2 = MasterMediaAsset(
        id=uuid.uuid4(),
        artisan_id=artisan.id,
        tradition_id=craft.id,
        sha256_checksum="b" * 64,
        s3_key="vault/manual2.pdf",
        filename="manual2.pdf",
        mime_type="application/pdf",
        file_size_bytes=204800,
        media_type="DOCUMENT",
    )
    session.add_all([media_1, media_2])

    model_1024 = EmbeddingModel(
        id=uuid.uuid4(),
        model_name="gemini-embedding-001",
        provider="google",
        dimension=1024,
        is_active=True,
    )
    session.add(model_1024)
    session.flush()

    return {
        "user": user,
        "craft": craft,
        "artisan": artisan,
        "media_1": media_1,
        "media_2": media_2,
        "model_1024": model_1024,
    }


# ===========================================================================
# 1. Domain Entity Invariants
# ===========================================================================
class TestLessonDomainInvariants:
    """Validate pure Pydantic domain entities without database dependencies."""

    def test_lesson_draft_creation_minimal(self) -> None:
        """Draft lesson can be created without video sources."""
        lesson = Lesson(
            artisan_id=uuid.uuid4(),
            tradition_id=uuid.uuid4(),
            title="Clay Preparation Basics",
            slug="clay-preparation-basics",
        )
        assert lesson.status == LessonStatus.DRAFT
        assert lesson.difficulty_level == LessonDifficulty.BEGINNER
        assert lesson.video_media_id is None
        assert lesson.video_external_url is None
        assert lesson.id is not None
        assert lesson.created_at is not None

    def test_lesson_published_requires_video_source(self) -> None:
        """Published lesson must specify either uploaded video_media_id or video_external_url."""
        with pytest.raises(ValidationError, match="video_media_id or video_external_url"):
            Lesson(
                artisan_id=uuid.uuid4(),
                tradition_id=uuid.uuid4(),
                title="Throwing on the Wheel",
                slug="throwing-on-the-wheel",
                status=LessonStatus.PUBLISHED,
                video_media_id=None,
                video_external_url=None,
            )

        # Providing external URL succeeds
        published_external = Lesson(
            artisan_id=uuid.uuid4(),
            tradition_id=uuid.uuid4(),
            title="Throwing on the Wheel",
            slug="throwing-on-the-wheel",
            status=LessonStatus.PUBLISHED,
            video_external_url="https://youtube.com/watch?v=sample",
        )
        assert published_external.status == LessonStatus.PUBLISHED

        # Providing internal media ID succeeds
        published_media = Lesson(
            artisan_id=uuid.uuid4(),
            tradition_id=uuid.uuid4(),
            title="Throwing on the Wheel",
            slug="throwing-on-the-wheel-2",
            status=LessonStatus.PUBLISHED,
            video_media_id=uuid.uuid4(),
        )
        assert published_media.status == LessonStatus.PUBLISHED

    def test_lesson_slug_and_title_cannot_be_whitespace(self) -> None:
        """Empty or whitespace strings must fail validation."""
        with pytest.raises(ValidationError, match="Field must not be empty"):
            Lesson(
                artisan_id=uuid.uuid4(),
                tradition_id=uuid.uuid4(),
                title="   ",
                slug="valid-slug",
            )

        with pytest.raises(ValidationError, match="Field must not be empty"):
            Lesson(
                artisan_id=uuid.uuid4(),
                tradition_id=uuid.uuid4(),
                title="Valid Title",
                slug="   ",
            )

    def test_lesson_domain_is_frozen(self) -> None:
        """Lesson domain models must be strictly immutable."""
        lesson = Lesson(
            artisan_id=uuid.uuid4(),
            tradition_id=uuid.uuid4(),
            title="Clay Preparation Basics",
            slug="clay-preparation-basics",
        )
        with pytest.raises(ValidationError):
            lesson.title = "Modified Title"

    def test_manual_active_state_requires_published_status(self) -> None:
        """An active manual cannot be in PROCESSING, READY, or SUPERSEDED status."""
        with pytest.raises(ValidationError, match="must be in PUBLISHED status"):
            LessonManual(
                lesson_id=uuid.uuid4(),
                media_asset_id=uuid.uuid4(),
                version_number=1,
                status=ManualStatus.PROCESSING,
                is_active=True,
            )

        # Valid active manual
        active_manual = LessonManual(
            lesson_id=uuid.uuid4(),
            media_asset_id=uuid.uuid4(),
            version_number=1,
            status=ManualStatus.PUBLISHED,
            is_active=True,
        )
        assert active_manual.is_active is True

    def test_manual_version_number_must_be_positive(self) -> None:
        """Manual version numbers are strictly 1-based sequential integers."""
        with pytest.raises(ValidationError):
            LessonManual(
                lesson_id=uuid.uuid4(),
                media_asset_id=uuid.uuid4(),
                version_number=0,
                status=ManualStatus.PROCESSING,
            )

    def test_chunk_page_number_one_based(self) -> None:
        """Chunk page numbers must match 1-based physical PDF viewer pages."""
        with pytest.raises(ValidationError):
            LessonManualChunk(
                lesson_id=uuid.uuid4(),
                manual_id=uuid.uuid4(),
                page_number=0,  # 0 is invalid
                chunk_index=0,
                content="Sample text",
                char_count=11,
                word_count=2,
                model_id=uuid.uuid4(),
            )

    def test_chunk_embedding_dimension_must_match_1024(self) -> None:
        """Embedding coordinates must be exactly 1024-dimensional."""
        with pytest.raises(ValidationError, match="expected_dimensions must be 1024"):
            LessonManualChunk(
                lesson_id=uuid.uuid4(),
                manual_id=uuid.uuid4(),
                page_number=1,
                chunk_index=0,
                content="Sample text",
                char_count=11,
                word_count=2,
                model_id=uuid.uuid4(),
                expected_dimensions=768,  # Disallowed
            )

        # Embedding length mismatch
        with pytest.raises(ValidationError, match="does not match expected 1024"):
            LessonManualChunk(
                lesson_id=uuid.uuid4(),
                manual_id=uuid.uuid4(),
                page_number=1,
                chunk_index=0,
                content="Sample text",
                char_count=11,
                word_count=2,
                model_id=uuid.uuid4(),
                expected_dimensions=1024,
                embedding=[0.1] * 512,  # Wrong length
            )

    def test_chunk_content_cannot_be_empty(self) -> None:
        """Chunk content cannot be whitespace only."""
        with pytest.raises(ValidationError, match="must not be empty"):
            LessonManualChunk(
                lesson_id=uuid.uuid4(),
                manual_id=uuid.uuid4(),
                page_number=1,
                chunk_index=0,
                content="   ",
                char_count=0,
                word_count=0,
                model_id=uuid.uuid4(),
            )


# ===========================================================================
# 2. SQLAlchemy ORM Metadata & Structural Constraints
# ===========================================================================
class TestLessonORMMetadata:
    """Validate declarative schema registration and constraint definitions."""

    def test_tables_registered_in_base_metadata(self) -> None:
        """Verify lessons, lesson_manuals, and lesson_manual_chunks exist in Base.metadata."""
        registered = set(Base.metadata.tables.keys())
        expected_new_tables = {"lessons", "lesson_manuals", "lesson_manual_chunks"}
        assert expected_new_tables.issubset(registered)

    def test_all_lesson_tables_have_uuid_primary_keys(self) -> None:
        """Verify each table defines an id primary key."""
        for t_name in ["lessons", "lesson_manuals", "lesson_manual_chunks"]:
            table = Base.metadata.tables[t_name]
            assert "id" in table.c
            assert table.c.id.primary_key

    def test_lesson_foreign_keys_and_uniqueness(self) -> None:
        """Verify foreign keys and slug uniqueness on lessons."""
        table = Base.metadata.tables["lessons"]
        fk_targets = {fk.target_fullname for fk in table.foreign_keys}
        assert "artisan_profiles.id" in fk_targets
        assert "craft_traditions.id" in fk_targets
        assert "master_media_assets.id" in fk_targets

        slug_unique = (
            any(idx.unique and "slug" in [c.name for c in idx.columns] for idx in table.indexes)
            or table.c.slug.unique
        )
        assert slug_unique is True
        index_names = {idx.name for idx in table.indexes}
        assert "ix_lessons_slug" not in index_names, (
            "Redundant ix_lessons_slug index should not exist"
        )

    def test_lesson_manual_composite_unique_and_partial_active_index(self) -> None:
        """Verify composite uniqueness (id, lesson_id) and partial unique index on active manual."""
        table = Base.metadata.tables["lesson_manuals"]

        # Check (id, lesson_id) composite unique constraint for chunk FK target
        uq_constraints = {
            uq.name: [c.name for c in uq.columns]
            for uq in table.constraints
            if isinstance(uq, sa.UniqueConstraint)
        }
        assert "uq_lesson_manuals_id_lesson_id" in uq_constraints
        assert set(uq_constraints["uq_lesson_manuals_id_lesson_id"]) == {"id", "lesson_id"}

        # Check (lesson_id, version_number) unique constraint
        assert "uq_lesson_manual_version" in uq_constraints
        assert set(uq_constraints["uq_lesson_manual_version"]) == {"lesson_id", "version_number"}

        # Check partial unique index for active manual
        index_map = {str(idx.name): idx for idx in table.indexes}
        assert "uq_lesson_active_manual" in index_map
        active_idx = index_map["uq_lesson_active_manual"]
        assert active_idx.unique is True
        assert str(active_idx.dialect_options["postgresql"]["where"]).strip() == "is_active = TRUE"

        # Check check constraint chk_manual_active_published
        chk_constraints = {
            ck.name: str(ck.sqltext)
            for ck in table.constraints
            if isinstance(ck, sa.CheckConstraint)
        }
        assert "chk_manual_active_published" in chk_constraints
        assert (
            "is_active = FALSE OR status = 'PUBLISHED'"
            in chk_constraints["chk_manual_active_published"]
        )

    def test_chunk_composite_foreign_key_cross_lesson_prevention(self) -> None:
        """Verify composite FK (manual_id, lesson_id) referencing lesson_manuals(id, lesson_id)."""
        table = Base.metadata.tables["lesson_manual_chunks"]
        fk_constraints = {fk.name: fk for fk in table.foreign_key_constraints}

        # Assert no redundant single-column FK on lesson_id alone
        assert set(fk_constraints.keys()) == {
            "fk_manual_chunk_manual_lesson_composite",
            "fk_manual_chunk_embedding_model_composite",
        }

        assert "fk_manual_chunk_manual_lesson_composite" in fk_constraints
        composite_fk = fk_constraints["fk_manual_chunk_manual_lesson_composite"]
        assert [c.name for c in composite_fk.columns] == ["manual_id", "lesson_id"]
        assert [c.target_fullname for c in composite_fk.elements] == [
            "lesson_manuals.id",
            "lesson_manuals.lesson_id",
        ]
        assert composite_fk.ondelete == "CASCADE"

    def test_chunk_composite_foreign_key_embedding_model_dimension(self) -> None:
        """Verify composite FK (model_id, expected_dimensions) -> embedding_models(id, dimension)."""
        table = Base.metadata.tables["lesson_manual_chunks"]
        fk_constraints = {fk.name: fk for fk in table.foreign_key_constraints}

        assert "fk_manual_chunk_embedding_model_composite" in fk_constraints
        model_fk = fk_constraints["fk_manual_chunk_embedding_model_composite"]
        assert [c.name for c in model_fk.columns] == ["model_id", "expected_dimensions"]
        assert [c.target_fullname for c in model_fk.elements] == [
            "embedding_models.id",
            "embedding_models.dimension",
        ]
        assert model_fk.ondelete == "RESTRICT"

    def test_chunk_indexes_include_hnsw_cosine(self) -> None:
        """Verify HNSW vector index definition on embedding column."""
        table = Base.metadata.tables["lesson_manual_chunks"]
        index_map = {str(idx.name): idx for idx in table.indexes}

        assert "ix_manual_chunks_embedding_hnsw" in index_map
        hnsw_idx = index_map["ix_manual_chunks_embedding_hnsw"]
        assert hnsw_idx.dialect_options["postgresql"]["using"] == "hnsw"
        assert hnsw_idx.dialect_options["postgresql"]["ops"] == {"embedding": "vector_cosine_ops"}
        assert hnsw_idx.dialect_options["postgresql"]["with"] == {"m": 16, "ef_construction": 64}


# ===========================================================================
# 3. Database Engine Enforcement (In-Memory Session)
# ===========================================================================
class TestLessonORMEngineEnforcement:
    """Validate runtime constraint enforcement in an active database engine."""

    def test_cross_lesson_chunk_rejected_by_composite_fk(
        self, in_memory_db_session: sa.orm.Session, db_prerequisites: dict[str, object]
    ) -> None:
        """Prevent chunk from referencing a manual belonging to a different lesson."""
        session = in_memory_db_session
        craft = db_prerequisites["craft"]
        artisan = db_prerequisites["artisan"]
        media_1 = db_prerequisites["media_1"]
        model = db_prerequisites["model_1024"]

        # 1. Create two distinct lessons
        lesson_a = LessonORM(
            id=uuid.uuid4(),
            tradition_id=craft.id,  # type: ignore[attr-defined]
            artisan_id=artisan.id,  # type: ignore[attr-defined]
            title="Lesson A",
            slug="lesson-a",
            status="PUBLISHED",
            video_external_url="https://example.com/a",
        )
        lesson_b = LessonORM(
            id=uuid.uuid4(),
            tradition_id=craft.id,  # type: ignore[attr-defined]
            artisan_id=artisan.id,  # type: ignore[attr-defined]
            title="Lesson B",
            slug="lesson-b",
            status="PUBLISHED",
            video_external_url="https://example.com/b",
        )
        session.add_all([lesson_a, lesson_b])
        session.flush()

        # 2. Attach manual to Lesson A
        manual_a = LessonManualORM(
            id=uuid.uuid4(),
            lesson_id=lesson_a.id,
            media_asset_id=media_1.id,  # type: ignore[attr-defined]
            version_number=1,
            is_active=True,
            status="PUBLISHED",
        )
        session.add(manual_a)
        session.flush()

        # 3. Attempt to insert chunk pointing to Manual A, but claiming Lesson B!
        mismatched_chunk = LessonManualChunkORM(
            id=uuid.uuid4(),
            lesson_id=lesson_b.id,  # MISMATCH: Lesson B vs Manual A (which belongs to Lesson A)
            manual_id=manual_a.id,
            page_number=1,
            chunk_index=0,
            content="Mismatched lesson chunk text",
            char_count=28,
            word_count=4,
            model_id=model.id,  # type: ignore[attr-defined]
            expected_dimensions=1024,
            embedding=[0.0] * 1024,
        )
        session.add(mismatched_chunk)

        with pytest.raises(sa.exc.IntegrityError):
            session.flush()

        session.rollback()

    def test_single_active_manual_enforced_by_partial_unique_index(
        self, in_memory_db_session: sa.orm.Session, db_prerequisites: dict[str, object]
    ) -> None:
        """Allow multiple inactive manuals, but reject more than one active manual for the same lesson."""
        session = in_memory_db_session
        craft = db_prerequisites["craft"]
        artisan = db_prerequisites["artisan"]
        media_1 = db_prerequisites["media_1"]
        media_2 = db_prerequisites["media_2"]

        lesson = LessonORM(
            id=uuid.uuid4(),
            tradition_id=craft.id,  # type: ignore[attr-defined]
            artisan_id=artisan.id,  # type: ignore[attr-defined]
            title="Pottery Mastery",
            slug="pottery-mastery",
            status="PUBLISHED",
            video_external_url="https://example.com/mastery",
        )
        session.add(lesson)
        session.flush()

        # Multiple inactive manuals can coexist (v1 superseded, v2 failed/processing)
        manual_v1 = LessonManualORM(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            media_asset_id=media_1.id,  # type: ignore[attr-defined]
            version_number=1,
            is_active=False,
            status="SUPERSEDED",
        )
        manual_v2 = LessonManualORM(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            media_asset_id=media_2.id,  # type: ignore[attr-defined]
            version_number=2,
            is_active=False,
            status="PROCESSING",
        )
        session.add_all([manual_v1, manual_v2])
        session.flush()  # Both inactive: succeeds

        # Single active manual succeeds
        media_3 = MasterMediaAsset(
            id=uuid.uuid4(),
            artisan_id=artisan.id,  # type: ignore[attr-defined]
            tradition_id=craft.id,  # type: ignore[attr-defined]
            sha256_checksum="c" * 64,
            s3_key="vault/manual3.pdf",
            filename="manual3.pdf",
            mime_type="application/pdf",
            file_size_bytes=300000,
            media_type="DOCUMENT",
        )
        session.add(media_3)
        session.flush()

        manual_v3_active = LessonManualORM(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            media_asset_id=media_3.id,
            version_number=3,
            is_active=True,
            status="PUBLISHED",
        )
        session.add(manual_v3_active)
        session.flush()  # Active: succeeds

        # Second active manual must be rejected
        media_4 = MasterMediaAsset(
            id=uuid.uuid4(),
            artisan_id=artisan.id,  # type: ignore[attr-defined]
            tradition_id=craft.id,  # type: ignore[attr-defined]
            sha256_checksum="d" * 64,
            s3_key="vault/manual4.pdf",
            filename="manual4.pdf",
            mime_type="application/pdf",
            file_size_bytes=400000,
            media_type="DOCUMENT",
        )
        session.add(media_4)
        session.flush()

        manual_v4_also_active = LessonManualORM(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            media_asset_id=media_4.id,
            version_number=4,
            is_active=True,
            status="PUBLISHED",
        )
        session.add(manual_v4_also_active)

        with pytest.raises(sa.exc.IntegrityError):
            session.flush()

        session.rollback()

    def test_version_number_uniqueness_per_lesson(
        self, in_memory_db_session: sa.orm.Session, db_prerequisites: dict[str, object]
    ) -> None:
        """Reject duplicate version numbers on the same lesson."""
        session = in_memory_db_session
        craft = db_prerequisites["craft"]
        artisan = db_prerequisites["artisan"]
        media_1 = db_prerequisites["media_1"]
        media_2 = db_prerequisites["media_2"]

        lesson = LessonORM(
            id=uuid.uuid4(),
            tradition_id=craft.id,  # type: ignore[attr-defined]
            artisan_id=artisan.id,  # type: ignore[attr-defined]
            title="Version Test Lesson",
            slug="version-test-lesson",
            status="DRAFT",
        )
        session.add(lesson)
        session.flush()

        m1 = LessonManualORM(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            media_asset_id=media_1.id,  # type: ignore[attr-defined]
            version_number=1,
            is_active=False,
            status="PROCESSING",
        )
        session.add(m1)
        session.flush()

        m2_duplicate_version = LessonManualORM(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            media_asset_id=media_2.id,  # type: ignore[attr-defined]
            version_number=1,  # Duplicate version 1
            is_active=False,
            status="PROCESSING",
        )
        session.add(m2_duplicate_version)

        with pytest.raises(sa.exc.IntegrityError):
            session.flush()

        session.rollback()

    def test_cascade_delete_manual_deletes_chunks(
        self, in_memory_db_session: sa.orm.Session, db_prerequisites: dict[str, object]
    ) -> None:
        """Deleting a LessonManual automatically cascade-deletes all its chunks."""
        session = in_memory_db_session
        craft = db_prerequisites["craft"]
        artisan = db_prerequisites["artisan"]
        media_1 = db_prerequisites["media_1"]
        model = db_prerequisites["model_1024"]

        lesson = LessonORM(
            id=uuid.uuid4(),
            tradition_id=craft.id,  # type: ignore[attr-defined]
            artisan_id=artisan.id,  # type: ignore[attr-defined]
            title="Cascade Test Lesson",
            slug="cascade-test-lesson",
            status="PUBLISHED",
            video_external_url="https://example.com/cascade",
        )
        session.add(lesson)
        session.flush()

        manual = LessonManualORM(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            media_asset_id=media_1.id,  # type: ignore[attr-defined]
            version_number=1,
            is_active=True,
            status="PUBLISHED",
        )
        session.add(manual)
        session.flush()

        chunk = LessonManualChunkORM(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            manual_id=manual.id,
            page_number=1,
            chunk_index=0,
            content="Text before deletion",
            char_count=20,
            word_count=3,
            model_id=model.id,  # type: ignore[attr-defined]
            expected_dimensions=1024,
            embedding=[0.0] * 1024,
        )
        session.add(chunk)
        session.flush()

        chunk_id = chunk.id
        assert session.get(LessonManualChunkORM, chunk_id) is not None

        # Delete the manual
        session.delete(manual)
        session.flush()

        # Chunk must no longer exist
        assert session.get(LessonManualChunkORM, chunk_id) is None

    def test_check_constraint_active_requires_published(
        self, in_memory_db_session: sa.orm.Session, db_prerequisites: dict[str, object]
    ) -> None:
        """Database check constraint rejects is_active=True when status is not PUBLISHED."""
        session = in_memory_db_session
        craft = db_prerequisites["craft"]
        artisan = db_prerequisites["artisan"]
        media_1 = db_prerequisites["media_1"]

        lesson = LessonORM(
            id=uuid.uuid4(),
            tradition_id=craft.id,  # type: ignore[attr-defined]
            artisan_id=artisan.id,  # type: ignore[attr-defined]
            title="Check Constraint Test Lesson",
            slug="check-constraint-test-lesson",
            status="PUBLISHED",
            video_external_url="https://example.com/check",
        )
        session.add(lesson)
        session.flush()

        # is_active=True with status='PROCESSING' must violate chk_manual_active_published
        invalid_manual = LessonManualORM(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            media_asset_id=media_1.id,  # type: ignore[attr-defined]
            version_number=1,
            is_active=True,
            status="PROCESSING",
        )
        session.add(invalid_manual)

        with pytest.raises(sa.exc.IntegrityError):
            session.flush()

        session.rollback()

    def test_cascade_delete_lesson_deletes_manuals_and_chunks(
        self, in_memory_db_session: sa.orm.Session, db_prerequisites: dict[str, object]
    ) -> None:
        """Deleting a Lesson automatically cascade-deletes its manuals and chunks without direct chunk FK."""
        session = in_memory_db_session
        craft = db_prerequisites["craft"]
        artisan = db_prerequisites["artisan"]
        media_1 = db_prerequisites["media_1"]
        model = db_prerequisites["model_1024"]

        lesson = LessonORM(
            id=uuid.uuid4(),
            tradition_id=craft.id,  # type: ignore[attr-defined]
            artisan_id=artisan.id,  # type: ignore[attr-defined]
            title="Full Cascade Lesson",
            slug="full-cascade-lesson",
            status="PUBLISHED",
            video_external_url="https://example.com/full-cascade",
        )
        session.add(lesson)
        session.flush()

        manual = LessonManualORM(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            media_asset_id=media_1.id,  # type: ignore[attr-defined]
            version_number=1,
            is_active=True,
            status="PUBLISHED",
        )
        session.add(manual)
        session.flush()

        chunk = LessonManualChunkORM(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            manual_id=manual.id,
            page_number=1,
            chunk_index=0,
            content="Chunk belonging to full cascade",
            char_count=31,
            word_count=5,
            model_id=model.id,  # type: ignore[attr-defined]
            expected_dimensions=1024,
            embedding=[0.0] * 1024,
        )
        session.add(chunk)
        session.flush()

        l_id, m_id, c_id = lesson.id, manual.id, chunk.id
        assert session.get(LessonORM, l_id) is not None
        assert session.get(LessonManualORM, m_id) is not None
        assert session.get(LessonManualChunkORM, c_id) is not None

        # Delete the lesson
        session.delete(lesson)
        session.flush()

        # Both manual and chunk should be cascade deleted
        assert session.get(LessonORM, l_id) is None
        assert session.get(LessonManualORM, m_id) is None
        assert session.get(LessonManualChunkORM, c_id) is None

    def test_chunk_lesson_relationship_navigation(
        self, in_memory_db_session: sa.orm.Session, db_prerequisites: dict[str, object]
    ) -> None:
        """Chunk ORM model can navigate directly to Lesson via foreign(lesson_id) without direct DB FK."""
        session = in_memory_db_session
        craft = db_prerequisites["craft"]
        artisan = db_prerequisites["artisan"]
        media_1 = db_prerequisites["media_1"]
        model = db_prerequisites["model_1024"]

        lesson = LessonORM(
            id=uuid.uuid4(),
            tradition_id=craft.id,  # type: ignore[attr-defined]
            artisan_id=artisan.id,  # type: ignore[attr-defined]
            title="Navigation Test Lesson",
            slug="navigation-test-lesson",
            status="PUBLISHED",
            video_external_url="https://example.com/nav",
        )
        session.add(lesson)
        session.flush()

        manual = LessonManualORM(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            media_asset_id=media_1.id,  # type: ignore[attr-defined]
            version_number=1,
            is_active=True,
            status="PUBLISHED",
        )
        session.add(manual)
        session.flush()

        chunk = LessonManualChunkORM(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            manual_id=manual.id,
            page_number=1,
            chunk_index=0,
            content="Navigable chunk content",
            char_count=23,
            word_count=3,
            model_id=model.id,  # type: ignore[attr-defined]
            expected_dimensions=1024,
            embedding=[0.0] * 1024,
        )
        session.add(chunk)
        session.flush()

        # Reload chunk from session and navigate to lesson
        loaded_chunk = session.get(LessonManualChunkORM, chunk.id)
        assert loaded_chunk is not None
        assert loaded_chunk.lesson is not None
        assert loaded_chunk.lesson.id == lesson.id
        assert loaded_chunk.lesson.title == "Navigation Test Lesson"


# ===========================================================================
# 4. Alembic Migration Lineage & Specification
# ===========================================================================
class TestLessonMigrationSpecification:
    """Validate migration syntax, lineage continuity, and Supabase RLS posture."""

    def test_migration_file_exists_and_references_parent_head(self) -> None:
        """Verify migration f2c4b8a1d0e9 exists and down_revision is e72f51cfd2db."""
        assert MIGRATION_PATH.is_file(), f"Missing migration file: {MIGRATION_PATH}"
        content = MIGRATION_PATH.read_text(encoding="utf-8")

        # Down revision must be the actual previous Alembic head
        assert (
            'down_revision: str | Sequence[str] | None = "e72f51cfd2db"' in content
            or 'down_revision = "e72f51cfd2db"' in content
        )
        assert 'revision: str = "f2c4b8a1d0e9"' in content or 'revision = "f2c4b8a1d0e9"' in content

    def test_migration_contains_all_three_tables(self) -> None:
        """Verify upgrade creates lessons, lesson_manuals, and lesson_manual_chunks."""
        content = MIGRATION_PATH.read_text(encoding="utf-8")
        assert re.search(r'op\.create_table\(\s*["\']lessons["\']', content) is not None
        assert re.search(r'op\.create_table\(\s*["\']lesson_manuals["\']', content) is not None
        assert (
            re.search(r'op\.create_table\(\s*["\']lesson_manual_chunks["\']', content) is not None
        )

    def test_migration_contains_security_rls_and_privilege_revocations(self) -> None:
        """Verify that Row-Level Security is enabled and PostgREST anon/authenticated grants are revoked."""
        content = MIGRATION_PATH.read_text(encoding="utf-8")

        # RLS enabled on all three tables
        assert "ALTER TABLE public.lessons ENABLE ROW LEVEL SECURITY;" in content
        assert "ALTER TABLE public.lesson_manuals ENABLE ROW LEVEL SECURITY;" in content
        assert "ALTER TABLE public.lesson_manual_chunks ENABLE ROW LEVEL SECURITY;" in content

        # Revocation of direct table access from anon and authenticated
        assert "REVOKE ALL ON TABLE public.lessons FROM anon;" in content
        assert "REVOKE ALL ON TABLE public.lessons FROM authenticated;" in content
        assert "REVOKE ALL ON TABLE public.lesson_manuals FROM anon;" in content
        assert "REVOKE ALL ON TABLE public.lesson_manual_chunks FROM anon;" in content

    def test_migration_contains_partial_unique_index_and_composite_fk(self) -> None:
        """Verify partial unique index on is_active = TRUE and composite FK on (manual_id, lesson_id)."""
        content = MIGRATION_PATH.read_text(encoding="utf-8")

        assert "uq_lesson_active_manual" in content
        assert "is_active = TRUE" in content
        assert "fk_manual_chunk_manual_lesson_composite" in content
        assert "uq_lesson_manuals_id_lesson_id" in content

        # Check check constraint chk_manual_active_published
        assert "chk_manual_active_published" in content
        assert "is_active = FALSE OR status = 'PUBLISHED'" in content

        # Redundant slug index should not exist in migration
        assert "ix_lessons_slug" not in content

        # Redundant single-column FK on lesson_id -> lessons.id should not exist on chunks
        chunks_section = content.split('"lesson_manual_chunks"')[1].split("op.create_index")[0]
        assert "lessons.id" not in chunks_section, (
            "lesson_manual_chunks should not have a direct FK to lessons.id"
        )
