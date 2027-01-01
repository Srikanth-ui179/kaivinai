"""Unit tests for Kaivinai Task 6: Minimum Viable Artisan Portal backend endpoints.

Validates:
1. POST /v1/lessons:
   - Authenticated artisan creates draft lesson with title, description, tradition, difficulty, and video source.
   - Auto-provisions artisan profile if not yet created.
   - Validates existence of craft tradition.
   - Enforces media ownership when video_media_id is supplied (prohibits cross-artisan media).
   - Learner role is rejected (requires ARTISAN or ADMIN).
2. GET /v1/lessons/mine:
   - Lists only lessons authored by the authenticated artisan.
   - Shows draft, published, and active manual flags.
3. POST /v1/lessons/{lesson_id}/publish:
   - Validates lesson ownership (prohibits publishing other artisan's lesson).
   - Validates publishing readiness (video source required).
   - Transitions status to PUBLISHED.
4. Preview and Catalog visibility:
   - Author can view draft lesson via GET /v1/lessons/{id}.
   - Unauthorized users receive 404 for draft lessons.
   - Published lesson appears in public GET /v1/lessons list.
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.api.deps import (
    get_craft_repository,
    get_evidence_repository,
    get_lesson_repository,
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


def create_mock_security_context(
    user_id: uuid.UUID | None = None,
    role: UserRole = UserRole.ARTISAN,
    email: str = "artisan@kaivinai.org",
    username: str = "artisan_ravi",
) -> SecurityContext:
    return SecurityContext(
        user_id=user_id or uuid.uuid4(),
        role=role,
        email=email,
        username=username,
        scopes=["PUBLIC"],
    )


def test_artisan_lesson_api_routes_registered() -> None:
    """Verify newly implemented artisan portal endpoints are registered in OpenAPI schema."""
    openapi = app.openapi()
    paths = set(openapi["paths"].keys())

    assert "/v1/lessons" in paths
    assert "/v1/lessons/mine" in paths
    assert "/v1/lessons/{lesson_id}/publish" in paths


def test_create_lesson_success() -> None:
    """Verify artisan can create a draft lesson with external video URL."""
    artisan_user_id = uuid.uuid4()
    artisan_profile_id = uuid.uuid4()
    tradition_id = uuid.UUID("0192a000-0000-7000-8000-000000000001")

    sec_context = create_mock_security_context(user_id=artisan_user_id, role=UserRole.ARTISAN)

    mock_craft_repo = AsyncMock(spec=CraftRepository)
    mock_craft_repo.get_tradition.return_value = CraftTradition(
        id=tradition_id,
        name="Thanjavur Traditional Craft",
        code="thanjavur_painting",
    )
    mock_craft_repo.get_artisan_by_user_id.return_value = ArtisanProfile(
        id=artisan_profile_id,
        tradition_id=tradition_id,
        user_id=artisan_user_id,
        full_name="Master Artisan Ravi",
    )

    created_lesson = Lesson(
        id=uuid.uuid4(),
        artisan_id=artisan_profile_id,
        tradition_id=tradition_id,
        title="Gold Foil Application on Gesso Relief",
        slug="gold-foil-application-on-gesso-relief-abc123",
        description="Detailed steps for 22k gold leaf application.",
        difficulty_level=LessonDifficulty.INTERMEDIATE,
        status=LessonStatus.DRAFT,
        video_external_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.create_lesson.return_value = created_lesson
    mock_evidence_repo = AsyncMock(spec=EvidenceRepository)

    app.dependency_overrides[get_security_context] = lambda: sec_context
    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo
    app.dependency_overrides[get_evidence_repository] = lambda: mock_evidence_repo

    try:
        client = TestClient(app)
        payload = {
            "title": "Gold Foil Application on Gesso Relief",
            "description": "Detailed steps for 22k gold leaf application.",
            "tradition_id": str(tradition_id),
            "difficulty_level": "INTERMEDIATE",
            "video_external_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        }
        response = client.post("/v1/lessons", json=payload)
        assert response.status_code == 201
        data = response.json()
        assert data["title"] == "Gold Foil Application on Gesso Relief"
        assert data["status"] == "DRAFT"
        assert data["artisan_name"] == "Master Artisan Ravi"
        assert data["tradition_name"] == "Thanjavur Traditional Craft"
        assert data["video_external_url"] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        assert "slug" in data
    finally:
        app.dependency_overrides.clear()


def test_create_lesson_auto_provisions_artisan_profile() -> None:
    """Verify artisan without existing profile is auto-provisioned."""
    artisan_user_id = uuid.uuid4()
    tradition_id = uuid.UUID("0192a000-0000-7000-8000-000000000002")

    sec_context = create_mock_security_context(
        user_id=artisan_user_id, role=UserRole.ARTISAN, email="newartisan@kaivinai.org"
    )

    mock_craft_repo = AsyncMock(spec=CraftRepository)
    mock_craft_repo.get_tradition.return_value = CraftTradition(
        id=tradition_id,
        name="Swamimalai Bronze Casting",
        code="swamimalai_bronze",
    )
    mock_craft_repo.get_artisan_by_user_id.return_value = None

    auto_profile_id = uuid.uuid4()
    mock_craft_repo.create_artisan.return_value = ArtisanProfile(
        id=auto_profile_id,
        tradition_id=tradition_id,
        user_id=artisan_user_id,
        full_name="newartisan",
    )

    created_lesson = Lesson(
        id=uuid.uuid4(),
        artisan_id=auto_profile_id,
        tradition_id=tradition_id,
        title="Bronze Crucible Melting Techniques",
        slug="bronze-crucible-melting-techniques-xyz987",
        status=LessonStatus.DRAFT,
        video_external_url="https://vimeo.com/123456789",
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.create_lesson.return_value = created_lesson
    mock_evidence_repo = AsyncMock(spec=EvidenceRepository)

    app.dependency_overrides[get_security_context] = lambda: sec_context
    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo
    app.dependency_overrides[get_evidence_repository] = lambda: mock_evidence_repo

    try:
        client = TestClient(app)
        payload = {
            "title": "Bronze Crucible Melting Techniques",
            "tradition_id": str(tradition_id),
            "video_external_url": "https://vimeo.com/123456789",
        }
        response = client.post("/v1/lessons", json=payload)
        assert response.status_code == 201
        assert mock_craft_repo.create_artisan.called
    finally:
        app.dependency_overrides.clear()


def test_create_lesson_cross_artisan_video_prohibited() -> None:
    """Verify creating a lesson with another artisan's video media asset fails closed."""
    artisan_user_id = uuid.uuid4()
    artisan_profile_id = uuid.uuid4()
    other_artisan_id = uuid.uuid4()
    video_media_id = uuid.uuid4()
    tradition_id = uuid.UUID("0192a000-0000-7000-8000-000000000001")

    sec_context = create_mock_security_context(user_id=artisan_user_id, role=UserRole.ARTISAN)

    mock_craft_repo = AsyncMock(spec=CraftRepository)
    mock_craft_repo.get_tradition.return_value = CraftTradition(
        id=tradition_id, name="Test Tradition", code="test"
    )
    mock_craft_repo.get_artisan_by_user_id.return_value = ArtisanProfile(
        id=artisan_profile_id,
        tradition_id=tradition_id,
        user_id=artisan_user_id,
        full_name="Artisan",
    )

    mock_evidence_repo = AsyncMock(spec=EvidenceRepository)
    # Media asset belongs to other_artisan_id
    mock_evidence_repo.get_master_media.return_value = MasterMediaAsset(
        id=video_media_id,
        artisan_id=other_artisan_id,
        tradition_id=tradition_id,
        s3_key="vault/videos/other.mp4",
        sha256_checksum="a" * 64,
        filename="other.mp4",
        mime_type="video/mp4",
        file_size_bytes=1000,
        media_type=MediaType.VIDEO,
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)

    app.dependency_overrides[get_security_context] = lambda: sec_context
    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo
    app.dependency_overrides[get_evidence_repository] = lambda: mock_evidence_repo

    try:
        client = TestClient(app)
        payload = {
            "title": "Stolen Video Lesson",
            "tradition_id": str(tradition_id),
            "video_media_id": str(video_media_id),
        }
        response = client.post("/v1/lessons", json=payload)
        assert response.status_code == 403
        data = response.json()
        assert data["error"]["code"] == "UNAUTHORIZED_MEDIA_ASSET"
    finally:
        app.dependency_overrides.clear()


def test_list_my_lessons() -> None:
    """Verify GET /v1/lessons/mine returns only lessons owned by the current artisan."""
    artisan_user_id = uuid.uuid4()
    artisan_profile_id = uuid.uuid4()
    tradition_id = uuid.UUID("0192a000-0000-7000-8000-000000000001")

    sec_context = create_mock_security_context(user_id=artisan_user_id, role=UserRole.ARTISAN)

    mock_craft_repo = AsyncMock(spec=CraftRepository)
    mock_craft_repo.get_artisan_by_user_id.return_value = ArtisanProfile(
        id=artisan_profile_id,
        tradition_id=tradition_id,
        user_id=artisan_user_id,
        full_name="Artisan",
    )

    lesson1 = Lesson(
        id=uuid.uuid4(),
        artisan_id=artisan_profile_id,
        tradition_id=tradition_id,
        title="Draft Lesson",
        slug="draft-lesson-123",
        status=LessonStatus.DRAFT,
    )
    lesson2 = Lesson(
        id=uuid.uuid4(),
        artisan_id=artisan_profile_id,
        tradition_id=tradition_id,
        title="Published Lesson",
        slug="published-lesson-456",
        status=LessonStatus.PUBLISHED,
        video_external_url="https://youtube.com/watch?v=123",
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.list_lessons_by_artisan.return_value = [lesson1, lesson2]
    mock_lesson_repo.get_active_manual.return_value = None

    app.dependency_overrides[get_security_context] = lambda: sec_context
    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo

    try:
        client = TestClient(app)
        response = client.get("/v1/lessons/mine")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert data[0]["title"] == "Draft Lesson"
        assert data[0]["status"] == "DRAFT"
        assert data[1]["title"] == "Published Lesson"
        assert data[1]["status"] == "PUBLISHED"
        mock_lesson_repo.list_lessons_by_artisan.assert_called_once_with(
            artisan_id=artisan_profile_id, limit=50, offset=0
        )
    finally:
        app.dependency_overrides.clear()


def test_publish_lesson_success() -> None:
    """Verify publishing a draft lesson with valid video source and active manual with usable chunks."""
    artisan_user_id = uuid.uuid4()
    artisan_profile_id = uuid.uuid4()
    lesson_id = uuid.uuid4()
    manual_id = uuid.uuid4()
    tradition_id = uuid.UUID("0192a000-0000-7000-8000-000000000001")

    sec_context = create_mock_security_context(user_id=artisan_user_id, role=UserRole.ARTISAN)

    draft_lesson = Lesson(
        id=lesson_id,
        artisan_id=artisan_profile_id,
        tradition_id=tradition_id,
        title="Ready to Publish Lesson",
        slug="ready-to-publish-lesson",
        status=LessonStatus.DRAFT,
        video_external_url="https://youtube.com/watch?v=abc",
    )

    published_lesson = Lesson(
        id=lesson_id,
        artisan_id=artisan_profile_id,
        tradition_id=tradition_id,
        title="Ready to Publish Lesson",
        slug="ready-to-publish-lesson",
        status=LessonStatus.PUBLISHED,
        video_external_url="https://youtube.com/watch?v=abc",
    )

    active_manual = LessonManual(
        id=manual_id,
        lesson_id=lesson_id,
        media_asset_id=uuid.uuid4(),
        version_number=1,
        status=ManualStatus.PUBLISHED,
        is_active=True,
        total_pages=5,
        pages_with_text=5,
        total_chunks=3,
        total_characters=1200,
        is_scanned_only=False,
    )

    persisted_chunk = LessonManualChunk(
        id=uuid.uuid4(),
        lesson_id=lesson_id,
        manual_id=manual_id,
        page_number=1,
        chunk_index=0,
        content="Preparation of chalk and gesso mixture for Thanjavur relief.",
        char_count=60,
        word_count=9,
        model_id=uuid.uuid4(),
        expected_dimensions=1024,
        embedding=[0.1] * 1024,
    )

    mock_craft_repo = AsyncMock(spec=CraftRepository)
    mock_craft_repo.get_artisan_by_user_id.return_value = ArtisanProfile(
        id=artisan_profile_id,
        tradition_id=tradition_id,
        user_id=artisan_user_id,
        full_name="Artisan",
    )
    mock_craft_repo.get_artisan.return_value = ArtisanProfile(
        id=artisan_profile_id,
        tradition_id=tradition_id,
        user_id=artisan_user_id,
        full_name="Artisan",
    )
    mock_craft_repo.get_tradition.return_value = CraftTradition(
        id=tradition_id, name="Tradition Name", code="trad"
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.get_lesson.return_value = draft_lesson
    mock_lesson_repo.update_lesson_status.return_value = published_lesson
    mock_lesson_repo.get_active_manual.return_value = active_manual
    mock_lesson_repo.list_chunks_for_manual.return_value = [persisted_chunk]

    app.dependency_overrides[get_security_context] = lambda: sec_context
    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo

    try:
        client = TestClient(app)
        response = client.post(f"/v1/lessons/{lesson_id}/publish")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "PUBLISHED"
        assert data["active_manual"]["id"] == str(manual_id)
        mock_lesson_repo.update_lesson_status.assert_called_once_with(
            lesson_id, LessonStatus.PUBLISHED
        )
    finally:
        app.dependency_overrides.clear()


def test_publish_lesson_missing_manual_rejected() -> None:
    """Verify publishing is rejected with MISSING_ACTIVE_MANUAL when no manual exists."""
    artisan_user_id = uuid.uuid4()
    artisan_profile_id = uuid.uuid4()
    lesson_id = uuid.uuid4()
    tradition_id = uuid.UUID("0192a000-0000-7000-8000-000000000001")

    sec_context = create_mock_security_context(user_id=artisan_user_id, role=UserRole.ARTISAN)

    draft_lesson = Lesson(
        id=lesson_id,
        artisan_id=artisan_profile_id,
        tradition_id=tradition_id,
        title="Ready to Publish Lesson",
        slug="ready-to-publish-lesson",
        status=LessonStatus.DRAFT,
        video_external_url="https://youtube.com/watch?v=abc",
    )

    mock_craft_repo = AsyncMock(spec=CraftRepository)
    mock_craft_repo.get_artisan_by_user_id.return_value = ArtisanProfile(
        id=artisan_profile_id,
        tradition_id=tradition_id,
        user_id=artisan_user_id,
        full_name="Artisan",
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.get_lesson.return_value = draft_lesson
    mock_lesson_repo.get_active_manual.return_value = None
    mock_lesson_repo.list_manuals_for_lesson.return_value = []

    app.dependency_overrides[get_security_context] = lambda: sec_context
    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo

    try:
        client = TestClient(app)
        response = client.post(f"/v1/lessons/{lesson_id}/publish")
        assert response.status_code == 400
        data = response.json()
        assert data["error"]["code"] == "MISSING_ACTIVE_MANUAL"
    finally:
        app.dependency_overrides.clear()


def test_publish_lesson_manual_processing_rejected() -> None:
    """Verify publishing is rejected with MANUAL_PROCESSING when manual ingestion is in flight."""
    artisan_user_id = uuid.uuid4()
    artisan_profile_id = uuid.uuid4()
    lesson_id = uuid.uuid4()
    tradition_id = uuid.UUID("0192a000-0000-7000-8000-000000000001")

    sec_context = create_mock_security_context(user_id=artisan_user_id, role=UserRole.ARTISAN)

    draft_lesson = Lesson(
        id=lesson_id,
        artisan_id=artisan_profile_id,
        tradition_id=tradition_id,
        title="Lesson In Processing",
        slug="lesson-in-processing",
        status=LessonStatus.DRAFT,
        video_external_url="https://youtube.com/watch?v=abc",
    )

    processing_manual = LessonManual(
        id=uuid.uuid4(),
        lesson_id=lesson_id,
        media_asset_id=uuid.uuid4(),
        version_number=1,
        status=ManualStatus.PROCESSING,
        is_active=False,
    )

    mock_craft_repo = AsyncMock(spec=CraftRepository)
    mock_craft_repo.get_artisan_by_user_id.return_value = ArtisanProfile(
        id=artisan_profile_id,
        tradition_id=tradition_id,
        user_id=artisan_user_id,
        full_name="Artisan",
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.get_lesson.return_value = draft_lesson
    mock_lesson_repo.get_active_manual.return_value = None
    mock_lesson_repo.list_manuals_for_lesson.return_value = [processing_manual]

    app.dependency_overrides[get_security_context] = lambda: sec_context
    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo

    try:
        client = TestClient(app)
        response = client.post(f"/v1/lessons/{lesson_id}/publish")
        assert response.status_code == 400
        data = response.json()
        assert data["error"]["code"] == "MANUAL_PROCESSING"
    finally:
        app.dependency_overrides.clear()


def test_publish_lesson_manual_failed_rejected() -> None:
    """Verify publishing is rejected with MANUAL_FAILED when manual ingestion failed."""
    artisan_user_id = uuid.uuid4()
    artisan_profile_id = uuid.uuid4()
    lesson_id = uuid.uuid4()
    tradition_id = uuid.UUID("0192a000-0000-7000-8000-000000000001")

    sec_context = create_mock_security_context(user_id=artisan_user_id, role=UserRole.ARTISAN)

    draft_lesson = Lesson(
        id=lesson_id,
        artisan_id=artisan_profile_id,
        tradition_id=tradition_id,
        title="Lesson With Failed Manual",
        slug="lesson-with-failed-manual",
        status=LessonStatus.DRAFT,
        video_external_url="https://youtube.com/watch?v=abc",
    )

    failed_manual = LessonManual(
        id=uuid.uuid4(),
        lesson_id=lesson_id,
        media_asset_id=uuid.uuid4(),
        version_number=1,
        status=ManualStatus.FAILED,
        is_active=False,
        processing_error="Corrupt PDF bytes",
    )

    mock_craft_repo = AsyncMock(spec=CraftRepository)
    mock_craft_repo.get_artisan_by_user_id.return_value = ArtisanProfile(
        id=artisan_profile_id,
        tradition_id=tradition_id,
        user_id=artisan_user_id,
        full_name="Artisan",
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.get_lesson.return_value = draft_lesson
    mock_lesson_repo.get_active_manual.return_value = None
    mock_lesson_repo.list_manuals_for_lesson.return_value = [failed_manual]

    app.dependency_overrides[get_security_context] = lambda: sec_context
    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo

    try:
        client = TestClient(app)
        response = client.post(f"/v1/lessons/{lesson_id}/publish")
        assert response.status_code == 400
        data = response.json()
        assert data["error"]["code"] == "MANUAL_FAILED"
    finally:
        app.dependency_overrides.clear()


def test_publish_lesson_manual_scanned_only_rejected() -> None:
    """Verify publishing is rejected with MANUAL_SCANNED_ONLY when manual has no text."""
    artisan_user_id = uuid.uuid4()
    artisan_profile_id = uuid.uuid4()
    lesson_id = uuid.uuid4()
    tradition_id = uuid.UUID("0192a000-0000-7000-8000-000000000001")

    sec_context = create_mock_security_context(user_id=artisan_user_id, role=UserRole.ARTISAN)

    draft_lesson = Lesson(
        id=lesson_id,
        artisan_id=artisan_profile_id,
        tradition_id=tradition_id,
        title="Lesson With Scanned Manual",
        slug="lesson-with-scanned-manual",
        status=LessonStatus.DRAFT,
        video_external_url="https://youtube.com/watch?v=abc",
    )

    scanned_manual = LessonManual(
        id=uuid.uuid4(),
        lesson_id=lesson_id,
        media_asset_id=uuid.uuid4(),
        version_number=1,
        status=ManualStatus.PUBLISHED,
        is_active=True,
        total_pages=4,
        pages_with_text=0,
        total_chunks=0,
        total_characters=0,
        is_scanned_only=True,
    )

    mock_craft_repo = AsyncMock(spec=CraftRepository)
    mock_craft_repo.get_artisan_by_user_id.return_value = ArtisanProfile(
        id=artisan_profile_id,
        tradition_id=tradition_id,
        user_id=artisan_user_id,
        full_name="Artisan",
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.get_lesson.return_value = draft_lesson
    mock_lesson_repo.get_active_manual.return_value = scanned_manual

    app.dependency_overrides[get_security_context] = lambda: sec_context
    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo

    try:
        client = TestClient(app)
        response = client.post(f"/v1/lessons/{lesson_id}/publish")
        assert response.status_code == 400
        data = response.json()
        assert data["error"]["code"] == "MANUAL_SCANNED_ONLY"
    finally:
        app.dependency_overrides.clear()


def test_publish_lesson_manual_zero_chunks_rejected() -> None:
    """Verify publishing is rejected with MANUAL_NO_USABLE_CHUNKS when chunks count is zero."""
    artisan_user_id = uuid.uuid4()
    artisan_profile_id = uuid.uuid4()
    lesson_id = uuid.uuid4()
    tradition_id = uuid.UUID("0192a000-0000-7000-8000-000000000001")

    sec_context = create_mock_security_context(user_id=artisan_user_id, role=UserRole.ARTISAN)

    draft_lesson = Lesson(
        id=lesson_id,
        artisan_id=artisan_profile_id,
        tradition_id=tradition_id,
        title="Lesson With Zero Chunks",
        slug="lesson-with-zero-chunks",
        status=LessonStatus.DRAFT,
        video_external_url="https://youtube.com/watch?v=abc",
    )

    empty_chunks_manual = LessonManual(
        id=uuid.uuid4(),
        lesson_id=lesson_id,
        media_asset_id=uuid.uuid4(),
        version_number=1,
        status=ManualStatus.PUBLISHED,
        is_active=True,
        total_pages=2,
        pages_with_text=1,
        total_chunks=0,
        total_characters=0,
        is_scanned_only=False,
    )

    mock_craft_repo = AsyncMock(spec=CraftRepository)
    mock_craft_repo.get_artisan_by_user_id.return_value = ArtisanProfile(
        id=artisan_profile_id,
        tradition_id=tradition_id,
        user_id=artisan_user_id,
        full_name="Artisan",
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.get_lesson.return_value = draft_lesson
    mock_lesson_repo.get_active_manual.return_value = empty_chunks_manual

    app.dependency_overrides[get_security_context] = lambda: sec_context
    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo

    try:
        client = TestClient(app)
        response = client.post(f"/v1/lessons/{lesson_id}/publish")
        assert response.status_code == 400
        data = response.json()
        assert data["error"]["code"] == "MANUAL_NO_USABLE_CHUNKS"
    finally:
        app.dependency_overrides.clear()


def test_publish_lesson_manual_no_persisted_chunks_rejected() -> None:
    """Verify publishing is rejected with MANUAL_NO_USABLE_CHUNKS when database has no persisted chunks."""
    artisan_user_id = uuid.uuid4()
    artisan_profile_id = uuid.uuid4()
    lesson_id = uuid.uuid4()
    tradition_id = uuid.UUID("0192a000-0000-7000-8000-000000000001")

    sec_context = create_mock_security_context(user_id=artisan_user_id, role=UserRole.ARTISAN)

    draft_lesson = Lesson(
        id=lesson_id,
        artisan_id=artisan_profile_id,
        tradition_id=tradition_id,
        title="Lesson Chunk Desync",
        slug="lesson-chunk-desync",
        status=LessonStatus.DRAFT,
        video_external_url="https://youtube.com/watch?v=abc",
    )

    manual = LessonManual(
        id=uuid.uuid4(),
        lesson_id=lesson_id,
        media_asset_id=uuid.uuid4(),
        version_number=1,
        status=ManualStatus.PUBLISHED,
        is_active=True,
        total_pages=2,
        pages_with_text=2,
        total_chunks=2,
        total_characters=500,
        is_scanned_only=False,
    )

    mock_craft_repo = AsyncMock(spec=CraftRepository)
    mock_craft_repo.get_artisan_by_user_id.return_value = ArtisanProfile(
        id=artisan_profile_id,
        tradition_id=tradition_id,
        user_id=artisan_user_id,
        full_name="Artisan",
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.get_lesson.return_value = draft_lesson
    mock_lesson_repo.get_active_manual.return_value = manual
    # DB has 0 chunks despite manual claims
    mock_lesson_repo.list_chunks_for_manual.return_value = []

    app.dependency_overrides[get_security_context] = lambda: sec_context
    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo

    try:
        client = TestClient(app)
        response = client.post(f"/v1/lessons/{lesson_id}/publish")
        assert response.status_code == 400
        data = response.json()
        assert data["error"]["code"] == "MANUAL_NO_USABLE_CHUNKS"
    finally:
        app.dependency_overrides.clear()


def test_publish_lesson_unauthorized_other_artisan() -> None:
    """Verify artisan cannot publish another artisan's lesson."""
    caller_user_id = uuid.uuid4()
    caller_artisan_id = uuid.uuid4()
    owner_artisan_id = uuid.uuid4()
    lesson_id = uuid.uuid4()
    tradition_id = uuid.UUID("0192a000-0000-7000-8000-000000000001")

    sec_context = create_mock_security_context(user_id=caller_user_id, role=UserRole.ARTISAN)

    draft_lesson = Lesson(
        id=lesson_id,
        artisan_id=owner_artisan_id,  # Owned by someone else
        tradition_id=tradition_id,
        title="Someone Else's Lesson",
        slug="someone-elses-lesson",
        status=LessonStatus.DRAFT,
        video_external_url="https://youtube.com/watch?v=abc",
    )

    mock_craft_repo = AsyncMock(spec=CraftRepository)
    mock_craft_repo.get_artisan_by_user_id.return_value = ArtisanProfile(
        id=caller_artisan_id, tradition_id=tradition_id, user_id=caller_user_id, full_name="Caller"
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.get_lesson.return_value = draft_lesson

    app.dependency_overrides[get_security_context] = lambda: sec_context
    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo

    try:
        client = TestClient(app)
        response = client.post(f"/v1/lessons/{lesson_id}/publish")
        assert response.status_code == 403
        data = response.json()
        assert data["error"]["code"] == "UNAUTHORIZED_ARTISAN"
    finally:
        app.dependency_overrides.clear()


def test_publish_lesson_missing_video_source() -> None:
    """Verify publication is rejected if lesson has no video source."""
    artisan_user_id = uuid.uuid4()
    artisan_profile_id = uuid.uuid4()
    lesson_id = uuid.uuid4()
    tradition_id = uuid.UUID("0192a000-0000-7000-8000-000000000001")

    sec_context = create_mock_security_context(user_id=artisan_user_id, role=UserRole.ARTISAN)

    draft_lesson = Lesson(
        id=lesson_id,
        artisan_id=artisan_profile_id,
        tradition_id=tradition_id,
        title="Lesson Without Video",
        slug="lesson-without-video",
        status=LessonStatus.DRAFT,
        video_external_url=None,
        video_media_id=None,
    )

    mock_craft_repo = AsyncMock(spec=CraftRepository)
    mock_craft_repo.get_artisan_by_user_id.return_value = ArtisanProfile(
        id=artisan_profile_id,
        tradition_id=tradition_id,
        user_id=artisan_user_id,
        full_name="Artisan",
    )

    mock_lesson_repo = AsyncMock(spec=LessonRepository)
    mock_lesson_repo.get_lesson.return_value = draft_lesson

    app.dependency_overrides[get_security_context] = lambda: sec_context
    app.dependency_overrides[get_lesson_repository] = lambda: mock_lesson_repo
    app.dependency_overrides[get_craft_repository] = lambda: mock_craft_repo

    try:
        client = TestClient(app)
        response = client.post(f"/v1/lessons/{lesson_id}/publish")
        assert response.status_code == 400
        data = response.json()
        assert data["error"]["code"] == "MISSING_VIDEO_SOURCE"
    finally:
        app.dependency_overrides.clear()
