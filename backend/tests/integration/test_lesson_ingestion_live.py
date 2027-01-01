"""Live integration tests for Lesson Manual PDF Ingestion and Persistence against PostgreSQL 16 + pgvector.

Verifies end-to-end against the local development backing services:
1. PDF chunks persist with correct lesson, manual version, page number, and 1024-dim embedding in PostgreSQL.
2. PostgreSQL pgvector cosine distance operations (`<=>`) execute on real persisted chunks.
3. Invalid vector dimensions are strictly rejected by PostgreSQL constraints.
4. Composite foreign keys enforce cross-lesson isolation (preventing chunks referencing a manual of another lesson).
5. Partial unique index (`uq_lesson_active_manual`) strictly enforces at most one active manual per lesson.
6. Sequential version numbering is strictly monotonic under exclusive row lock.
7. Chunk persistence is idempotent and purges old chunks on retries.
8. Failed ingestion leaves the prior active manual published and active.
9. End-to-end PDF ingestion pipeline extracts, chunks, embeds, persists, and atomically activates the manual.
10. Fail-closed consent and authorization enforcement executes before version allocation in PostgreSQL.
"""

from __future__ import annotations

import asyncio
import math
import uuid
from collections.abc import Generator
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.interfaces import EmbeddingProvider
from app.adapters.storage.base import (
    ObjectNotFoundError,
    PresignedUrlResult,
    StorageAdapter,
    StorageObject,
    StorageObjectMetadata,
)
from app.core.errors import AuthorizationError, ValidationError
from app.db.models.lesson import (
    LessonManualChunk as LessonManualChunkORM,
)
from app.db.session import check_database_health, dispose_engine, get_async_session
from app.domain.consent import AccessScope, UsageRights
from app.domain.evidence import MediaType
from app.domain.lessons import (
    LessonDifficulty,
    LessonManualChunk,
    LessonStatus,
    ManualStatus,
)
from app.repositories import (
    AuditRepository,
    ConsentRepository,
    CraftRepository,
    EmbeddingRepository,
    EvidenceRepository,
    LessonRepository,
)
from app.services.pdf_service import ManualIngestionService
from tests.unit.test_pdf_service import build_synthetic_pdf


@pytest.fixture(autouse=True)
def cleanup_engine_after_test() -> Generator[None, None, None]:
    """Ensure connection pool is cleanly disposed after each live integration test."""
    yield
    asyncio.run(dispose_engine())


def _make_1024_unit_vector(active_idx: int = 0) -> list[float]:
    """Create a unit-normalized 1024-dimensional vector with 1.0 at active_idx."""
    vec = [0.0] * 1024
    vec[active_idx % 1024] = 1.0
    return vec


class MockMemoryStorageAdapter(StorageAdapter):
    """In-memory storage adapter for live database testing with synthetic PDF payloads."""

    def __init__(self) -> None:
        self._storage: dict[str, bytes] = {}

    def put_bytes(self, key: str, data: bytes) -> None:
        self._storage[key] = data

    def generate_presigned_put_url(
        self,
        key: str,
        content_type: str = "application/octet-stream",
        expires_in_seconds: int = 900,
    ) -> PresignedUrlResult:
        return PresignedUrlResult(
            url=f"http://mock-storage.local/{key}",
            expires_in_seconds=expires_in_seconds,
            http_method="PUT",
        )

    def generate_presigned_get_url(
        self,
        key: str,
        expires_in_seconds: int = 300,
        response_content_disposition: str | None = None,
    ) -> PresignedUrlResult:
        return PresignedUrlResult(
            url=f"http://mock-storage.local/{key}",
            expires_in_seconds=expires_in_seconds,
            http_method="GET",
        )

    async def head_object(self, key: str) -> StorageObjectMetadata | None:
        if key not in self._storage:
            return None
        data = self._storage[key]
        return StorageObjectMetadata(key=key, content_length=len(data))

    async def get_object(self, key: str) -> StorageObject:
        if key not in self._storage:
            raise ObjectNotFoundError(f"Key not found: {key}")
        data = self._storage[key]
        return StorageObject(
            metadata=StorageObjectMetadata(key=key, content_length=len(data)),
            content=data,
        )

    async def put_object(
        self, key: str, data: bytes, content_type: str = "application/pdf"
    ) -> StorageObjectMetadata:
        self._storage[key] = data
        return StorageObjectMetadata(key=key, content_length=len(data), content_type=content_type)

    async def delete_object(self, key: str) -> bool:
        self._storage.pop(key, None)
        return True

    async def promote_staging_to_vault(
        self,
        staging_key: str,
        vault_key: str,
        expected_sha256: str | None = None,
    ) -> StorageObjectMetadata:
        data = self._storage.get(staging_key, b"")
        self._storage[vault_key] = data
        self._storage.pop(staging_key, None)
        return StorageObjectMetadata(key=vault_key, content_length=len(data))


class ControlledTestEmbeddingProvider(EmbeddingProvider):
    """Deterministic embedding provider returning 1024-dimensional vectors for live testing."""

    def __init__(self, dimension: int = 1024) -> None:
        self.dimension = dimension

    async def embed_texts(
        self, texts: list[str], input_type: str = "DOCUMENT"
    ) -> list[list[float]]:
        val = 1.0 / math.sqrt(self.dimension)
        return [[val] * self.dimension for _ in texts]


# ==============================================================================
# Helper to create prerequisite craft, artisan, and media records
# ==============================================================================


async def _setup_test_prerequisites(session: AsyncSession) -> dict[str, Any]:
    """Create transient test records for user, tradition, artisan, media, model, and lesson."""
    from app.domain.identity import UserRole
    from app.repositories import UserRepository

    craft_repo = CraftRepository(session)
    evidence_repo = EvidenceRepository(session)
    consent_repo = ConsentRepository(session)
    embedding_repo = EmbeddingRepository(session)
    lesson_repo = LessonRepository(session)
    user_repo = UserRepository(session)

    suffix = uuid.uuid4().hex[:8]
    user = await user_repo.create_user(
        email=f"artisan_{suffix}@kaivinai.test",
        username=f"artisan_{suffix}",
        hashed_password="mock_hashed_pw",
        role=UserRole.ARTISAN,
    )
    tradition = await craft_repo.create_tradition(
        name=f"Bronze Casting {suffix}",
        code=f"BRONZE_{suffix.upper()}",
    )
    artisan = await craft_repo.create_artisan(
        artisan_id=user.id,
        user_id=user.id,
        tradition_id=tradition.id,
        full_name=f"Master Sculptor {suffix}",
    )
    media = await evidence_repo.create_master_media(
        artisan_id=artisan.id,
        tradition_id=tradition.id,
        sha256_checksum="a" * 64,
        s3_key=f"vault/{suffix}_manual.pdf",
        filename="sculpture_manual.pdf",
        mime_type="application/pdf",
        file_size_bytes=24500,
        media_type=MediaType.DOCUMENT,
    )
    consent = await consent_repo.create_deed(
        artisan_id=artisan.id,
        media_asset_id=media.id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
        terms_text="Authorized manual processing for craft learning.",
    )
    model = await embedding_repo.get_or_create_model(
        model_name="mock-embedding-1024-v1",
        provider="mock-internal",
        dimension=1024,
        is_active=True,
    )
    lesson = await lesson_repo.create_lesson(
        artisan_id=artisan.id,
        tradition_id=tradition.id,
        title=f"Lost Wax Casting Step by Step {suffix}",
        slug=f"lost-wax-casting-{suffix}",
        difficulty_level=LessonDifficulty.INTERMEDIATE,
        status=LessonStatus.DRAFT,
    )

    return {
        "artisan": artisan,
        "tradition": tradition,
        "media": media,
        "consent": consent,
        "model": model,
        "lesson": lesson,
    }


# ==============================================================================
# Live PostgreSQL Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_live_lesson_manual_chunks_persistence_and_pgvector_query() -> None:
    """Verify chunks persist with 1024-dim vectors in PostgreSQL and support cosine distance queries."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live integration test.")

    async for session in get_async_session():
        async with session.begin_nested():
            data = await _setup_test_prerequisites(session)
            lesson = data["lesson"]
            media = data["media"]
            model = data["model"]
            lesson_repo = LessonRepository(session)

            manual = await lesson_repo.create_manual_version(
                lesson_id=lesson.id,
                media_asset_id=media.id,
            )

            # Persist 3 chunks with distinct unit vectors (orthogonal along axis 0, 1, 2)
            chunks = [
                LessonManualChunk(
                    lesson_id=lesson.id,
                    manual_id=manual.id,
                    page_number=1,
                    chunk_index=0,
                    content="Phase 1: Shape the beeswax core with heated spatulas.",
                    char_count=52,
                    word_count=9,
                    model_id=model.id,
                    expected_dimensions=1024,
                    embedding=_make_1024_unit_vector(0),
                ),
                LessonManualChunk(
                    lesson_id=lesson.id,
                    manual_id=manual.id,
                    page_number=2,
                    chunk_index=1,
                    content="Phase 2: Coat the wax model in clay slurry and dry in shade.",
                    char_count=60,
                    word_count=12,
                    model_id=model.id,
                    expected_dimensions=1024,
                    embedding=_make_1024_unit_vector(1),
                ),
                LessonManualChunk(
                    lesson_id=lesson.id,
                    manual_id=manual.id,
                    page_number=3,
                    chunk_index=2,
                    content="Phase 3: Fire the mould and pour molten bronze alloy at 1050 C.",
                    char_count=65,
                    word_count=12,
                    model_id=model.id,
                    expected_dimensions=1024,
                    embedding=_make_1024_unit_vector(2),
                ),
            ]

            await lesson_repo.persist_chunks(chunks)

            # Verify through repository retrieval
            retrieved_chunks = await lesson_repo.list_chunks_for_manual(manual.id)
            assert len(retrieved_chunks) == 3
            assert retrieved_chunks[0].chunk_index == 0
            assert retrieved_chunks[0].page_number == 1
            assert retrieved_chunks[0].embedding is not None
            assert len(retrieved_chunks[0].embedding) == 1024

            # Verify directly via raw pgvector SQL cosine distance operator (<=>)
            query_vec_str = "[" + ",".join(str(x) for x in _make_1024_unit_vector(1)) + "]"
            raw_sql = text("""
                SELECT chunk_index, page_number, content, (embedding <=> CAST(:qvec AS vector)) AS dist
                FROM lesson_manual_chunks
                WHERE manual_id = :mid
                ORDER BY embedding <=> CAST(:qvec AS vector) ASC
                LIMIT 1;
            """)
            result = await session.execute(raw_sql, {"qvec": query_vec_str, "mid": manual.id})
            top_hit = result.mappings().one()

            # Nearest neighbor must be chunk 1 (cosine distance 0.0 to itself)
            assert top_hit["chunk_index"] == 1
            assert top_hit["page_number"] == 2
            assert abs(float(top_hit["dist"]) - 0.0) < 1e-5


@pytest.mark.asyncio
async def test_live_postgres_rejects_invalid_vector_dimensions() -> None:
    """Verify that PostgreSQL rejects vector dimensions != 1024 via database check constraint."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live integration test.")

    async for session in get_async_session():
        async with session.begin_nested():
            data = await _setup_test_prerequisites(session)
            lesson = data["lesson"]
            media = data["media"]
            model = data["model"]
            lesson_repo = LessonRepository(session)

            manual = await lesson_repo.create_manual_version(
                lesson_id=lesson.id,
                media_asset_id=media.id,
            )

            # Insert ORM chunk with invalid expected_dimensions = 768 directly to test DB constraint
            invalid_chunk = LessonManualChunkORM(
                id=uuid.uuid4(),
                lesson_id=lesson.id,
                manual_id=manual.id,
                page_number=1,
                chunk_index=0,
                content="Invalid vector dimensions",
                char_count=25,
                word_count=3,
                model_id=model.id,
                expected_dimensions=768,  # Violates chk_manual_chunk_dimensions (expected_dimensions = 1024)
                embedding=[0.1] * 1024,
            )
            session.add(invalid_chunk)

            with pytest.raises(IntegrityError) as exc_info:
                await session.flush()

            assert "chk_manual_chunk_dimensions" in str(exc_info.value) or "CheckConstraint" in str(
                exc_info.value
            )


@pytest.mark.asyncio
async def test_live_atomic_activation_under_row_lock() -> None:
    """Verify activate_manual_version transitions target to PUBLISHED/active and marks prior active manual SUPERSEDED."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live integration test.")

    async for session in get_async_session():
        async with session.begin_nested():
            data = await _setup_test_prerequisites(session)
            lesson = data["lesson"]
            media = data["media"]
            model = data["model"]
            lesson_repo = LessonRepository(session)

            # 1. Create and activate Version 1
            v1_manual = await lesson_repo.create_manual_version(
                lesson_id=lesson.id,
                media_asset_id=media.id,
            )
            v1_chunks = [
                LessonManualChunk(
                    lesson_id=lesson.id,
                    manual_id=v1_manual.id,
                    page_number=1,
                    chunk_index=0,
                    content="V1 Content",
                    char_count=10,
                    word_count=2,
                    model_id=model.id,
                    expected_dimensions=1024,
                    embedding=_make_1024_unit_vector(0),
                )
            ]
            await lesson_repo.persist_chunks(v1_chunks)
            activated_v1 = await lesson_repo.activate_manual_version(
                lesson_id=lesson.id,
                manual_id=v1_manual.id,
                total_pages=1,
                pages_with_text=1,
                total_chunks=1,
                total_characters=10,
            )
            assert activated_v1.is_active is True
            assert activated_v1.status == ManualStatus.PUBLISHED

            # 2. Create Version 2
            v2_manual = await lesson_repo.create_manual_version(
                lesson_id=lesson.id,
                media_asset_id=media.id,
            )
            assert v2_manual.version_number == 2
            assert v2_manual.is_active is False
            assert v2_manual.status == ManualStatus.PROCESSING

            # 3. Activating without chunks must fail
            with pytest.raises(ValidationError):
                await lesson_repo.activate_manual_version(
                    lesson_id=lesson.id,
                    manual_id=v2_manual.id,
                    total_pages=1,
                    pages_with_text=1,
                    total_chunks=1,
                    total_characters=20,
                )

            # 4. Persist chunks for V2 and activate
            v2_chunks = [
                LessonManualChunk(
                    lesson_id=lesson.id,
                    manual_id=v2_manual.id,
                    page_number=1,
                    chunk_index=0,
                    content="V2 Updated Content",
                    char_count=18,
                    word_count=3,
                    model_id=model.id,
                    expected_dimensions=1024,
                    embedding=_make_1024_unit_vector(1),
                )
            ]
            await lesson_repo.persist_chunks(v2_chunks)
            activated_v2 = await lesson_repo.activate_manual_version(
                lesson_id=lesson.id,
                manual_id=v2_manual.id,
                total_pages=1,
                pages_with_text=1,
                total_chunks=1,
                total_characters=18,
            )
            assert activated_v2.is_active is True
            assert activated_v2.status == ManualStatus.PUBLISHED

            # 5. Check in PostgreSQL: V1 is now SUPERSEDED and is_active=False
            reloaded_v1 = await lesson_repo.get_manual(v1_manual.id)
            assert reloaded_v1 is not None
            assert reloaded_v1.is_active is False
            assert reloaded_v1.status == ManualStatus.SUPERSEDED

            # Check that get_active_manual returns V2
            active = await lesson_repo.get_active_manual(lesson.id)
            assert active is not None
            assert active.id == v2_manual.id


@pytest.mark.asyncio
async def test_live_postgres_partial_unique_index_enforces_single_active_manual() -> None:
    """Verify that PostgreSQL partial index uq_lesson_active_manual blocks having two active manuals."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live integration test.")

    async for session in get_async_session():
        async with session.begin_nested():
            data = await _setup_test_prerequisites(session)
            lesson = data["lesson"]
            media = data["media"]
            model = data["model"]
            lesson_repo = LessonRepository(session)

            v1 = await lesson_repo.create_manual_version(
                lesson_id=lesson.id, media_asset_id=media.id
            )
            await lesson_repo.persist_chunks(
                [
                    LessonManualChunk(
                        lesson_id=lesson.id,
                        manual_id=v1.id,
                        page_number=1,
                        chunk_index=0,
                        content="Chunk",
                        char_count=5,
                        word_count=1,
                        model_id=model.id,
                        expected_dimensions=1024,
                        embedding=_make_1024_unit_vector(0),
                    )
                ]
            )
            await lesson_repo.activate_manual_version(
                lesson_id=lesson.id,
                manual_id=v1.id,
                total_pages=1,
                pages_with_text=1,
                total_chunks=1,
                total_characters=5,
            )

            v2 = await lesson_repo.create_manual_version(
                lesson_id=lesson.id, media_asset_id=media.id
            )

            # Try to force v2 is_active=True directly in PostgreSQL while v1 is still active
            # Using sub-savepoint so transaction can cleanly recover
            try:
                async with session.begin_nested():
                    await session.execute(
                        text(
                            "UPDATE lesson_manuals SET is_active = TRUE, status = 'PUBLISHED' WHERE id = :v2_id"
                        ),
                        {"v2_id": v2.id},
                    )
                    await session.flush()
                pytest.fail(
                    "Expected IntegrityError on uq_lesson_active_manual partial index violation."
                )
            except IntegrityError as exc:
                assert "uq_lesson_active_manual" in str(exc)


@pytest.mark.asyncio
async def test_live_sequential_version_numbering_under_row_lock() -> None:
    """Verify sequential manual version allocation (1, 2, 3) is strictly monotonic in PostgreSQL."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live integration test.")

    async for session in get_async_session():
        async with session.begin_nested():
            data = await _setup_test_prerequisites(session)
            lesson = data["lesson"]
            media = data["media"]
            lesson_repo = LessonRepository(session)

            m1 = await lesson_repo.create_manual_version(
                lesson_id=lesson.id, media_asset_id=media.id
            )
            m2 = await lesson_repo.create_manual_version(
                lesson_id=lesson.id, media_asset_id=media.id
            )
            m3 = await lesson_repo.create_manual_version(
                lesson_id=lesson.id, media_asset_id=media.id
            )

            assert m1.version_number == 1
            assert m2.version_number == 2
            assert m3.version_number == 3


@pytest.mark.asyncio
async def test_live_persist_chunks_idempotency_clears_old_chunks() -> None:
    """Verify persist_chunks purges prior chunks for the same manual version without duplicate errors."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live integration test.")

    async for session in get_async_session():
        async with session.begin_nested():
            data = await _setup_test_prerequisites(session)
            lesson = data["lesson"]
            media = data["media"]
            model = data["model"]
            lesson_repo = LessonRepository(session)

            manual = await lesson_repo.create_manual_version(
                lesson_id=lesson.id, media_asset_id=media.id
            )

            # Initial run: 2 chunks
            chunks_v1 = [
                LessonManualChunk(
                    lesson_id=lesson.id,
                    manual_id=manual.id,
                    page_number=1,
                    chunk_index=0,
                    content="Old Chunk 0",
                    char_count=11,
                    word_count=3,
                    model_id=model.id,
                    expected_dimensions=1024,
                    embedding=_make_1024_unit_vector(0),
                ),
                LessonManualChunk(
                    lesson_id=lesson.id,
                    manual_id=manual.id,
                    page_number=1,
                    chunk_index=1,
                    content="Old Chunk 1",
                    char_count=11,
                    word_count=3,
                    model_id=model.id,
                    expected_dimensions=1024,
                    embedding=_make_1024_unit_vector(1),
                ),
            ]
            await lesson_repo.persist_chunks(chunks_v1)
            assert len(await lesson_repo.list_chunks_for_manual(manual.id)) == 2

            # Retry run: 3 chunks
            chunks_v2 = [
                LessonManualChunk(
                    lesson_id=lesson.id,
                    manual_id=manual.id,
                    page_number=1,
                    chunk_index=0,
                    content="New Chunk 0",
                    char_count=11,
                    word_count=3,
                    model_id=model.id,
                    expected_dimensions=1024,
                    embedding=_make_1024_unit_vector(2),
                ),
                LessonManualChunk(
                    lesson_id=lesson.id,
                    manual_id=manual.id,
                    page_number=1,
                    chunk_index=1,
                    content="New Chunk 1",
                    char_count=11,
                    word_count=3,
                    model_id=model.id,
                    expected_dimensions=1024,
                    embedding=_make_1024_unit_vector(3),
                ),
                LessonManualChunk(
                    lesson_id=lesson.id,
                    manual_id=manual.id,
                    page_number=2,
                    chunk_index=2,
                    content="New Chunk 2",
                    char_count=11,
                    word_count=3,
                    model_id=model.id,
                    expected_dimensions=1024,
                    embedding=_make_1024_unit_vector(4),
                ),
            ]
            await lesson_repo.persist_chunks(chunks_v2)

            persisted = await lesson_repo.list_chunks_for_manual(manual.id)
            assert len(persisted) == 3
            assert persisted[0].content == "New Chunk 0"
            assert persisted[2].page_number == 2


@pytest.mark.asyncio
async def test_live_cross_lesson_chunk_rejected_by_composite_fk() -> None:
    """Verify composite foreign key fk_manual_chunk_manual_lesson_composite prevents cross-lesson chunks."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live integration test.")

    async for session in get_async_session():
        async with session.begin_nested():
            data = await _setup_test_prerequisites(session)
            lesson_a = data["lesson"]
            artisan = data["artisan"]
            tradition = data["tradition"]
            media = data["media"]
            model = data["model"]
            lesson_repo = LessonRepository(session)

            # Create Lesson B
            lesson_b = await lesson_repo.create_lesson(
                artisan_id=artisan.id,
                tradition_id=tradition.id,
                title="Lesson B Different Craft",
                slug=f"lesson-b-{uuid.uuid4().hex[:6]}",
            )

            # Manual A belongs to Lesson A
            manual_a = await lesson_repo.create_manual_version(
                lesson_id=lesson_a.id,
                media_asset_id=media.id,
            )

            # Attempt to insert chunk referencing manual_a.id but lesson_b.id
            invalid_chunk = LessonManualChunkORM(
                id=uuid.uuid4(),
                lesson_id=lesson_b.id,  # Mismatched lesson!
                manual_id=manual_a.id,
                page_number=1,
                chunk_index=0,
                content="Cross-lesson illegal chunk",
                char_count=26,
                word_count=3,
                model_id=model.id,
                expected_dimensions=1024,
                embedding=_make_1024_unit_vector(0),
            )
            session.add(invalid_chunk)

            with pytest.raises(IntegrityError) as exc_info:
                await session.flush()

            assert "fk_manual_chunk_manual_lesson_composite" in str(exc_info.value)


@pytest.mark.asyncio
async def test_live_failed_ingestion_preserves_previous_active_manual() -> None:
    """Verify that recording a failure on candidate manual version keeps prior active manual intact."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live integration test.")

    async for session in get_async_session():
        async with session.begin_nested():
            data = await _setup_test_prerequisites(session)
            lesson = data["lesson"]
            media = data["media"]
            model = data["model"]
            lesson_repo = LessonRepository(session)

            # Active V1
            v1 = await lesson_repo.create_manual_version(
                lesson_id=lesson.id, media_asset_id=media.id
            )
            await lesson_repo.persist_chunks(
                [
                    LessonManualChunk(
                        lesson_id=lesson.id,
                        manual_id=v1.id,
                        page_number=1,
                        chunk_index=0,
                        content="V1 Valid",
                        char_count=8,
                        word_count=2,
                        model_id=model.id,
                        expected_dimensions=1024,
                        embedding=_make_1024_unit_vector(0),
                    )
                ]
            )
            await lesson_repo.activate_manual_version(
                lesson_id=lesson.id,
                manual_id=v1.id,
                total_pages=1,
                pages_with_text=1,
                total_chunks=1,
                total_characters=8,
            )

            # V2 fails during processing
            v2 = await lesson_repo.create_manual_version(
                lesson_id=lesson.id, media_asset_id=media.id
            )
            failed_v2 = await lesson_repo.record_manual_failure(
                manual_id=v2.id,
                error_message="CORRUPTED_PDF_REJECTED: File was corrupt",
                is_scanned_only=False,
            )
            assert failed_v2 is not None
            assert failed_v2.status == ManualStatus.FAILED
            assert failed_v2.is_active is False

            # V1 must still be active and published
            active_manual = await lesson_repo.get_active_manual(lesson.id)
            assert active_manual is not None
            assert active_manual.id == v1.id
            assert active_manual.status == ManualStatus.PUBLISHED
            assert active_manual.is_active is True


@pytest.mark.asyncio
async def test_live_end_to_end_pipeline_with_real_pdf_and_pgvector() -> None:
    """Verify complete end-to-end ingestion pipeline with synthetic PDF against PostgreSQL 16 + pgvector."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live integration test.")

    async for session in get_async_session():
        async with session.begin_nested():
            data = await _setup_test_prerequisites(session)
            artisan = data["artisan"]
            media = data["media"]
            lesson = data["lesson"]

            lesson_repo = LessonRepository(session)
            evidence_repo = EvidenceRepository(session)
            consent_repo = ConsentRepository(session)
            embedding_repo = EmbeddingRepository(session)
            audit_repo = AuditRepository(session)

            # Generate synthetic 3-page PDF
            page1 = "Page 1: Mix fine kaolin clay with river silt in a 3 to 1 ratio."
            page2 = "Page 2: Center clay on pottery wheel with steady hand pressure."
            page3 = "Page 3: Fire the earthenware piece in kiln at 900 degrees Celsius."
            pdf_bytes = build_synthetic_pdf([page1, page2, page3])

            storage_adapter = MockMemoryStorageAdapter()
            storage_adapter.put_bytes(media.s3_key, pdf_bytes)

            provider = ControlledTestEmbeddingProvider(dimension=1024)

            service = ManualIngestionService(
                lesson_repo=lesson_repo,
                evidence_repo=evidence_repo,
                consent_repo=consent_repo,
                embedding_repo=embedding_repo,
                storage_adapter=storage_adapter,
                embedding_provider=provider,
                audit_repo=audit_repo,
                default_model_name="mock-embedding-1024-v1",
                default_dimension=1024,
            )

            result = await service.ingest_manual(
                lesson_id=lesson.id,
                media_asset_id=media.id,
                artisan_id=artisan.id,
                raise_on_failure=True,
            )

            # 1. Pipeline result checks
            assert result.status == ManualStatus.PUBLISHED
            assert result.is_active is True
            assert result.total_pages == 3
            assert result.pages_with_text == 3
            assert result.total_chunks == 3
            assert result.is_scanned_only is False

            # 2. Verify chunks persisted in PostgreSQL
            persisted_chunks = await lesson_repo.list_chunks_for_manual(result.manual_id)
            assert len(persisted_chunks) == 3
            for idx, chunk in enumerate(persisted_chunks):
                assert chunk.chunk_index == idx
                assert chunk.page_number == idx + 1
                assert chunk.embedding is not None
                assert len(chunk.embedding) == 1024
                assert chunk.lesson_id == lesson.id

            # 3. Direct pgvector query against PostgreSQL database
            query_stmt = text("""
                SELECT chunk_index, page_number, content, (embedding <=> CAST(:qvec AS vector)) AS dist
                FROM lesson_manual_chunks
                WHERE manual_id = :mid
                ORDER BY dist ASC;
            """)
            qvec = "[" + ",".join(str(1.0 / math.sqrt(1024)) for _ in range(1024)) + "]"
            res = await session.execute(query_stmt, {"qvec": qvec, "mid": result.manual_id})
            rows = res.mappings().all()
            assert len(rows) == 3
            assert all(float(r["dist"]) < 1e-4 for r in rows)


@pytest.mark.asyncio
async def test_live_ingestion_fails_closed_on_revoked_consent() -> None:
    """Verify that revoked consent deed fails closed before creating manual in PostgreSQL."""
    if not await check_database_health():
        pytest.skip("Local PostgreSQL backing service is offline; skipping live integration test.")

    async for session in get_async_session():
        async with session.begin_nested():
            data = await _setup_test_prerequisites(session)
            artisan = data["artisan"]
            media = data["media"]
            consent = data["consent"]
            lesson = data["lesson"]

            lesson_repo = LessonRepository(session)
            evidence_repo = EvidenceRepository(session)
            consent_repo = ConsentRepository(session)
            embedding_repo = EmbeddingRepository(session)
            audit_repo = AuditRepository(session)

            # Revoke consent
            await consent_repo.revoke_deed(consent.id)

            service = ManualIngestionService(
                lesson_repo=lesson_repo,
                evidence_repo=evidence_repo,
                consent_repo=consent_repo,
                embedding_repo=embedding_repo,
                storage_adapter=MockMemoryStorageAdapter(),
                embedding_provider=ControlledTestEmbeddingProvider(dimension=1024),
                audit_repo=audit_repo,
            )

            with pytest.raises(AuthorizationError) as exc_info:
                await service.ingest_manual(
                    lesson_id=lesson.id,
                    media_asset_id=media.id,
                    artisan_id=artisan.id,
                )

            assert exc_info.value.code == "CONSENT_REVOKED"

            # Invariant: No manual was created in PostgreSQL
            manuals = await lesson_repo.list_manuals_for_lesson(lesson.id)
            assert len(manuals) == 0
