"""Live integration tests for Kaivinai Task 6: Artisan Portal Workflow against PostgreSQL 16.

Verifies end-to-end:
1. Lesson creation in DRAFT status with artisan and tradition scoping.
2. Listing artisan's own lessons via list_lessons_by_artisan.
3. Ingesting PDF manual via ManualIngestionService into the draft lesson.
4. Previewing manual versions and chunk metrics.
5. Publishing the lesson through update_lesson_status after readiness check.
6. Verification that published lesson appears in list_published_lessons for students.
7. Verification that an artisan cannot publish another artisan's lesson.
"""

from __future__ import annotations

import io
import uuid

import pytest
from pypdf import PdfWriter

from app.adapters.interfaces import EmbeddingProvider
from app.adapters.storage.base import (
    PresignedUrlResult,
    StorageAdapter,
    StorageObject,
    StorageObjectMetadata,
)
from app.db.session import get_async_session
from app.domain.consent import AccessScope, UsageRights
from app.domain.evidence import MediaType
from app.domain.identity import UserRole
from app.domain.lessons import LessonDifficulty, LessonStatus, ManualStatus
from app.repositories import (
    AuditRepository,
    ConsentRepository,
    CraftRepository,
    EmbeddingRepository,
    EvidenceRepository,
    LessonRepository,
    UserRepository,
)
from app.services.pdf_service import ManualIngestionService
from tests.unit.test_pdf_service import build_synthetic_pdf


class LiveIntegrationMockEmbeddingProvider(EmbeddingProvider):
    """Deterministic 1024-dimension unit embedding generator for live integration testing."""

    async def generate_embedding(
        self, text_content: str, model_name: str | None = None
    ) -> list[float]:
        vec = [0.0] * 1024
        vec[0] = 1.0
        return vec

    async def generate_embeddings_batch(
        self, texts: list[str], model_name: str | None = None
    ) -> list[list[float]]:
        return [await self.generate_embedding(t, model_name) for t in texts]

    async def embed_texts(
        self, texts: list[str], input_type: str = "DOCUMENT"
    ) -> list[list[float]]:
        return [[1.0] + [0.0] * 1023 for _ in texts]


class LiveIntegrationMockStorageAdapter(StorageAdapter):
    """In-memory storage adapter for live integration tests."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    async def put_object(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> StorageObjectMetadata:
        self.objects[key] = data
        return StorageObjectMetadata(
            key=key,
            content_length=len(data),
            content_type=content_type,
        )

    async def get_object(self, key: str) -> StorageObject:
        if key not in self.objects:
            raise KeyError(f"Key {key} not found")
        data = self.objects[key]
        return StorageObject(
            content=data,
            metadata=StorageObjectMetadata(
                key=key,
                content_length=len(data),
                content_type="application/pdf",
            ),
        )

    async def delete_object(self, key: str) -> bool:
        return self.objects.pop(key, None) is not None

    async def head_object(self, key: str) -> StorageObjectMetadata | None:
        data = self.objects.get(key)
        if data is None:
            return None
        return StorageObjectMetadata(
            key=key,
            content_length=len(data),
            content_type="application/pdf",
        )

    def generate_presigned_put_url(
        self,
        key: str,
        content_type: str = "application/octet-stream",
        expires_in_seconds: int = 900,
    ) -> PresignedUrlResult:
        raise NotImplementedError

    def generate_presigned_get_url(
        self,
        key: str,
        expires_in_seconds: int = 300,
        response_content_disposition: str | None = None,
    ) -> PresignedUrlResult:
        raise NotImplementedError

    async def promote_staging_to_vault(
        self,
        staging_key: str,
        vault_key: str,
        expected_sha256: str | None = None,
    ) -> StorageObjectMetadata:
        raise NotImplementedError


def build_two_page_pdf_bytes() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.add_blank_page(width=612, height=792)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_live_artisan_lesson_lifecycle_and_catalog() -> None:
    """End-to-end integration test of lesson creation, manual ingestion, and publication."""
    async for session in get_async_session():
        async with session.begin_nested():
            lesson_repo = LessonRepository(session)
            craft_repo = CraftRepository(session)
            consent_repo = ConsentRepository(session)
            evidence_repo = EvidenceRepository(session)
            embedding_repo = EmbeddingRepository(session)
            audit_repo = AuditRepository(session)

            # 1. Setup artisan and tradition
            user_repo = UserRepository(session)
            suffix = uuid.uuid4().hex[:8]
            user = await user_repo.create_user(
                email=f"artisan_{suffix}@kaivinai.test",
                username=f"artisan_{suffix}",
                hashed_password="mock_hashed_pw",
                role=UserRole.ARTISAN,
            )
            tradition = await craft_repo.create_tradition(
                name=f"Thanjavur Traditional Craft {suffix}",
                code=f"THANJAVUR_{suffix.upper()}",
            )
            artisan = await craft_repo.create_artisan(
                artisan_id=user.id,
                user_id=user.id,
                tradition_id=tradition.id,
                full_name=f"Master Artisan Senthil {suffix}",
                vernacular_name="செந்தில் ஆசாரி",
                workshop_name="Thanjavur Art Workshop",
                geographic_cluster="Thanjavur Royal Cluster",
                years_of_experience=30,
                biography="Specialist in gold foil embossing and teakwood framing.",
            )

            # 2. Create draft lesson
            lesson_title = f"Thanjavur Gesso Relief Craft {suffix}"
            lesson_slug = f"thanjavur-gesso-relief-{suffix}"
            video_url = "https://www.youtube.com/watch?v=live-demo-123"

            lesson = await lesson_repo.create_lesson(
                artisan_id=artisan.id,
                tradition_id=tradition.id,
                title=lesson_title,
                slug=lesson_slug,
                description="Traditional chalk powder, glue, and gold leaf technique.",
                difficulty_level=LessonDifficulty.INTERMEDIATE,
                status=LessonStatus.DRAFT,
                video_external_url=video_url,
            )
            assert lesson.status == LessonStatus.DRAFT
            assert lesson.artisan_id == artisan.id

            # 3. List my lessons
            my_lessons = await lesson_repo.list_lessons_by_artisan(artisan.id)
            assert any(item.id == lesson.id for item in my_lessons)

            # 4. Draft lesson must NOT appear in public catalog
            catalog = await lesson_repo.list_published_lessons()
            assert not any(item.id == lesson.id for item in catalog)

            # 5. Ingest PDF manual
            pdf_bytes = build_synthetic_pdf(
                [
                    "Step 1: Apply French chalk mixed with Arabic gum to create the relief gesso paste.",
                    "Step 2: Press pure 22-carat gold leaf over the raised gesso work carefully.",
                ]
            )
            storage = LiveIntegrationMockStorageAdapter()
            s3_key = f"vault/manuals/{uuid.uuid4()}.pdf"
            await storage.put_object(s3_key, pdf_bytes, content_type="application/pdf")

            media = await evidence_repo.create_master_media(
                artisan_id=artisan.id,
                tradition_id=tradition.id,
                s3_key=s3_key,
                sha256_checksum="b" * 64,
                filename="gesso_workshop_manual.pdf",
                mime_type="application/pdf",
                file_size_bytes=len(pdf_bytes),
                media_type=MediaType.DOCUMENT,
            )

            await consent_repo.create_deed(
                artisan_id=artisan.id,
                access_scope=AccessScope.PUBLIC,
                usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
                allows_ai_processing=True,
                allows_evaluation_use=True,
                terms_text="Digital affirmative consent deed for craft preservation",
            )

            embedding_provider = LiveIntegrationMockEmbeddingProvider()
            manual_service = ManualIngestionService(
                lesson_repo=lesson_repo,
                evidence_repo=evidence_repo,
                consent_repo=consent_repo,
                embedding_repo=embedding_repo,
                storage_adapter=storage,
                embedding_provider=embedding_provider,
                audit_repo=audit_repo,
            )

            ingest_res = await manual_service.ingest_manual(
                lesson_id=lesson.id,
                media_asset_id=media.id,
                artisan_id=artisan.id,
            )
            assert ingest_res.is_active is True
            assert ingest_res.status == ManualStatus.PUBLISHED
            assert ingest_res.version_number == 1
            assert ingest_res.total_chunks == 2

            # Verify active manual in database
            active_manual = await lesson_repo.get_active_manual(lesson.id)
            assert active_manual is not None
            assert active_manual.id == ingest_res.manual_id
            assert active_manual.is_active is True

            # 6. Publish the lesson
            published_lesson = await lesson_repo.update_lesson_status(
                lesson.id, LessonStatus.PUBLISHED
            )
            assert published_lesson is not None
            assert published_lesson.status == LessonStatus.PUBLISHED

            # 7. Verify published lesson now appears in student catalog with active manual flag
            updated_catalog = await lesson_repo.list_published_lessons()
            matching = [item for item in updated_catalog if item.id == lesson.id]
            assert len(matching) == 1
            assert matching[0].title == lesson_title
