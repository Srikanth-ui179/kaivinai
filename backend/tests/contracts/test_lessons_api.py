"""API contract tests for /v1/lessons/* endpoints.

Covers all 11 mounted lesson and PDF manual RAG routes:
- POST /v1/lessons
- GET /v1/lessons/mine
- GET /v1/lessons
- GET /v1/lessons/{lesson_id}
- POST /v1/lessons/{lesson_id}/publish
- POST /v1/lessons/{lesson_id}/manuals
- GET /v1/lessons/{lesson_id}/manuals
- GET /v1/lessons/{lesson_id}/manuals/active
- GET /v1/lessons/{lesson_id}/manuals/{manual_id}
- GET /v1/lessons/{lesson_id}/manuals/active/document
- POST /v1/lessons/{lesson_id}/qa

Validates HTTP status codes, role-based access control, draft existence hiding (404),
error envelopes, storage unconfigured behavior (503), and non-leakage of internal storage keys.
"""

from __future__ import annotations

import uuid
from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.adapters.storage.base import PresignedUrlResult
from app.api.deps import (
    StorageNotConfiguredError,
    get_craft_repository,
    get_evidence_repository,
    get_lesson_qa_service,
    get_lesson_repository,
    get_manual_ingestion_service,
    get_optional_security_context,
    get_security_context,
)
from app.domain.craft import ArtisanProfile, CraftTradition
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
from app.main import app
from app.repositories.craft_repo import CraftRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.repositories.lesson_repo import LessonRepository
from app.services.pdf_service import (
    LessonQACitation,
    LessonQAResult,
    LessonQAService,
    ManualIngestionResult,
    ManualIngestionService,
)


def _make_security_context(role: UserRole, user_id: uuid.UUID | None = None) -> SecurityContext:
    uid = user_id or uuid.uuid4()
    return SecurityContext(
        user_id=uid,
        email=f"{role.value.lower()}@kaivinai.org",
        username=f"{role.value.lower()}_user",
        role=role,
        is_active=True,
    )


def _make_tradition(tradition_id: uuid.UUID | None = None) -> CraftTradition:
    return CraftTradition(
        id=tradition_id or uuid.uuid4(),
        name="Sikalnayakanpet Kalamkari",
        code="KALAMKARI",
        description="Hand-painted natural dye textile craft.",
        origin_region="Tamil Nadu",
    )


def _make_artisan(
    tradition_id: uuid.UUID,
    user_id: uuid.UUID | None = None,
    artisan_id: uuid.UUID | None = None,
) -> ArtisanProfile:
    return ArtisanProfile(
        id=artisan_id or uuid.uuid4(),
        user_id=user_id or uuid.uuid4(),
        tradition_id=tradition_id,
        full_name="Meenakshi Sundaram",
    )


def _make_lesson(
    artisan_id: uuid.UUID,
    tradition_id: uuid.UUID,
    lesson_status: LessonStatus = LessonStatus.PUBLISHED,
    video_external_url: str | None = "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    video_media_id: uuid.UUID | None = None,
) -> Lesson:
    return Lesson(
        id=uuid.uuid4(),
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        title="Natural Mordant Preparation",
        slug=f"natural-mordant-{uuid.uuid4().hex[:6]}",
        description="Foundational myrobalan and alum preparation.",
        difficulty_level=LessonDifficulty.BEGINNER,
        status=lesson_status,
        video_external_url=video_external_url,
        video_media_id=video_media_id,
    )


def _make_manual(
    lesson_id: uuid.UUID,
    media_asset_id: uuid.UUID | None = None,
    manual_status: ManualStatus = ManualStatus.PUBLISHED,
    is_active: bool = True,
) -> LessonManual:
    return LessonManual(
        id=uuid.uuid4(),
        lesson_id=lesson_id,
        media_asset_id=media_asset_id or uuid.uuid4(),
        version_number=1,
        status=manual_status,
        is_active=is_active,
        total_pages=4,
        pages_with_text=4,
        total_chunks=3,
        total_characters=1200,
        is_scanned_only=False,
    )


@pytest.fixture
def mock_lesson_repo() -> MagicMock:
    repo = MagicMock(spec=LessonRepository)
    repo.create_lesson = AsyncMock()
    repo.get_lesson = AsyncMock()
    repo.list_lessons_by_artisan = AsyncMock(return_value=[])
    repo.list_published_lessons = AsyncMock(return_value=[])
    repo.list_manuals_for_lesson = AsyncMock(return_value=[])
    repo.get_active_manual = AsyncMock(return_value=None)
    repo.get_manual = AsyncMock(return_value=None)
    repo.list_chunks_for_manual = AsyncMock(return_value=[])
    repo.update_lesson_status = AsyncMock()
    return repo


@pytest.fixture
def mock_craft_repo() -> MagicMock:
    repo = MagicMock(spec=CraftRepository)
    repo.get_tradition = AsyncMock()
    repo.get_artisan = AsyncMock()
    repo.get_artisan_by_user_id = AsyncMock()
    repo.create_artisan = AsyncMock()
    return repo


@pytest.fixture
def mock_evidence_repo() -> MagicMock:
    repo = MagicMock(spec=EvidenceRepository)
    repo.get_master_media = AsyncMock()
    return repo


@pytest.fixture
def mock_manual_service() -> MagicMock:
    service = MagicMock(spec=ManualIngestionService)
    service.ingest_manual = AsyncMock()
    return service


@pytest.fixture
def mock_qa_service() -> MagicMock:
    service = MagicMock(spec=LessonQAService)
    service.answer_question = AsyncMock()
    return service


@pytest.fixture
def client(
    mock_lesson_repo: MagicMock,
    mock_craft_repo: MagicMock,
    mock_evidence_repo: MagicMock,
    mock_manual_service: MagicMock,
    mock_qa_service: MagicMock,
) -> Generator[TestClient, None, None]:
    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo
    app.dependency_overrides[get_evidence_repository] = lambda: mock_evidence_repo
    app.dependency_overrides[get_manual_ingestion_service] = lambda: mock_manual_service
    app.dependency_overrides[get_lesson_qa_service] = lambda: mock_qa_service
    app.dependency_overrides[get_optional_security_context] = lambda: None

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


class TestLessonsAPIContracts:
    """HTTP wire-contract tests for /v1/lessons/* endpoints."""

    def test_create_lesson_as_artisan_returns_201(
        self,
        client: TestClient,
        mock_lesson_repo: MagicMock,
        mock_craft_repo: MagicMock,
    ) -> None:
        tradition = _make_tradition()
        artisan_ctx = _make_security_context(UserRole.ARTISAN)
        artisan = _make_artisan(tradition.id, user_id=artisan_ctx.user_id)
        draft_lesson = _make_lesson(artisan.id, tradition.id, lesson_status=LessonStatus.DRAFT)

        mock_craft_repo.get_tradition.return_value = tradition
        mock_craft_repo.get_artisan_by_user_id.return_value = artisan
        mock_lesson_repo.create_lesson.return_value = draft_lesson
        app.dependency_overrides[get_security_context] = lambda: artisan_ctx

        resp = client.post(
            "/v1/lessons",
            json={
                "title": "Natural Mordant Preparation",
                "description": "Foundational myrobalan and alum preparation.",
                "tradition_id": str(tradition.id),
                "difficulty_level": "BEGINNER",
                "video_external_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            },
        )
        assert resp.status_code == status.HTTP_201_CREATED
        body = resp.json()
        assert body["id"] == str(draft_lesson.id)
        assert body["status"] == "DRAFT"
        assert body["artisan_name"] == artisan.full_name
        assert body["tradition_name"] == tradition.name

    def test_create_lesson_forbidden_for_learner(self, client: TestClient) -> None:
        learner_ctx = _make_security_context(UserRole.LEARNER)
        app.dependency_overrides[get_security_context] = lambda: learner_ctx

        resp = client.post(
            "/v1/lessons",
            json={
                "title": "Unauthorized Lesson",
                "tradition_id": str(uuid.uuid4()),
            },
        )
        assert resp.status_code == status.HTTP_403_FORBIDDEN

    def test_create_lesson_rejects_invalid_video_url_scheme(
        self,
        client: TestClient,
        mock_craft_repo: MagicMock,
    ) -> None:
        tradition = _make_tradition()
        artisan_ctx = _make_security_context(UserRole.ARTISAN)
        artisan = _make_artisan(tradition.id, user_id=artisan_ctx.user_id)

        mock_craft_repo.get_tradition.return_value = tradition
        mock_craft_repo.get_artisan_by_user_id.return_value = artisan
        app.dependency_overrides[get_security_context] = lambda: artisan_ctx

        resp = client.post(
            "/v1/lessons",
            json={
                "title": "Unsafe URL Lesson",
                "tradition_id": str(tradition.id),
                "video_external_url": "javascript:alert(1)",
            },
        )
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert resp.json()["error"]["code"] == "INVALID_VIDEO_URL"

    def test_list_my_lessons_returns_artisan_lessons(
        self,
        client: TestClient,
        mock_lesson_repo: MagicMock,
        mock_craft_repo: MagicMock,
    ) -> None:
        tradition = _make_tradition()
        artisan_ctx = _make_security_context(UserRole.ARTISAN)
        artisan = _make_artisan(tradition.id, user_id=artisan_ctx.user_id)
        lesson = _make_lesson(artisan.id, tradition.id, lesson_status=LessonStatus.DRAFT)
        manual = _make_manual(lesson.id)

        mock_craft_repo.get_artisan_by_user_id.return_value = artisan
        mock_lesson_repo.list_lessons_by_artisan.return_value = [lesson]
        mock_lesson_repo.get_active_manual.return_value = manual
        app.dependency_overrides[get_security_context] = lambda: artisan_ctx

        resp = client.get("/v1/lessons/mine")
        assert resp.status_code == status.HTTP_200_OK
        body = resp.json()
        assert len(body) == 1
        assert body[0]["id"] == str(lesson.id)
        assert body[0]["has_active_manual"] is True

    def test_list_my_lessons_forbidden_for_learner(self, client: TestClient) -> None:
        learner_ctx = _make_security_context(UserRole.LEARNER)
        app.dependency_overrides[get_security_context] = lambda: learner_ctx

        resp = client.get("/v1/lessons/mine")
        assert resp.status_code == status.HTTP_403_FORBIDDEN

    def test_list_published_lessons_public(
        self,
        client: TestClient,
        mock_lesson_repo: MagicMock,
    ) -> None:
        lesson = _make_lesson(uuid.uuid4(), uuid.uuid4(), lesson_status=LessonStatus.PUBLISHED)
        mock_lesson_repo.list_published_lessons.return_value = [lesson]
        mock_lesson_repo.get_active_manual.return_value = None

        resp = client.get("/v1/lessons")
        assert resp.status_code == status.HTTP_200_OK
        body = resp.json()
        assert len(body) == 1
        assert body[0]["status"] == "PUBLISHED"
        assert body[0]["has_active_manual"] is False

    def test_get_lesson_hides_draft_from_anonymous_and_learners(
        self,
        client: TestClient,
        mock_lesson_repo: MagicMock,
    ) -> None:
        draft = _make_lesson(uuid.uuid4(), uuid.uuid4(), lesson_status=LessonStatus.DRAFT)
        mock_lesson_repo.get_lesson.return_value = draft

        anon_resp = client.get(f"/v1/lessons/{draft.id}")
        assert anon_resp.status_code == status.HTTP_404_NOT_FOUND
        assert anon_resp.json()["error"]["code"] == "LESSON_NOT_FOUND"

        learner_ctx = _make_security_context(UserRole.LEARNER)
        app.dependency_overrides[get_optional_security_context] = lambda: learner_ctx
        learner_resp = client.get(f"/v1/lessons/{draft.id}")
        assert learner_resp.status_code == status.HTTP_404_NOT_FOUND

    def test_get_lesson_allows_owner_artisan_to_view_draft(
        self,
        client: TestClient,
        mock_lesson_repo: MagicMock,
        mock_craft_repo: MagicMock,
    ) -> None:
        tradition = _make_tradition()
        artisan_ctx = _make_security_context(UserRole.ARTISAN)
        artisan = _make_artisan(tradition.id, user_id=artisan_ctx.user_id)
        draft = _make_lesson(artisan.id, tradition.id, lesson_status=LessonStatus.DRAFT)

        mock_lesson_repo.get_lesson.return_value = draft
        mock_craft_repo.get_artisan_by_user_id.return_value = artisan
        mock_craft_repo.get_artisan.return_value = artisan
        mock_craft_repo.get_tradition.return_value = tradition
        app.dependency_overrides[get_optional_security_context] = lambda: artisan_ctx

        resp = client.get(f"/v1/lessons/{draft.id}")
        assert resp.status_code == status.HTTP_200_OK
        assert resp.json()["id"] == str(draft.id)
        assert resp.json()["status"] == "DRAFT"

    def test_publish_lesson_succeeds_when_video_and_active_manual_ready(
        self,
        client: TestClient,
        mock_lesson_repo: MagicMock,
        mock_craft_repo: MagicMock,
    ) -> None:
        tradition = _make_tradition()
        artisan_ctx = _make_security_context(UserRole.ARTISAN)
        artisan = _make_artisan(tradition.id, user_id=artisan_ctx.user_id)
        draft = _make_lesson(artisan.id, tradition.id, lesson_status=LessonStatus.DRAFT)
        published = draft.model_copy(update={"status": LessonStatus.PUBLISHED})
        manual = _make_manual(draft.id)
        chunk = LessonManualChunk(
            lesson_id=draft.id,
            manual_id=manual.id,
            page_number=1,
            chunk_index=0,
            content="Soak myrobalan fruit overnight before grinding.",
            char_count=46,
            word_count=6,
            model_id=uuid.uuid4(),
        )

        mock_lesson_repo.get_lesson.return_value = draft
        mock_craft_repo.get_artisan_by_user_id.return_value = artisan
        mock_craft_repo.get_artisan.return_value = artisan
        mock_craft_repo.get_tradition.return_value = tradition
        mock_lesson_repo.get_active_manual.return_value = manual
        mock_lesson_repo.list_chunks_for_manual.return_value = [chunk]
        mock_lesson_repo.update_lesson_status.return_value = published
        app.dependency_overrides[get_security_context] = lambda: artisan_ctx

        resp = client.post(f"/v1/lessons/{draft.id}/publish")
        assert resp.status_code == status.HTTP_200_OK
        body = resp.json()
        assert body["status"] == "PUBLISHED"
        assert body["active_manual"]["id"] == str(manual.id)

    def test_publish_lesson_rejects_missing_video_and_non_owner(
        self,
        client: TestClient,
        mock_lesson_repo: MagicMock,
        mock_craft_repo: MagicMock,
    ) -> None:
        tradition = _make_tradition()
        owner = _make_artisan(tradition.id)
        other_ctx = _make_security_context(UserRole.ARTISAN)
        other = _make_artisan(tradition.id, user_id=other_ctx.user_id)
        draft_no_video = _make_lesson(
            owner.id,
            tradition.id,
            lesson_status=LessonStatus.DRAFT,
            video_external_url=None,
            video_media_id=None,
        )

        mock_lesson_repo.get_lesson.return_value = draft_no_video
        mock_craft_repo.get_artisan_by_user_id.return_value = other
        app.dependency_overrides[get_security_context] = lambda: other_ctx

        forbidden_resp = client.post(f"/v1/lessons/{draft_no_video.id}/publish")
        assert forbidden_resp.status_code == status.HTTP_403_FORBIDDEN
        assert forbidden_resp.json()["error"]["code"] == "UNAUTHORIZED_ARTISAN"

        mock_craft_repo.get_artisan_by_user_id.return_value = owner
        missing_video_resp = client.post(f"/v1/lessons/{draft_no_video.id}/publish")
        assert missing_video_resp.status_code == status.HTTP_400_BAD_REQUEST
        assert missing_video_resp.json()["error"]["code"] == "MISSING_VIDEO_SOURCE"

    def test_ingest_and_list_lesson_manuals_contracts(
        self,
        client: TestClient,
        mock_lesson_repo: MagicMock,
        mock_craft_repo: MagicMock,
        mock_manual_service: MagicMock,
    ) -> None:
        tradition = _make_tradition()
        artisan_ctx = _make_security_context(UserRole.ARTISAN)
        artisan = _make_artisan(tradition.id, user_id=artisan_ctx.user_id)
        lesson = _make_lesson(artisan.id, tradition.id)
        media_id = uuid.uuid4()
        manual = _make_manual(lesson.id, media_asset_id=media_id)

        mock_lesson_repo.get_lesson.return_value = lesson
        mock_craft_repo.get_artisan_by_user_id.return_value = artisan
        mock_manual_service.ingest_manual.return_value = ManualIngestionResult(
            manual_id=manual.id,
            lesson_id=lesson.id,
            media_asset_id=media_id,
            version_number=1,
            status=ManualStatus.PUBLISHED,
            is_active=True,
            total_pages=4,
            pages_with_text=4,
            total_chunks=3,
            total_characters=1200,
            is_scanned_only=False,
        )
        mock_lesson_repo.list_manuals_for_lesson.return_value = [manual]
        mock_lesson_repo.get_active_manual.return_value = manual
        mock_lesson_repo.get_manual.return_value = manual
        app.dependency_overrides[get_security_context] = lambda: artisan_ctx

        ingest_resp = client.post(
            f"/v1/lessons/{lesson.id}/manuals",
            json={"media_asset_id": str(media_id)},
        )
        assert ingest_resp.status_code == status.HTTP_201_CREATED
        assert ingest_resp.json()["manual_id"] == str(manual.id)
        assert ingest_resp.json()["is_active"] is True

        list_resp = client.get(f"/v1/lessons/{lesson.id}/manuals")
        assert list_resp.status_code == status.HTTP_200_OK
        assert len(list_resp.json()) == 1

        active_resp = client.get(f"/v1/lessons/{lesson.id}/manuals/active")
        assert active_resp.status_code == status.HTTP_200_OK
        assert active_resp.json()["id"] == str(manual.id)

        detail_resp = client.get(f"/v1/lessons/{lesson.id}/manuals/{manual.id}")
        assert detail_resp.status_code == status.HTTP_200_OK
        assert detail_resp.json()["version_number"] == 1

        mismatch_resp = client.get(f"/v1/lessons/{uuid.uuid4()}/manuals/{manual.id}")
        assert mismatch_resp.status_code == status.HTTP_404_NOT_FOUND
        assert mismatch_resp.json()["error"]["code"] == "MANUAL_NOT_FOUND"

    def test_get_active_manual_document_presigned_and_unconfigured_503(
        self,
        client: TestClient,
        mock_lesson_repo: MagicMock,
        mock_evidence_repo: MagicMock,
    ) -> None:
        lesson = _make_lesson(uuid.uuid4(), uuid.uuid4(), lesson_status=LessonStatus.PUBLISHED)
        manual = _make_manual(lesson.id)
        media = MasterMediaAsset(
            id=manual.media_asset_id,
            artisan_id=lesson.artisan_id,
            tradition_id=lesson.tradition_id,
            sha256_checksum="a" * 64,
            s3_key="master-vault/secret-internal-key.pdf",
            filename="mordant_manual.pdf",
            mime_type="application/pdf",
            file_size_bytes=1024,
            media_type=MediaType.DOCUMENT,
        )
        mock_lesson_repo.get_lesson.return_value = lesson
        mock_lesson_repo.get_active_manual.return_value = manual
        mock_evidence_repo.get_master_media.return_value = media

        fake_storage = MagicMock()
        fake_storage.generate_presigned_get_url.return_value = PresignedUrlResult(
            url="https://storage.example.test/signed/mordant_manual.pdf?token=abc",
            expires_in_seconds=900,
            http_method="GET",
        )
        with patch("app.api.v1.lessons.get_storage_adapter", return_value=fake_storage):
            ok_resp = client.get(f"/v1/lessons/{lesson.id}/manuals/active/document")

        assert ok_resp.status_code == status.HTTP_200_OK
        body = ok_resp.json()
        assert body["document_url"].startswith("https://storage.example.test/")
        assert body["filename"] == "mordant_manual.pdf"
        assert "master-vault/" not in str(body)

        with patch(
            "app.api.v1.lessons.get_storage_adapter",
            side_effect=StorageNotConfiguredError(),
        ):
            unconfigured_resp = client.get(f"/v1/lessons/{lesson.id}/manuals/active/document")

        assert unconfigured_resp.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        assert unconfigured_resp.json()["error"]["code"] == "STORAGE_NOT_CONFIGURED"

    def test_ask_lesson_question_grounded_abstention_and_validation(
        self,
        client: TestClient,
        mock_qa_service: MagicMock,
    ) -> None:
        learner_ctx = _make_security_context(UserRole.LEARNER)
        app.dependency_overrides[get_security_context] = lambda: learner_ctx
        lesson_id = uuid.uuid4()
        manual_id = uuid.uuid4()
        chunk_id = uuid.uuid4()

        mock_qa_service.answer_question.return_value = LessonQAResult(
            lesson_id=lesson_id,
            manual_id=manual_id,
            version_number=1,
            answer="Myrobalan is soaked overnight before grinding [1].",
            citations=[
                LessonQACitation(
                    citation_index=1,
                    page_number=2,
                    chunk_id=chunk_id,
                    snippet="Soak myrobalan overnight.",
                    page_url=f"/v1/lessons/{lesson_id}/manuals/active#page=2",
                )
            ],
            is_abstained=False,
        )

        ok_resp = client.post(
            f"/v1/lessons/{lesson_id}/qa",
            json={"question": "How long is myrobalan soaked?", "top_k": 5},
        )
        assert ok_resp.status_code == status.HTTP_200_OK
        data = ok_resp.json()
        assert data["is_abstained"] is False
        assert data["citations"][0]["page_number"] == 2

        mock_qa_service.answer_question.return_value = LessonQAResult(
            lesson_id=lesson_id,
            manual_id=manual_id,
            version_number=1,
            answer="The manual does not cover synthetic acrylic dyes.",
            citations=[],
            is_abstained=True,
            abstention_category="INSUFFICIENT_EVIDENCE",
            abstention_reason="No matching evidence in active manual.",
        )
        abstain_resp = client.post(
            f"/v1/lessons/{lesson_id}/qa",
            json={"question": "What acrylic ratio is recommended?"},
        )
        assert abstain_resp.status_code == status.HTTP_200_OK
        assert abstain_resp.json()["is_abstained"] is True
        assert abstain_resp.json()["abstention_category"] == "INSUFFICIENT_EVIDENCE"

        invalid_resp = client.post(
            f"/v1/lessons/{lesson_id}/qa",
            json={"question": "Hi"},
        )
        assert invalid_resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
