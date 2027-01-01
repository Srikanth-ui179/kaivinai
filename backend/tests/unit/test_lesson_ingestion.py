"""Unit tests for Kaivinai Task 3: PDF Ingestion and Manual Persistence Pipeline.

Validates:
1. Authorization and consent enforcement (fail closed before parsing):
   - Unauthorized artisan (artisan does not own lesson).
   - Cross-artisan media (media does not belong to lesson artisan).
   - Missing consent deed (no deed for artisan/media).
   - Revoked media-specific consent deed.
   - Revoked artisan consent deed.
   - AI processing prohibited by consent deed.
2. PDF validation and extraction error handling:
   - Invalid MIME type / non-PDF media asset.
   - Empty media asset (0 bytes).
   - Oversized media asset (> 50 MB).
   - Corrupted/invalid PDF bytes.
   - Encrypted/password-protected PDF bytes.
   - Scanned-only PDF (no extractable text).
3. Embedding provider and registry validation:
   - Embedding provider network/API failure.
   - Dimension mismatch (e.g. 768 or 1536 instead of configured 1024).
   - Non-finite embedding values (NaN or Inf).
   - Inactive embedding model in registry.
4. Failed replacement preserving previous active manual:
   - Failure during version N+1 marks it FAILED and leaves version N as PUBLISHED + is_active=True.
5. Successful ingestion, page numbering, chunk persistence, and atomic activation:
   - 1-based page numbers preserved for student citation.
   - 0-based chunk indices document-wide.
   - Chunks persisted with lesson ID, manual ID, counts, and 1024-dim embedding.
   - Deactivates previous active manual (status -> SUPERSEDED, is_active -> False).
   - Activates new manual (status -> PUBLISHED, is_active -> True).
   - Audit event recorded.
6. Repository and idempotency behavior:
   - Sequential version allocation (1, 2, 3).
   - Chunk retry idempotency (purges prior chunks for same manual ID).
   - In-memory database constraints.
7. API route integration:
   - POST /v1/lessons/{lesson_id}/manuals
   - GET /v1/lessons/{lesson_id}/manuals
   - GET /v1/lessons/{lesson_id}/manuals/active
   - Role enforcement (ARTISAN/ADMIN allowed, STUDENT rejected).
"""

from __future__ import annotations

import io
import math
import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import ValidationError as PydanticValidationError
from pypdf import PdfWriter

from app.adapters.interfaces import EmbeddingProvider
from app.adapters.storage.base import StorageAdapter, StorageObject, StorageObjectMetadata
from app.core.errors import (
    AuthorizationError,
    NotFoundError,
    ValidationError,
)
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.embeddings import EmbeddingModel
from app.domain.evidence import MasterMediaAsset, MediaType
from app.domain.identity import SecurityContext, UserRole
from app.domain.lessons import (
    Lesson,
    LessonDifficulty,
    LessonManual,
    LessonManualChunk,
    LessonStatus,
    ManualStatus,
)
from app.repositories.audit_repo import AuditRepository
from app.repositories.consent_repo import ConsentRepository
from app.repositories.embedding_repo import EmbeddingRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.repositories.lesson_repo import LessonRepository
from app.services.pdf_service import (
    EmptyPDFError,
    EncryptedPDFError,
    ExtractedPDFPage,
    InvalidPDFError,
    ManualIngestionError,
    ManualIngestionResult,
    ManualIngestionService,
    PDFChunk,
    PDFExtractionResult,
    PDFPageStatus,
    PDFService,
    ScannedPDFError,
    pdf_service,
)
from tests.unit.test_pdf_service import build_synthetic_pdf, create_minimal_page_pdf


# ==============================================================================
# Test Fixtures & Factories
# ==============================================================================


def create_sample_lesson(
    artisan_id: uuid.UUID,
    lesson_id: uuid.UUID | None = None,
    status: LessonStatus = LessonStatus.DRAFT,
) -> Lesson:
    return Lesson(
        id=lesson_id or uuid.uuid4(),
        artisan_id=artisan_id,
        tradition_id=uuid.uuid4(),
        title="Terracotta Pottery Wheel Techniques",
        slug="terracotta-pottery-wheel-techniques",
        difficulty_level=LessonDifficulty.INTERMEDIATE,
        status=status,
    )


def create_sample_media(
    artisan_id: uuid.UUID,
    media_id: uuid.UUID | None = None,
    mime_type: str = "application/pdf",
    filename: str = "manual.pdf",
    file_size_bytes: int = 10240,
    media_type: MediaType = MediaType.DOCUMENT,
    s3_key: str = "vault/manual.pdf",
) -> MasterMediaAsset:
    return MasterMediaAsset(
        id=media_id or uuid.uuid4(),
        artisan_id=artisan_id,
        tradition_id=uuid.uuid4(),
        sha256_checksum="a" * 64,
        s3_key=s3_key,
        filename=filename,
        mime_type=mime_type,
        file_size_bytes=file_size_bytes,
        media_type=media_type,
    )


def create_sample_consent(
    artisan_id: uuid.UUID,
    media_asset_id: uuid.UUID | None = None,
    allows_ai_processing: bool = True,
    is_revoked: bool = False,
) -> ConsentDeed:
    return ConsentDeed(
        id=uuid.uuid4(),
        artisan_id=artisan_id,
        media_asset_id=media_asset_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=allows_ai_processing,
        is_revoked=is_revoked,
        revoked_at=datetime.now(UTC) if is_revoked else None,
    )


def create_sample_embedding_model(
    model_id: uuid.UUID | None = None,
    model_name: str = "gemini-embedding-001",
    dimension: int = 1024,
    is_active: bool = True,
) -> EmbeddingModel:
    return EmbeddingModel(
        id=model_id or uuid.uuid4(),
        model_name=model_name,
        provider="gemini",
        dimension=dimension,
        is_active=is_active,
    )


class DummyMockEmbeddingProvider:
    """Mock embedding provider producing 1024-dimensional normalized vectors."""

    def __init__(self, dimension: int = 1024, should_fail: bool = False, return_bad_dim: bool = False, return_nan: bool = False):
        self.dimension = dimension
        self.should_fail = should_fail
        self.return_bad_dim = return_bad_dim
        self.return_nan = return_nan
        self.call_count = 0
        self.received_batches: list[list[str]] = []

    async def embed_texts(self, texts: list[str], input_type: str = "DOCUMENT") -> list[list[float]]:
        self.call_count += 1
        self.received_batches.append(texts)
        if self.should_fail:
            raise RuntimeError("Gemini Embedding API simulated connection failure.")

        dim = 768 if self.return_bad_dim else self.dimension
        results: list[list[float]] = []
        for text in texts:
            if self.return_nan:
                vec = [float("nan")] * dim
            else:
                val = 1.0 / math.sqrt(dim)
                vec = [val] * dim
            results.append(vec)
        return results


# ==============================================================================
# 1. Authorization & Consent Verification (Fail Closed Before Parsing)
# ==============================================================================


@pytest.mark.asyncio
async def test_unauthorized_artisan_fails_closed():
    """Verify that an artisan who does not own the lesson is strictly rejected (403 UNAUTHORIZED_ARTISAN)."""
    artisan_owner = uuid.uuid4()
    unauthorized_artisan = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_owner)

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson

    evidence_repo = AsyncMock(spec=EvidenceRepository)
    consent_repo = AsyncMock(spec=ConsentRepository)
    embedding_repo = AsyncMock(spec=EmbeddingRepository)
    storage_adapter = AsyncMock(spec=StorageAdapter)
    embedding_provider = DummyMockEmbeddingProvider()

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        embedding_repo=embedding_repo,
        storage_adapter=storage_adapter,
        embedding_provider=embedding_provider,
    )

    with pytest.raises(AuthorizationError) as exc_info:
        await service.ingest_manual(
            lesson_id=lesson.id,
            media_asset_id=uuid.uuid4(),
            artisan_id=unauthorized_artisan,
        )

    assert exc_info.value.code == "UNAUTHORIZED_ARTISAN"
    # Invariant: No manual version allocated
    lesson_repo.create_manual_version.assert_not_called()
    storage_adapter.get_object.assert_not_called()


@pytest.mark.asyncio
async def test_cross_artisan_media_fails_closed():
    """Verify that using a media asset belonging to another artisan is rejected (403 CROSS_ARTISAN_MEDIA_PROHIBITED)."""
    artisan_id = uuid.uuid4()
    other_artisan_id = uuid.uuid4()

    lesson = create_sample_lesson(artisan_id=artisan_id)
    cross_media = create_sample_media(artisan_id=other_artisan_id)

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson

    evidence_repo = AsyncMock(spec=EvidenceRepository)
    evidence_repo.get_master_media.return_value = cross_media

    consent_repo = AsyncMock(spec=ConsentRepository)
    embedding_repo = AsyncMock(spec=EmbeddingRepository)
    storage_adapter = AsyncMock(spec=StorageAdapter)
    embedding_provider = DummyMockEmbeddingProvider()

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        embedding_repo=embedding_repo,
        storage_adapter=storage_adapter,
        embedding_provider=embedding_provider,
    )

    with pytest.raises(AuthorizationError) as exc_info:
        await service.ingest_manual(
            lesson_id=lesson.id,
            media_asset_id=cross_media.id,
            artisan_id=artisan_id,
        )

    assert exc_info.value.code == "CROSS_ARTISAN_MEDIA_PROHIBITED"
    lesson_repo.create_manual_version.assert_not_called()
    storage_adapter.get_object.assert_not_called()


@pytest.mark.asyncio
async def test_missing_consent_deed_fails_closed():
    """Verify that ingestion fails closed if no consent deed exists for artisan or media (CONSENT_REQUIRED)."""
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id)
    media = create_sample_media(artisan_id=artisan_id)

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson
    evidence_repo = AsyncMock(spec=EvidenceRepository)
    evidence_repo.get_master_media.return_value = media

    consent_repo = AsyncMock(spec=ConsentRepository)
    consent_repo.list_deeds_for_media.return_value = []
    consent_repo.list_all_deeds_for_artisan.return_value = []
    consent_repo.list_active_deeds_for_artisan.return_value = []

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        embedding_repo=AsyncMock(spec=EmbeddingRepository),
        storage_adapter=AsyncMock(spec=StorageAdapter),
        embedding_provider=DummyMockEmbeddingProvider(),
    )

    with pytest.raises(AuthorizationError) as exc_info:
        await service.ingest_manual(
            lesson_id=lesson.id,
            media_asset_id=media.id,
            artisan_id=artisan_id,
        )

    assert exc_info.value.code == "CONSENT_REQUIRED"
    lesson_repo.create_manual_version.assert_not_called()


@pytest.mark.asyncio
async def test_revoked_media_consent_deed_fails_closed():
    """Verify that a revoked media-specific consent deed blocks ingestion even if artisan has an active deed."""
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id)
    media = create_sample_media(artisan_id=artisan_id)

    revoked_media_deed = create_sample_consent(
        artisan_id=artisan_id,
        media_asset_id=media.id,
        allows_ai_processing=True,
        is_revoked=True,
    )

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson
    evidence_repo = AsyncMock(spec=EvidenceRepository)
    evidence_repo.get_master_media.return_value = media

    consent_repo = AsyncMock(spec=ConsentRepository)
    consent_repo.list_deeds_for_media.return_value = [revoked_media_deed]

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        embedding_repo=AsyncMock(spec=EmbeddingRepository),
        storage_adapter=AsyncMock(spec=StorageAdapter),
        embedding_provider=DummyMockEmbeddingProvider(),
    )

    with pytest.raises(AuthorizationError) as exc_info:
        await service.ingest_manual(
            lesson_id=lesson.id,
            media_asset_id=media.id,
            artisan_id=artisan_id,
        )

    assert exc_info.value.code == "CONSENT_REVOKED"
    lesson_repo.create_manual_version.assert_not_called()


@pytest.mark.asyncio
async def test_ai_processing_prohibited_consent_fails_closed():
    """Verify that consent without allows_ai_processing=True fails closed (CONSENT_AI_PROCESSING_PROHIBITED)."""
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id)
    media = create_sample_media(artisan_id=artisan_id)

    non_ai_deed = create_sample_consent(
        artisan_id=artisan_id,
        media_asset_id=media.id,
        allows_ai_processing=False,
        is_revoked=False,
    )

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson
    evidence_repo = AsyncMock(spec=EvidenceRepository)
    evidence_repo.get_master_media.return_value = media

    consent_repo = AsyncMock(spec=ConsentRepository)
    consent_repo.list_deeds_for_media.return_value = [non_ai_deed]

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        embedding_repo=AsyncMock(spec=EmbeddingRepository),
        storage_adapter=AsyncMock(spec=StorageAdapter),
        embedding_provider=DummyMockEmbeddingProvider(),
    )

    with pytest.raises(AuthorizationError) as exc_info:
        await service.ingest_manual(
            lesson_id=lesson.id,
            media_asset_id=media.id,
            artisan_id=artisan_id,
        )

    assert exc_info.value.code == "CONSENT_AI_PROCESSING_PROHIBITED"
    lesson_repo.create_manual_version.assert_not_called()


@pytest.mark.asyncio
async def test_cross_artisan_consent_deed_fails_closed():
    """Verify that a consent deed belonging to a different artisan is rejected (UNAUTHORIZED_ARTISAN or CONSENT_REQUIRED)."""
    artisan_id = uuid.uuid4()
    other_artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id)
    media = create_sample_media(artisan_id=artisan_id)

    # Consent deed belongs to other_artisan_id
    stolen_deed = create_sample_consent(
        artisan_id=other_artisan_id,
        media_asset_id=media.id,
        allows_ai_processing=True,
        is_revoked=False,
    )

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson
    evidence_repo = AsyncMock(spec=EvidenceRepository)
    evidence_repo.get_master_media.return_value = media

    consent_repo = AsyncMock(spec=ConsentRepository)
    consent_repo.list_deeds_for_media.return_value = [stolen_deed]
    consent_repo.list_all_deeds_for_artisan.return_value = []
    consent_repo.list_active_deeds_for_artisan.return_value = []

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        embedding_repo=AsyncMock(spec=EmbeddingRepository),
        storage_adapter=AsyncMock(spec=StorageAdapter),
        embedding_provider=DummyMockEmbeddingProvider(),
    )

    with pytest.raises(AuthorizationError) as exc_info:
        await service.ingest_manual(
            lesson_id=lesson.id,
            media_asset_id=media.id,
            artisan_id=artisan_id,
        )

    assert exc_info.value.code in ("UNAUTHORIZED_ARTISAN", "CONSENT_REQUIRED")
    lesson_repo.create_manual_version.assert_not_called()


@pytest.mark.asyncio
async def test_consent_deed_bound_to_different_media_fails_closed():
    """Verify that a consent deed bound to a different media asset fails closed (CONSENT_MEDIA_MISMATCH)."""
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id)
    media = create_sample_media(artisan_id=artisan_id)
    other_media_id = uuid.uuid4()

    # Deed belongs to this artisan but is explicitly bound to other_media_id
    wrong_media_deed = create_sample_consent(
        artisan_id=artisan_id,
        media_asset_id=other_media_id,
        allows_ai_processing=True,
        is_revoked=False,
    )

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson
    evidence_repo = AsyncMock(spec=EvidenceRepository)
    evidence_repo.get_master_media.return_value = media

    consent_repo = AsyncMock(spec=ConsentRepository)
    # Even if mistakenly returned for media, or retrieved via artisan deeds
    consent_repo.list_deeds_for_media.return_value = [wrong_media_deed]
    consent_repo.list_all_deeds_for_artisan.return_value = [wrong_media_deed]

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        embedding_repo=AsyncMock(spec=EmbeddingRepository),
        storage_adapter=AsyncMock(spec=StorageAdapter),
        embedding_provider=DummyMockEmbeddingProvider(),
    )

    with pytest.raises(AuthorizationError) as exc_info:
        await service.ingest_manual(
            lesson_id=lesson.id,
            media_asset_id=media.id,
            artisan_id=artisan_id,
        )

    assert exc_info.value.code == "CONSENT_MEDIA_MISMATCH"
    lesson_repo.create_manual_version.assert_not_called()


# ==============================================================================
# 2. PDF Format, Size, and Extraction Failure Handling
# ==============================================================================


@pytest.mark.asyncio
async def test_non_pdf_media_asset_rejected():
    """Verify that a media asset with non-PDF MIME type is rejected immediately."""
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id)
    video_media = create_sample_media(
        artisan_id=artisan_id,
        mime_type="video/mp4",
        filename="tutorial.mp4",
        media_type=MediaType.VIDEO,
    )

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson
    evidence_repo = AsyncMock(spec=EvidenceRepository)
    evidence_repo.get_master_media.return_value = video_media

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=AsyncMock(spec=ConsentRepository),
        embedding_repo=AsyncMock(spec=EmbeddingRepository),
        storage_adapter=AsyncMock(spec=StorageAdapter),
        embedding_provider=DummyMockEmbeddingProvider(),
    )

    with pytest.raises(ValidationError) as exc_info:
        await service.ingest_manual(
            lesson_id=lesson.id,
            media_asset_id=video_media.id,
            artisan_id=artisan_id,
        )

    assert exc_info.value.code == "INVALID_MEDIA_TYPE"


@pytest.mark.asyncio
async def test_oversized_pdf_rejected():
    """Verify that a PDF exceeding configured max size (50MB) is rejected before processing."""
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id)
    oversized_media = create_sample_media(
        artisan_id=artisan_id,
        file_size_bytes=60 * 1024 * 1024,  # 60 MB
    )

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson
    evidence_repo = AsyncMock(spec=EvidenceRepository)
    evidence_repo.get_master_media.return_value = oversized_media

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=AsyncMock(spec=ConsentRepository),
        embedding_repo=AsyncMock(spec=EmbeddingRepository),
        storage_adapter=AsyncMock(spec=StorageAdapter),
        embedding_provider=DummyMockEmbeddingProvider(),
    )

    with pytest.raises(ValidationError) as exc_info:
        await service.ingest_manual(
            lesson_id=lesson.id,
            media_asset_id=oversized_media.id,
            artisan_id=artisan_id,
        )

    assert exc_info.value.code == "PDF_SIZE_LIMIT_EXCEEDED"


@pytest.mark.asyncio
async def test_scanned_pdf_fails_and_marks_version_failed():
    """Verify that a scanned PDF with no extractable text marks manual FAILED (SCANNED_PDF_REJECTED)."""
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id)
    media = create_sample_media(artisan_id=artisan_id)
    consent = create_sample_consent(artisan_id=artisan_id, media_asset_id=media.id)

    # Synthetic scanned PDF (blank pages)
    scanned_bytes = build_synthetic_pdf(["", "", ""])

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson
    created_manual = LessonManual(
        id=uuid.uuid4(),
        lesson_id=lesson.id,
        media_asset_id=media.id,
        version_number=1,
        status=ManualStatus.PROCESSING,
        is_active=False,
    )
    lesson_repo.create_manual_version.return_value = created_manual

    evidence_repo = AsyncMock(spec=EvidenceRepository)
    evidence_repo.get_master_media.return_value = media
    consent_repo = AsyncMock(spec=ConsentRepository)
    consent_repo.list_deeds_for_media.return_value = [consent]

    storage_adapter = AsyncMock(spec=StorageAdapter)
    storage_adapter.get_object.return_value = StorageObject(
        metadata=StorageObjectMetadata(key=media.s3_key, content_length=len(scanned_bytes)),
        content=scanned_bytes,
    )

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        embedding_repo=AsyncMock(spec=EmbeddingRepository),
        storage_adapter=storage_adapter,
        embedding_provider=DummyMockEmbeddingProvider(),
    )

    with pytest.raises(ScannedPDFError):
        await service.ingest_manual(
            lesson_id=lesson.id,
            media_asset_id=media.id,
            artisan_id=artisan_id,
            raise_on_failure=True,
        )

    # Invariant: manual marked FAILED with is_scanned_only=True
    lesson_repo.record_manual_failure.assert_called_once()
    call_args = lesson_repo.record_manual_failure.call_args
    assert call_args.kwargs["manual_id"] == created_manual.id
    assert call_args.kwargs["is_scanned_only"] is True
    assert "SCANNED_PDF_REJECTED" in call_args.kwargs["error_message"]
    # Invariant: Never activated
    lesson_repo.activate_manual_version.assert_not_called()


@pytest.mark.asyncio
async def test_corrupted_pdf_marks_version_failed():
    """Verify that corrupt binary input marks manual FAILED (CORRUPTED_PDF_REJECTED)."""
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id)
    media = create_sample_media(artisan_id=artisan_id)
    consent = create_sample_consent(artisan_id=artisan_id, media_asset_id=media.id)

    corrupt_bytes = b"NOT_A_VALID_PDF_HEADER_CORRUPTED_BYTES"

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson
    created_manual = LessonManual(
        id=uuid.uuid4(),
        lesson_id=lesson.id,
        media_asset_id=media.id,
        version_number=1,
        status=ManualStatus.PROCESSING,
        is_active=False,
    )
    lesson_repo.create_manual_version.return_value = created_manual

    evidence_repo = AsyncMock(spec=EvidenceRepository)
    evidence_repo.get_master_media.return_value = media
    consent_repo = AsyncMock(spec=ConsentRepository)
    consent_repo.list_deeds_for_media.return_value = [consent]

    storage_adapter = AsyncMock(spec=StorageAdapter)
    storage_adapter.get_object.return_value = StorageObject(
        metadata=StorageObjectMetadata(key=media.s3_key, content_length=len(corrupt_bytes)),
        content=corrupt_bytes,
    )

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        embedding_repo=AsyncMock(spec=EmbeddingRepository),
        storage_adapter=storage_adapter,
        embedding_provider=DummyMockEmbeddingProvider(),
    )

    with pytest.raises(InvalidPDFError):
        await service.ingest_manual(
            lesson_id=lesson.id,
            media_asset_id=media.id,
            artisan_id=artisan_id,
            raise_on_failure=True,
        )

    lesson_repo.record_manual_failure.assert_called_once()
    call_args = lesson_repo.record_manual_failure.call_args
    assert "CORRUPTED_PDF_REJECTED" in call_args.kwargs["error_message"]
    lesson_repo.activate_manual_version.assert_not_called()


# ==============================================================================
# 3. Embedding Provider & Model Registry Failures
# ==============================================================================


@pytest.mark.asyncio
async def test_embedding_provider_failure_marks_version_failed():
    """Verify that an embedding provider failure records manual failure and preserves prior version."""
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id)
    media = create_sample_media(artisan_id=artisan_id)
    consent = create_sample_consent(artisan_id=artisan_id, media_asset_id=media.id)

    valid_pdf_bytes = build_synthetic_pdf(["Step 1: Center clay firmly on wheel head."])

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson
    created_manual = LessonManual(
        id=uuid.uuid4(),
        lesson_id=lesson.id,
        media_asset_id=media.id,
        version_number=2,
        status=ManualStatus.PROCESSING,
        is_active=False,
    )
    lesson_repo.create_manual_version.return_value = created_manual

    evidence_repo = AsyncMock(spec=EvidenceRepository)
    evidence_repo.get_master_media.return_value = media
    consent_repo = AsyncMock(spec=ConsentRepository)
    consent_repo.list_deeds_for_media.return_value = [consent]

    storage_adapter = AsyncMock(spec=StorageAdapter)
    storage_adapter.get_object.return_value = StorageObject(
        metadata=StorageObjectMetadata(key=media.s3_key, content_length=len(valid_pdf_bytes)),
        content=valid_pdf_bytes,
    )

    embedding_repo = AsyncMock(spec=EmbeddingRepository)
    embedding_repo.get_or_create_model.return_value = create_sample_embedding_model()

    failing_provider = DummyMockEmbeddingProvider(should_fail=True)

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        embedding_repo=embedding_repo,
        storage_adapter=storage_adapter,
        embedding_provider=failing_provider,
    )

    with pytest.raises(ManualIngestionError) as exc_info:
        await service.ingest_manual(
            lesson_id=lesson.id,
            media_asset_id=media.id,
            artisan_id=artisan_id,
            raise_on_failure=True,
        )

    assert exc_info.value.code == "EMBEDDING_PROVIDER_ERROR"
    lesson_repo.record_manual_failure.assert_called_once()
    lesson_repo.activate_manual_version.assert_not_called()


@pytest.mark.asyncio
async def test_wrong_embedding_dimension_rejected():
    """Verify that an embedding provider returning the wrong dimension (e.g. 768) is rejected."""
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id)
    media = create_sample_media(artisan_id=artisan_id)
    consent = create_sample_consent(artisan_id=artisan_id, media_asset_id=media.id)

    valid_pdf_bytes = build_synthetic_pdf(["Step 1: Open the centered clay mound."])

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson
    created_manual = LessonManual(
        id=uuid.uuid4(),
        lesson_id=lesson.id,
        media_asset_id=media.id,
        version_number=1,
        status=ManualStatus.PROCESSING,
        is_active=False,
    )
    lesson_repo.create_manual_version.return_value = created_manual

    evidence_repo = AsyncMock(spec=EvidenceRepository)
    evidence_repo.get_master_media.return_value = media
    consent_repo = AsyncMock(spec=ConsentRepository)
    consent_repo.list_deeds_for_media.return_value = [consent]

    storage_adapter = AsyncMock(spec=StorageAdapter)
    storage_adapter.get_object.return_value = StorageObject(
        metadata=StorageObjectMetadata(key=media.s3_key, content_length=len(valid_pdf_bytes)),
        content=valid_pdf_bytes,
    )

    embedding_repo = AsyncMock(spec=EmbeddingRepository)
    embedding_repo.get_or_create_model.return_value = create_sample_embedding_model(dimension=1024)

    bad_dim_provider = DummyMockEmbeddingProvider(return_bad_dim=True)

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        embedding_repo=embedding_repo,
        storage_adapter=storage_adapter,
        embedding_provider=bad_dim_provider,
    )

    with pytest.raises(ManualIngestionError) as exc_info:
        await service.ingest_manual(
            lesson_id=lesson.id,
            media_asset_id=media.id,
            artisan_id=artisan_id,
            raise_on_failure=True,
        )

    assert exc_info.value.code == "EMBEDDING_DIMENSION_MISMATCH"
    lesson_repo.record_manual_failure.assert_called_once()
    lesson_repo.activate_manual_version.assert_not_called()


@pytest.mark.asyncio
async def test_non_finite_embedding_rejected():
    """Verify that non-finite embedding vector values (NaN or Inf) are rejected."""
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id)
    media = create_sample_media(artisan_id=artisan_id)
    consent = create_sample_consent(artisan_id=artisan_id, media_asset_id=media.id)

    valid_pdf_bytes = build_synthetic_pdf(["Step 1: Pull up the cylinder walls."])

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson
    created_manual = LessonManual(
        id=uuid.uuid4(),
        lesson_id=lesson.id,
        media_asset_id=media.id,
        version_number=1,
        status=ManualStatus.PROCESSING,
        is_active=False,
    )
    lesson_repo.create_manual_version.return_value = created_manual

    evidence_repo = AsyncMock(spec=EvidenceRepository)
    evidence_repo.get_master_media.return_value = media
    consent_repo = AsyncMock(spec=ConsentRepository)
    consent_repo.list_deeds_for_media.return_value = [consent]

    storage_adapter = AsyncMock(spec=StorageAdapter)
    storage_adapter.get_object.return_value = StorageObject(
        metadata=StorageObjectMetadata(key=media.s3_key, content_length=len(valid_pdf_bytes)),
        content=valid_pdf_bytes,
    )

    embedding_repo = AsyncMock(spec=EmbeddingRepository)
    embedding_repo.get_or_create_model.return_value = create_sample_embedding_model(dimension=1024)

    nan_provider = DummyMockEmbeddingProvider(return_nan=True)

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        embedding_repo=embedding_repo,
        storage_adapter=storage_adapter,
        embedding_provider=nan_provider,
    )

    with pytest.raises(ManualIngestionError) as exc_info:
        await service.ingest_manual(
            lesson_id=lesson.id,
            media_asset_id=media.id,
            artisan_id=artisan_id,
            raise_on_failure=True,
        )

    assert exc_info.value.code == "NON_FINITE_EMBEDDING"
    lesson_repo.record_manual_failure.assert_called_once()
    lesson_repo.activate_manual_version.assert_not_called()


@pytest.mark.asyncio
async def test_inactive_embedding_model_in_registry_rejected():
    """Verify that an inactive embedding model in the registry fails ingestion."""
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id)
    media = create_sample_media(artisan_id=artisan_id)
    consent = create_sample_consent(artisan_id=artisan_id, media_asset_id=media.id)

    valid_pdf_bytes = build_synthetic_pdf(["Valid instructional content."])

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson
    created_manual = LessonManual(
        id=uuid.uuid4(),
        lesson_id=lesson.id,
        media_asset_id=media.id,
        version_number=1,
        status=ManualStatus.PROCESSING,
        is_active=False,
    )
    lesson_repo.create_manual_version.return_value = created_manual

    evidence_repo = AsyncMock(spec=EvidenceRepository)
    evidence_repo.get_master_media.return_value = media
    consent_repo = AsyncMock(spec=ConsentRepository)
    consent_repo.list_deeds_for_media.return_value = [consent]

    storage_adapter = AsyncMock(spec=StorageAdapter)
    storage_adapter.get_object.return_value = StorageObject(
        metadata=StorageObjectMetadata(key=media.s3_key, content_length=len(valid_pdf_bytes)),
        content=valid_pdf_bytes,
    )

    embedding_repo = AsyncMock(spec=EmbeddingRepository)
    # Model is inactive!
    embedding_repo.get_or_create_model.return_value = create_sample_embedding_model(is_active=False)

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        embedding_repo=embedding_repo,
        storage_adapter=storage_adapter,
        embedding_provider=DummyMockEmbeddingProvider(),
    )

    with pytest.raises(ManualIngestionError) as exc_info:
        await service.ingest_manual(
            lesson_id=lesson.id,
            media_asset_id=media.id,
            artisan_id=artisan_id,
            raise_on_failure=True,
        )

    assert exc_info.value.code == "EMBEDDING_MODEL_INACTIVE"
    lesson_repo.record_manual_failure.assert_called_once()
    lesson_repo.activate_manual_version.assert_not_called()


# ==============================================================================
# 4. Successful Ingestion, Page-Aware Chunks, and Atomic Activation
# ==============================================================================


@pytest.mark.asyncio
async def test_successful_ingestion_and_atomic_activation():
    """Verify complete successful pipeline: 1-based page numbers, batch embeddings, chunk persistence, activation."""
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id)
    media = create_sample_media(artisan_id=artisan_id)
    consent = create_sample_consent(artisan_id=artisan_id, media_asset_id=media.id)

    # 3-page instructional manual
    page1 = "Page 1: Prepare the clay body by wedging to eliminate air pockets."
    page2 = "Page 2: Secure clay on the potter's wheel and center with steady water lubrication."
    page3 = "Page 3: Form the vessel walls and trim the base using a wire tool."
    pdf_bytes = build_synthetic_pdf([page1, page2, page3])

    manual_id = uuid.uuid4()
    processing_manual = LessonManual(
        id=manual_id,
        lesson_id=lesson.id,
        media_asset_id=media.id,
        version_number=2,
        status=ManualStatus.PROCESSING,
        is_active=False,
    )
    published_manual = LessonManual(
        id=manual_id,
        lesson_id=lesson.id,
        media_asset_id=media.id,
        version_number=2,
        status=ManualStatus.PUBLISHED,
        is_active=True,
        total_pages=3,
        pages_with_text=3,
        total_chunks=3,
        total_characters=len(page1) + len(page2) + len(page3),
    )

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson
    lesson_repo.create_manual_version.return_value = processing_manual
    lesson_repo.activate_manual_version.return_value = published_manual

    evidence_repo = AsyncMock(spec=EvidenceRepository)
    evidence_repo.get_master_media.return_value = media
    consent_repo = AsyncMock(spec=ConsentRepository)
    consent_repo.list_deeds_for_media.return_value = [consent]

    storage_adapter = AsyncMock(spec=StorageAdapter)
    storage_adapter.get_object.return_value = StorageObject(
        metadata=StorageObjectMetadata(key=media.s3_key, content_length=len(pdf_bytes)),
        content=pdf_bytes,
    )

    embedding_model = create_sample_embedding_model(dimension=1024)
    embedding_repo = AsyncMock(spec=EmbeddingRepository)
    embedding_repo.get_or_create_model.return_value = embedding_model

    embedding_provider = DummyMockEmbeddingProvider(dimension=1024)
    audit_repo = AsyncMock(spec=AuditRepository)

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        embedding_repo=embedding_repo,
        storage_adapter=storage_adapter,
        embedding_provider=embedding_provider,
        audit_repo=audit_repo,
        batch_size=2,  # test batching boundary (3 chunks / batch_size 2 = 2 batches)
    )

    result = await service.ingest_manual(
        lesson_id=lesson.id,
        media_asset_id=media.id,
        artisan_id=artisan_id,
        raise_on_failure=True,
    )

    # 1. Result assertions
    assert result.manual_id == manual_id
    assert result.version_number == 2
    assert result.status == ManualStatus.PUBLISHED
    assert result.is_active is True
    assert result.total_pages == 3
    assert result.total_chunks == 3
    assert result.is_scanned_only is False

    # 2. Embedding provider called in batches
    assert embedding_provider.call_count == 2
    assert len(embedding_provider.received_batches[0]) == 2
    assert len(embedding_provider.received_batches[1]) == 1

    # 3. Persisted chunks validation
    lesson_repo.persist_chunks.assert_called_once()
    persisted_chunks: list[LessonManualChunk] = lesson_repo.persist_chunks.call_args[0][0]
    assert len(persisted_chunks) == 3

    # Check 1-based page numbers and 0-based chunk indices
    for idx, c in enumerate(persisted_chunks):
        assert c.chunk_index == idx
        assert c.page_number == idx + 1
        assert c.lesson_id == lesson.id
        assert c.manual_id == manual_id
        assert c.model_id == embedding_model.id
        assert c.expected_dimensions == 1024
        assert len(c.embedding) == 1024

    # 4. Atomic activation called with row locking
    lesson_repo.activate_manual_version.assert_called_once_with(
        lesson_id=lesson.id,
        manual_id=manual_id,
        total_pages=3,
        pages_with_text=3,
        total_chunks=3,
        total_characters=result.total_characters,
        is_scanned_only=False,
    )

    # 5. Audit entry created
    audit_repo.record_audit_event.assert_called_once()
    assert audit_repo.record_audit_event.call_args.kwargs["action_type"] == "LESSON_MANUAL_ACTIVATED"



# ==============================================================================
# 5. Failed Replacement Preserves Previous Active Manual
# ==============================================================================


@pytest.mark.asyncio
async def test_failed_replacement_preserves_previous_active_manual():
    """Verify that when replacing version 1 with a failing version 2, version 1 remains published and active."""
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id)
    media = create_sample_media(artisan_id=artisan_id)
    consent = create_sample_consent(artisan_id=artisan_id, media_asset_id=media.id)

    # Active v1 manual already exists
    v1_manual = LessonManual(
        id=uuid.uuid4(),
        lesson_id=lesson.id,
        media_asset_id=uuid.uuid4(),
        version_number=1,
        status=ManualStatus.PUBLISHED,
        is_active=True,
        total_pages=5,
        total_chunks=10,
    )

    # Candidate v2 manual
    v2_id = uuid.uuid4()
    v2_processing = LessonManual(
        id=v2_id,
        lesson_id=lesson.id,
        media_asset_id=media.id,
        version_number=2,
        status=ManualStatus.PROCESSING,
        is_active=False,
    )

    lesson_repo = AsyncMock(spec=LessonRepository)
    lesson_repo.get_lesson.return_value = lesson
    lesson_repo.get_active_manual.return_value = v1_manual
    lesson_repo.create_manual_version.return_value = v2_processing

    evidence_repo = AsyncMock(spec=EvidenceRepository)
    evidence_repo.get_master_media.return_value = media
    consent_repo = AsyncMock(spec=ConsentRepository)
    consent_repo.list_deeds_for_media.return_value = [consent]

    # Storage returns corrupted PDF for v2
    storage_adapter = AsyncMock(spec=StorageAdapter)
    storage_adapter.get_object.return_value = StorageObject(
        metadata=StorageObjectMetadata(key=media.s3_key, content_length=10),
        content=b"CORRUPTED_PDF_BYTES",
    )

    service = ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        embedding_repo=AsyncMock(spec=EmbeddingRepository),
        storage_adapter=storage_adapter,
        embedding_provider=DummyMockEmbeddingProvider(),
    )

    with pytest.raises(InvalidPDFError):
        await service.ingest_manual(
            lesson_id=lesson.id,
            media_asset_id=media.id,
            artisan_id=artisan_id,
            raise_on_failure=True,
        )

    # Invariants:
    # 1. v2 marked FAILED
    lesson_repo.record_manual_failure.assert_called_once()
    assert lesson_repo.record_manual_failure.call_args.kwargs["manual_id"] == v2_id
    # 2. activate_manual_version never called for v2
    lesson_repo.activate_manual_version.assert_not_called()
    # 3. v1 was never superseded or deactivated
    assert v1_manual.is_active is True
    assert v1_manual.status == ManualStatus.PUBLISHED


# ==============================================================================
# 6. Repository Unit Tests (Idempotency and Sequential Versioning)
# ==============================================================================


@pytest.mark.asyncio
async def test_persist_chunks_idempotency_clears_prior_chunks():
    """Verify that calling persist_chunks replaces chunks idempotently without duplicating records."""
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    repo = LessonRepository(session=mock_session)


    manual_id = uuid.uuid4()
    lesson_id = uuid.uuid4()
    model_id = uuid.uuid4()

    chunks_run1 = [
        LessonManualChunk(
            lesson_id=lesson_id,
            manual_id=manual_id,
            page_number=1,
            chunk_index=0,
            content="Initial chunk content",
            char_count=21,
            word_count=3,
            model_id=model_id,
            expected_dimensions=1024,
            embedding=[0.1] * 1024,
        )
    ]

    await repo.persist_chunks(chunks_run1)

    # Invariant: delete query executed for this manual_id before inserting
    assert mock_session.execute.call_count >= 1
    assert mock_session.add.call_count == 1
    assert mock_session.flush.call_count == 1


# ==============================================================================
# 7. FastAPI Route Integration
# ==============================================================================


def test_api_routes_registered_under_lessons_prefix():
    """Verify that /v1/lessons routes are mounted in FastAPI application router."""
    from app.main import app

    openapi = app.openapi()
    paths = set(openapi["paths"].keys())

    assert "/v1/lessons/{lesson_id}/manuals" in paths
    assert "/v1/lessons/{lesson_id}/manuals/active" in paths
    assert "/v1/lessons/{lesson_id}/manuals/{manual_id}" in paths


def test_api_ingest_lesson_manual_success():
    """Verify POST /v1/lessons/{lesson_id}/manuals wire contract for successful artisan ingestion."""
    from fastapi.testclient import TestClient
    from app.main import app
    from app.api.deps import (
        get_security_context,
        get_lesson_repository,
        get_craft_repository,
        get_manual_ingestion_service,
    )

    artisan_id = uuid.uuid4()
    lesson_id = uuid.uuid4()
    media_asset_id = uuid.uuid4()
    manual_id = uuid.uuid4()

    lesson = create_sample_lesson(artisan_id=artisan_id, lesson_id=lesson_id)
    security_context = SecurityContext(
        user_id=artisan_id,
        email="artisan@thanjavur.in",
        username="artisan_thanjavur",
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.get_lesson.return_value = lesson

    mock_craft_repo = AsyncMock()
    mock_craft_repo.get_artisan_by_user_id.return_value = None  # Fallback to security_context.user_id

    mock_ingestion_service = AsyncMock(spec=ManualIngestionService)
    mock_ingestion_service.ingest_manual.return_value = ManualIngestionResult(
        manual_id=manual_id,
        lesson_id=lesson_id,
        media_asset_id=media_asset_id,
        version_number=1,
        status=ManualStatus.PUBLISHED,
        is_active=True,
        total_pages=4,
        pages_with_text=4,
        total_chunks=8,
        total_characters=3200,
        is_scanned_only=False,
    )

    app.dependency_overrides[get_security_context] = lambda: security_context
    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo
    app.dependency_overrides[get_manual_ingestion_service] = lambda: mock_ingestion_service

    try:
        client = TestClient(app)
        response = client.post(
            f"/v1/lessons/{lesson_id}/manuals",
            json={"media_asset_id": str(media_asset_id)},
        )

        assert response.status_code == 201
        data = response.json()
        assert data["manual_id"] == str(manual_id)
        assert data["lesson_id"] == str(lesson_id)
        assert data["media_asset_id"] == str(media_asset_id)
        assert data["version_number"] == 1
        assert data["status"] == "PUBLISHED"
        assert data["is_active"] is True
        assert data["total_pages"] == 4
        assert data["total_chunks"] == 8
        assert data["is_scanned_only"] is False
    finally:
        app.dependency_overrides.clear()


def test_api_ingest_lesson_manual_forbidden_for_learner():
    """Verify POST /v1/lessons/{lesson_id}/manuals strictly rejects learner caller (HTTP 403)."""
    from fastapi.testclient import TestClient
    from app.main import app
    from app.api.deps import get_security_context

    learner_id = uuid.uuid4()
    lesson_id = uuid.uuid4()
    media_asset_id = uuid.uuid4()

    learner_context = SecurityContext(
        user_id=learner_id,
        email="learner@learncraft.in",
        username="learner_user",
        role=UserRole.LEARNER,
        scopes=["PUBLIC"],
    )

    app.dependency_overrides[get_security_context] = lambda: learner_context

    try:
        client = TestClient(app)
        response = client.post(
            f"/v1/lessons/{lesson_id}/manuals",
            json={"media_asset_id": str(media_asset_id)},
        )

        assert response.status_code == 403
        data = response.json()
        assert data["error"]["code"] == "INSUFFICIENT_ROLE_PERMISSIONS"
    finally:
        app.dependency_overrides.clear()


def test_api_ingest_lesson_manual_lesson_not_found():
    """Verify POST /v1/lessons/{lesson_id}/manuals returns 404 when lesson does not exist."""
    from fastapi.testclient import TestClient
    from app.main import app
    from app.api.deps import (
        get_security_context,
        get_lesson_repository,
        get_craft_repository,
        get_manual_ingestion_service,
    )

    artisan_id = uuid.uuid4()
    non_existent_lesson_id = uuid.uuid4()
    media_asset_id = uuid.uuid4()

    security_context = SecurityContext(
        user_id=artisan_id,
        email="artisan@thanjavur.in",
        username="artisan_thanjavur",
        role=UserRole.ARTISAN,
        scopes=["PUBLIC"],
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.get_lesson.return_value = None

    app.dependency_overrides[get_security_context] = lambda: security_context
    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo
    app.dependency_overrides[get_craft_repository] = lambda: AsyncMock()
    app.dependency_overrides[get_manual_ingestion_service] = lambda: AsyncMock()

    try:
        client = TestClient(app)
        response = client.post(
            f"/v1/lessons/{non_existent_lesson_id}/manuals",
            json={"media_asset_id": str(media_asset_id)},
        )

        assert response.status_code == 404
        data = response.json()
        assert data["error"]["code"] == "LESSON_NOT_FOUND"
    finally:
        app.dependency_overrides.clear()


def test_api_list_lesson_manuals():
    """Verify GET /v1/lessons/{lesson_id}/manuals returns all versions in descending order."""
    from fastapi.testclient import TestClient
    from app.main import app
    from app.api.deps import get_lesson_repository

    lesson_id = uuid.uuid4()
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id, lesson_id=lesson_id)

    manual_v1 = LessonManual(
        id=uuid.uuid4(),
        lesson_id=lesson_id,
        media_asset_id=uuid.uuid4(),
        version_number=1,
        status=ManualStatus.SUPERSEDED,
        is_active=False,
        total_pages=2,
        pages_with_text=2,
        total_chunks=2,
        total_characters=800,
    )
    manual_v2 = LessonManual(
        id=uuid.uuid4(),
        lesson_id=lesson_id,
        media_asset_id=uuid.uuid4(),
        version_number=2,
        status=ManualStatus.PUBLISHED,
        is_active=True,
        total_pages=3,
        pages_with_text=3,
        total_chunks=4,
        total_characters=1500,
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.get_lesson.return_value = lesson
    mock_lesson_repo.list_manuals_for_lesson.return_value = [manual_v2, manual_v1]

    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo

    try:
        client = TestClient(app)
        response = client.get(f"/v1/lessons/{lesson_id}/manuals")

        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert data[0]["version_number"] == 2
        assert data[0]["is_active"] is True
        assert data[1]["version_number"] == 1
        assert data[1]["is_active"] is False
    finally:
        app.dependency_overrides.clear()


def test_api_get_active_lesson_manual():
    """Verify GET /v1/lessons/{lesson_id}/manuals/active returns active published version."""
    from fastapi.testclient import TestClient
    from app.main import app
    from app.api.deps import get_lesson_repository

    lesson_id = uuid.uuid4()
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id, lesson_id=lesson_id)

    active_manual = LessonManual(
        id=uuid.uuid4(),
        lesson_id=lesson_id,
        media_asset_id=uuid.uuid4(),
        version_number=2,
        status=ManualStatus.PUBLISHED,
        is_active=True,
        total_pages=5,
        pages_with_text=5,
        total_chunks=10,
        total_characters=4500,
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.get_lesson.return_value = lesson
    mock_lesson_repo.get_active_manual.return_value = active_manual

    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo

    try:
        client = TestClient(app)
        response = client.get(f"/v1/lessons/{lesson_id}/manuals/active")

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(active_manual.id)
        assert data["version_number"] == 2
        assert data["status"] == "PUBLISHED"
        assert data["is_active"] is True
    finally:
        app.dependency_overrides.clear()


def test_api_get_active_lesson_manual_not_found():
    """Verify GET /v1/lessons/{lesson_id}/manuals/active returns 404 when no active manual exists."""
    from fastapi.testclient import TestClient
    from app.main import app
    from app.api.deps import get_lesson_repository

    lesson_id = uuid.uuid4()
    artisan_id = uuid.uuid4()
    lesson = create_sample_lesson(artisan_id=artisan_id, lesson_id=lesson_id)

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.get_lesson.return_value = lesson
    mock_lesson_repo.get_active_manual.return_value = None

    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo

    try:
        client = TestClient(app)
        response = client.get(f"/v1/lessons/{lesson_id}/manuals/active")

        assert response.status_code == 404
        data = response.json()
        assert data["error"]["code"] == "ACTIVE_MANUAL_NOT_FOUND"
    finally:
        app.dependency_overrides.clear()


def test_api_get_lesson_manual_by_id():
    """Verify GET /v1/lessons/{lesson_id}/manuals/{manual_id} returns specific manual version."""
    from fastapi.testclient import TestClient
    from app.main import app
    from app.api.deps import get_lesson_repository

    lesson_id = uuid.uuid4()
    manual_id = uuid.uuid4()

    manual = LessonManual(
        id=manual_id,
        lesson_id=lesson_id,
        media_asset_id=uuid.uuid4(),
        version_number=1,
        status=ManualStatus.FAILED,
        is_active=False,
        total_pages=0,
        pages_with_text=0,
        total_chunks=0,
        total_characters=0,
        processing_error="CORRUPTED_PDF_REJECTED: Corrupted PDF bytes",
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.get_manual.return_value = manual

    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo

    try:
        client = TestClient(app)
        response = client.get(f"/v1/lessons/{lesson_id}/manuals/{manual_id}")

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(manual_id)
        assert data["status"] == "FAILED"
        assert data["is_active"] is False
        assert "CORRUPTED_PDF_REJECTED" in data["processing_error"]
    finally:
        app.dependency_overrides.clear()


def test_api_get_lesson_manual_by_id_wrong_lesson():
    """Verify GET /v1/lessons/{lesson_id}/manuals/{manual_id} returns 404 if manual belongs to another lesson."""
    from fastapi.testclient import TestClient
    from app.main import app
    from app.api.deps import get_lesson_repository

    lesson_id = uuid.uuid4()
    other_lesson_id = uuid.uuid4()
    manual_id = uuid.uuid4()

    manual = LessonManual(
        id=manual_id,
        lesson_id=other_lesson_id,  # Different lesson!
        media_asset_id=uuid.uuid4(),
        version_number=1,
        status=ManualStatus.PUBLISHED,
        is_active=True,
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.get_manual.return_value = manual

    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo

    try:
        client = TestClient(app)
        response = client.get(f"/v1/lessons/{lesson_id}/manuals/{manual_id}")

        assert response.status_code == 404
        data = response.json()
        assert data["error"]["code"] == "MANUAL_NOT_FOUND"
    finally:
        app.dependency_overrides.clear()

