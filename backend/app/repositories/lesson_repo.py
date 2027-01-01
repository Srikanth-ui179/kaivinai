"""Lesson Repository for Lessons, LessonManuals, and LessonManualChunks.

Translates between SQLAlchemy ORM persistence models and pure domain entities.
Manages:
- lessons CRUD and row locking
- lesson_manuals version allocation, status lifecycle, and atomic activation
- lesson_manual_chunks persistence with dimension verification
"""

import math
import uuid

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError, ValidationError
from app.db.base import generate_uuid7, utc_now
from app.db.models.lesson import (
    Lesson as LessonORM,
)
from app.db.models.lesson import (
    LessonManual as LessonManualORM,
)
from app.db.models.lesson import (
    LessonManualChunk as LessonManualChunkORM,
)
from app.domain.lessons import (
    Lesson,
    LessonDifficulty,
    LessonManual,
    LessonManualChunk,
    LessonStatus,
    ManualStatus,
)


def _to_domain_lesson(orm: LessonORM) -> Lesson:
    return Lesson(
        id=orm.id,
        artisan_id=orm.artisan_id,
        tradition_id=orm.tradition_id,
        title=orm.title,
        slug=orm.slug,
        description=orm.description,
        difficulty_level=LessonDifficulty(orm.difficulty_level),
        status=LessonStatus(orm.status),
        video_media_id=orm.video_media_id,
        video_external_url=orm.video_external_url,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_manual(orm: LessonManualORM) -> LessonManual:
    return LessonManual(
        id=orm.id,
        lesson_id=orm.lesson_id,
        media_asset_id=orm.media_asset_id,
        version_number=orm.version_number,
        status=ManualStatus(orm.status),
        is_active=orm.is_active,
        total_pages=orm.total_pages,
        pages_with_text=orm.pages_with_text,
        total_chunks=orm.total_chunks,
        total_characters=orm.total_characters,
        is_scanned_only=orm.is_scanned_only,
        processing_error=orm.processing_error,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_domain_chunk(orm: LessonManualChunkORM) -> LessonManualChunk:
    raw_vec = orm.embedding
    vec_list: list[float] | None = None
    if raw_vec is not None:
        if isinstance(raw_vec, (list, tuple)):
            vec_list = [float(x) for x in raw_vec]
        elif hasattr(raw_vec, "__iter__"):
            vec_list = [float(x) for x in raw_vec]
    return LessonManualChunk(
        id=orm.id,
        lesson_id=orm.lesson_id,
        manual_id=orm.manual_id,
        page_number=orm.page_number,
        chunk_index=orm.chunk_index,
        content=orm.content,
        char_count=orm.char_count,
        word_count=orm.word_count,
        model_id=orm.model_id,
        expected_dimensions=orm.expected_dimensions,
        embedding=vec_list,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


class LessonRepository:
    """Async repository for Lessons, LessonManuals, and LessonManualChunks."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_lesson(self, lesson_id: uuid.UUID) -> Lesson | None:
        """Fetch a lesson by primary key."""
        stmt = select(LessonORM).where(LessonORM.id == lesson_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_lesson(orm) if orm else None

    async def list_published_lessons(self, limit: int = 50, offset: int = 0) -> list[Lesson]:
        """List published lessons ordered by created_at descending."""
        stmt = (
            select(LessonORM)
            .where(LessonORM.status == LessonStatus.PUBLISHED.value)
            .order_by(LessonORM.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return [_to_domain_lesson(orm) for orm in result.scalars().all()]

    async def get_lesson_for_update(self, lesson_id: uuid.UUID) -> Lesson | None:
        """Fetch lesson with an exclusive row lock (FOR UPDATE)."""
        stmt = select(LessonORM).where(LessonORM.id == lesson_id).with_for_update()
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_lesson(orm) if orm else None

    async def create_lesson(
        self,
        artisan_id: uuid.UUID,
        tradition_id: uuid.UUID,
        title: str,
        slug: str,
        description: str | None = None,
        difficulty_level: LessonDifficulty = LessonDifficulty.BEGINNER,
        status: LessonStatus = LessonStatus.DRAFT,
        video_media_id: uuid.UUID | None = None,
        video_external_url: str | None = None,
        lesson_id: uuid.UUID | None = None,
    ) -> Lesson:
        """Create a new craft lesson record."""
        domain_entity = Lesson(
            id=lesson_id or generate_uuid7(),
            artisan_id=artisan_id,
            tradition_id=tradition_id,
            title=title,
            slug=slug,
            description=description,
            difficulty_level=difficulty_level,
            status=status,
            video_media_id=video_media_id,
            video_external_url=video_external_url,
        )
        orm = LessonORM(
            id=domain_entity.id,
            artisan_id=artisan_id,
            tradition_id=tradition_id,
            title=title,
            slug=slug,
            description=description,
            difficulty_level=difficulty_level.value,
            status=status.value,
            video_media_id=video_media_id,
            video_external_url=video_external_url,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_lesson(orm)

    async def list_lessons_by_artisan(
        self, artisan_id: uuid.UUID, limit: int = 50, offset: int = 0
    ) -> list[Lesson]:
        """List lessons authored by a specific artisan ordered by created_at descending."""
        stmt = (
            select(LessonORM)
            .where(LessonORM.artisan_id == artisan_id)
            .order_by(LessonORM.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return [_to_domain_lesson(orm) for orm in result.scalars().all()]

    async def update_lesson_status(
        self, lesson_id: uuid.UUID, status: LessonStatus
    ) -> Lesson | None:
        """Update the publishing lifecycle status of a lesson."""
        stmt = (
            update(LessonORM)
            .where(LessonORM.id == lesson_id)
            .values(
                status=status.value,
                updated_at=utc_now(),
            )
            .returning(LessonORM)
        )
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        if orm is not None:
            await self._session.flush()
            return _to_domain_lesson(orm)
        return None

    async def get_manual(self, manual_id: uuid.UUID) -> LessonManual | None:
        """Fetch a manual by primary key."""
        stmt = select(LessonManualORM).where(LessonManualORM.id == manual_id)
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_manual(orm) if orm else None

    async def get_active_manual(self, lesson_id: uuid.UUID) -> LessonManual | None:
        """Fetch the currently active (published) manual for a lesson."""
        stmt = select(LessonManualORM).where(
            LessonManualORM.lesson_id == lesson_id,
            LessonManualORM.is_active == True,  # noqa: E712
        )
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        return _to_domain_manual(orm) if orm else None

    async def list_manuals_for_lesson(self, lesson_id: uuid.UUID) -> list[LessonManual]:
        """List all manuals for a lesson ordered by version descending."""
        stmt = (
            select(LessonManualORM)
            .where(LessonManualORM.lesson_id == lesson_id)
            .order_by(LessonManualORM.version_number.desc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_manual(row) for row in result.scalars().all()]

    async def create_manual_version(
        self,
        lesson_id: uuid.UUID,
        media_asset_id: uuid.UUID,
        manual_id: uuid.UUID | None = None,
    ) -> LessonManual:
        """Safely allocate next sequential version number and insert manual in PROCESSING status."""
        lesson_stmt = select(LessonORM).where(LessonORM.id == lesson_id).with_for_update()
        lesson_res = await self._session.execute(lesson_stmt)
        if lesson_res.scalar_one_or_none() is None:
            raise NotFoundError(f"Lesson '{lesson_id}' not found.")

        version_stmt = select(func.coalesce(func.max(LessonManualORM.version_number), 0)).where(
            LessonManualORM.lesson_id == lesson_id
        )
        max_ver = (await self._session.execute(version_stmt)).scalar() or 0
        next_ver = max_ver + 1

        orm = LessonManualORM(
            id=manual_id or generate_uuid7(),
            lesson_id=lesson_id,
            media_asset_id=media_asset_id,
            version_number=next_ver,
            status=ManualStatus.PROCESSING.value,
            is_active=False,
            total_pages=0,
            pages_with_text=0,
            total_chunks=0,
            total_characters=0,
            is_scanned_only=False,
            processing_error=None,
        )
        self._session.add(orm)
        await self._session.flush()
        return _to_domain_manual(orm)

    async def record_manual_failure(
        self,
        manual_id: uuid.UUID,
        error_message: str,
        is_scanned_only: bool = False,
        total_pages: int = 0,
    ) -> LessonManual | None:
        """Mark manual version as FAILED with a safe error category and metrics."""
        stmt = (
            update(LessonManualORM)
            .where(LessonManualORM.id == manual_id)
            .values(
                status=ManualStatus.FAILED.value,
                is_active=False,
                processing_error=error_message,
                is_scanned_only=is_scanned_only,
                total_pages=total_pages,
                updated_at=utc_now(),
            )
            .returning(LessonManualORM)
        )
        result = await self._session.execute(stmt)
        orm = result.scalar_one_or_none()
        if orm is not None:
            await self._session.flush()
            return _to_domain_manual(orm)
        return None

    async def persist_chunks(
        self,
        chunks: list[LessonManualChunk],
    ) -> None:
        """Persist chunks for a manual version. Idempotently purges any prior chunks for this manual."""
        if not chunks:
            return
        manual_id = chunks[0].manual_id
        await self._session.execute(
            delete(LessonManualChunkORM).where(LessonManualChunkORM.manual_id == manual_id)
        )
        for chunk in chunks:
            orm = LessonManualChunkORM(
                id=chunk.id,
                lesson_id=chunk.lesson_id,
                manual_id=chunk.manual_id,
                page_number=chunk.page_number,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                char_count=chunk.char_count,
                word_count=chunk.word_count,
                model_id=chunk.model_id,
                expected_dimensions=chunk.expected_dimensions,
                embedding=chunk.embedding,
            )
            self._session.add(orm)
        await self._session.flush()

    async def list_chunks_for_manual(self, manual_id: uuid.UUID) -> list[LessonManualChunk]:
        """Fetch all chunks belonging to a manual ordered by chunk_index."""
        stmt = (
            select(LessonManualChunkORM)
            .where(LessonManualChunkORM.manual_id == manual_id)
            .order_by(LessonManualChunkORM.chunk_index.asc())
        )
        result = await self._session.execute(stmt)
        return [_to_domain_chunk(row) for row in result.scalars().all()]

    async def activate_manual_version(
        self,
        lesson_id: uuid.UUID,
        manual_id: uuid.UUID,
        total_pages: int,
        pages_with_text: int,
        total_chunks: int,
        total_characters: int,
        is_scanned_only: bool = False,
    ) -> LessonManual:
        """Atomically activate manual version under exclusive lock, marking prior active manual SUPERSEDED."""
        lesson_stmt = select(LessonORM).where(LessonORM.id == lesson_id).with_for_update()
        lesson_res = await self._session.execute(lesson_stmt)
        if lesson_res.scalar_one_or_none() is None:
            raise NotFoundError(f"Lesson '{lesson_id}' not found.")

        target_manual_stmt = (
            select(LessonManualORM)
            .where(
                LessonManualORM.id == manual_id,
                LessonManualORM.lesson_id == lesson_id,
            )
            .with_for_update()
        )
        manual_orm = (await self._session.execute(target_manual_stmt)).scalar_one_or_none()
        if manual_orm is None:
            raise NotFoundError(f"Manual '{manual_id}' not found for lesson '{lesson_id}'.")

        chunk_count_stmt = select(func.count(LessonManualChunkORM.id)).where(
            LessonManualChunkORM.manual_id == manual_id
        )
        persisted_chunks = (await self._session.execute(chunk_count_stmt)).scalar() or 0
        if persisted_chunks == 0 or persisted_chunks != total_chunks:
            raise ValidationError(
                f"Cannot activate manual: expected {total_chunks} valid chunks, found {persisted_chunks} persisted."
            )

        # Deactivate currently active manual(s) for this lesson -> SUPERSEDED
        await self._session.execute(
            update(LessonManualORM)
            .where(
                LessonManualORM.lesson_id == lesson_id,
                LessonManualORM.is_active == True,  # noqa: E712
                LessonManualORM.id != manual_id,
            )
            .values(
                is_active=False,
                status=ManualStatus.SUPERSEDED.value,
                updated_at=utc_now(),
            )
        )

        # Activate target manual -> PUBLISHED
        manual_orm.is_active = True
        manual_orm.status = ManualStatus.PUBLISHED.value
        manual_orm.total_pages = total_pages
        manual_orm.pages_with_text = pages_with_text
        manual_orm.total_chunks = total_chunks
        manual_orm.total_characters = total_characters
        manual_orm.is_scanned_only = is_scanned_only
        manual_orm.processing_error = None
        manual_orm.updated_at = utc_now()

        await self._session.flush()
        return _to_domain_manual(manual_orm)

    async def search_active_manual_chunks(
        self,
        lesson_id: uuid.UUID,
        query_vector: list[float],
        top_k: int = 5,
        min_similarity: float = 0.0,
    ) -> list[tuple[LessonManualChunk, float, int]]:
        """Retrieve chunks strictly belonging to the currently active, published manual for a lesson.

        Enforces:
        1. Dimension validation on query vector (must match 1024).
        2. SQL-level join and filter ensuring chunk belongs to active published manual:
           - chunk.lesson_id == lesson_id
           - manual.lesson_id == lesson_id
           - manual.is_active == TRUE
           - manual.status == 'PUBLISHED'
        3. Cosine distance ordering (<=>) with limit.
        4. Cosine similarity computation: sim = 1.0 - dist.
        """
        if len(query_vector) != 1024:
            raise ValidationError(
                f"Query vector dimension ({len(query_vector)}) must equal 1024.",
                code="EMBEDDING_DIMENSION_MISMATCH",
            )

        # Check dialect for SQLite fallback in isolated in-memory unit tests
        bind = self._session.bind
        dialect_name = bind.dialect.name if bind else "postgresql"

        if dialect_name == "sqlite":
            stmt = (
                select(LessonManualChunkORM, LessonManualORM.version_number)
                .join(
                    LessonManualORM,
                    (LessonManualChunkORM.manual_id == LessonManualORM.id)
                    & (LessonManualChunkORM.lesson_id == LessonManualORM.lesson_id),
                )
                .where(
                    LessonManualChunkORM.lesson_id == lesson_id,
                    LessonManualORM.lesson_id == lesson_id,
                    LessonManualORM.is_active == True,  # noqa: E712
                    LessonManualORM.status == ManualStatus.PUBLISHED.value,
                )
            )
            result = await self._session.execute(stmt)
            scored: list[tuple[LessonManualChunk, float, int]] = []
            for row in result.all():
                chunk_orm = row[0]
                ver_num = int(row[1])
                dom_chunk = _to_domain_chunk(chunk_orm)
                vec = dom_chunk.embedding or []
                if len(vec) == 1024:
                    dot = sum(a * b for a, b in zip(query_vector, vec, strict=False))
                    mag_q = math.sqrt(sum(a * a for a in query_vector))
                    mag_v = math.sqrt(sum(b * b for b in vec))
                    sim = (dot / (mag_q * mag_v)) if (mag_q > 0 and mag_v > 0) else 0.0
                    if sim >= min_similarity:
                        scored.append((dom_chunk, sim, ver_num))
            scored.sort(key=lambda x: (x[1], -x[0].chunk_index), reverse=True)
            return scored[:top_k]

        # PostgreSQL: Pure pgvector cosine distance operator (<=>)
        dist_col = LessonManualChunkORM.embedding.cosine_distance(query_vector)
        pg_stmt = (
            select(
                LessonManualChunkORM,
                dist_col.label("distance"),
                LessonManualORM.version_number,
            )
            .join(
                LessonManualORM,
                (LessonManualChunkORM.manual_id == LessonManualORM.id)
                & (LessonManualChunkORM.lesson_id == LessonManualORM.lesson_id),
            )
            .where(
                LessonManualChunkORM.lesson_id == lesson_id,
                LessonManualORM.lesson_id == lesson_id,
                LessonManualORM.is_active == True,  # noqa: E712
                LessonManualORM.status == ManualStatus.PUBLISHED.value,
            )
            .order_by(dist_col.asc(), LessonManualChunkORM.chunk_index.asc())
            .limit(top_k)
        )
        pg_result = await self._session.execute(pg_stmt)
        matches: list[tuple[LessonManualChunk, float, int]] = []
        for chunk_orm, raw_dist, raw_ver_num in pg_result.all():
            dist = float(raw_dist)
            ver_num = int(raw_ver_num)
            sim = 1.0 - dist
            if sim >= min_similarity:
                matches.append((_to_domain_chunk(chunk_orm), sim, ver_num))
        return matches
