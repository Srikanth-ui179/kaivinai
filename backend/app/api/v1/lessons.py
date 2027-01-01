"""Lesson and Lesson Manual API Routes (/v1/lessons/*).

Fulfills Kaivinai Craft Learning Platform Requirements:
- POST /v1/lessons/{lesson_id}/manuals: Ingest an instructional PDF manual for a lesson.
- GET /v1/lessons/{lesson_id}/manuals: List all manual versions for a lesson.
- GET /v1/lessons/{lesson_id}/manuals/active: Retrieve the currently published active manual.
- GET /v1/lessons/{lesson_id}/manuals/{manual_id}: Retrieve status of a specific manual version.
- Enforces strict artisan ownership, media asset ownership, and AI-processing consent.
- Returns clean, safe processing results without leaking storage keys or internal paths.
"""

import re
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import (
    StorageNotConfiguredError,
    get_craft_repository,
    get_evidence_repository,
    get_lesson_qa_service,
    get_lesson_repository,
    get_manual_ingestion_service,
    get_optional_security_context,
    get_storage_adapter,
    require_role,
)
from app.core.errors import AuthorizationError, NotFoundError, ValidationError
from app.domain.identity import SecurityContext, UserRole
from app.domain.lessons import LessonDifficulty, LessonStatus, ManualStatus
from app.repositories.craft_repo import CraftRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.repositories.lesson_repo import LessonRepository
from app.services.pdf_service import (
    LessonQAResult,
    LessonQAService,
    ManualIngestionResult,
    ManualIngestionService,
)

router = APIRouter(prefix="/lessons", tags=["lessons"])


class LessonSummaryResponse(BaseModel):
    """Public summary representation of a published craft lesson."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: uuid.UUID
    title: str
    slug: str
    description: str | None = None
    difficulty_level: LessonDifficulty
    status: LessonStatus
    artisan_id: uuid.UUID
    tradition_id: uuid.UUID
    has_active_manual: bool = False
    created_at: datetime | None = None


class ManualResponse(BaseModel):
    """Public representation of a lesson manual version."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: uuid.UUID
    lesson_id: uuid.UUID
    media_asset_id: uuid.UUID
    version_number: int
    status: ManualStatus
    is_active: bool
    total_pages: int
    pages_with_text: int
    total_chunks: int
    total_characters: int
    is_scanned_only: bool
    processing_error: str | None = None


class LessonDetailResponse(BaseModel):
    """Full detail of a craft lesson for student learning."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: uuid.UUID
    title: str
    slug: str
    description: str | None = None
    difficulty_level: LessonDifficulty
    status: LessonStatus
    artisan_id: uuid.UUID
    tradition_id: uuid.UUID
    artisan_name: str | None = None
    tradition_name: str | None = None
    video_media_id: uuid.UUID | None = None
    video_external_url: str | None = None
    active_manual: ManualResponse | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ManualDocumentResponse(BaseModel):
    """Presigned viewing document result for the active manual PDF."""

    model_config = ConfigDict(frozen=True)

    manual_id: uuid.UUID
    lesson_id: uuid.UUID
    version_number: int
    total_pages: int
    filename: str
    document_url: str
    expires_in_seconds: int


class LessonCreateRequest(BaseModel):
    """Payload to create a new craft lesson in draft status."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(
        ...,
        min_length=3,
        max_length=200,
        description="Title of the craft lesson.",
    )
    description: str | None = Field(
        default=None,
        max_length=2000,
        description="Comprehensive description of the craft techniques taught.",
    )
    tradition_id: uuid.UUID = Field(
        ...,
        description="Target craft tradition ID.",
    )
    difficulty_level: LessonDifficulty = Field(
        default=LessonDifficulty.BEGINNER,
        description="Skill tier required for lesson comprehension.",
    )
    video_external_url: str | None = Field(
        default=None,
        max_length=1000,
        description="Supported external streaming video URL (e.g. YouTube, Vimeo, direct MP4).",
    )
    video_media_id: uuid.UUID | None = Field(
        default=None,
        description="Registered master media asset ID representing an uploaded demonstration video.",
    )


class ManualIngestRequest(BaseModel):
    """Payload to initiate ingestion of a PDF manual for a craft lesson."""

    model_config = ConfigDict(extra="forbid")

    media_asset_id: uuid.UUID = Field(
        ...,
        description="ID of the registered master media asset representing the PDF document.",
    )


class ManualIngestionResponse(BaseModel):
    """Response returned upon manual ingestion attempt."""

    model_config = ConfigDict(frozen=True)

    manual_id: uuid.UUID
    lesson_id: uuid.UUID
    media_asset_id: uuid.UUID
    version_number: int
    status: ManualStatus
    is_active: bool
    total_pages: int
    pages_with_text: int
    total_chunks: int
    total_characters: int
    is_scanned_only: bool
    error: str | None = None
    error_code: str | None = None


@router.post(
    "/{lesson_id}/manuals",
    response_model=ManualIngestionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest an instructional PDF manual for a lesson",
)
async def ingest_lesson_manual(
    lesson_id: uuid.UUID,
    payload: ManualIngestRequest,
    security_context: Annotated[
        SecurityContext, Depends(require_role(UserRole.ARTISAN, UserRole.ADMIN))
    ],
    manual_ingestion_service: Annotated[
        ManualIngestionService, Depends(get_manual_ingestion_service)
    ],
    lesson_repo: Annotated[LessonRepository, Depends(get_lesson_repository)],
    craft_repo: Annotated[CraftRepository, Depends(get_craft_repository)],
) -> ManualIngestionResponse:
    """Ingest a PDF manual, extract page-aware chunks, generate embeddings, and atomically activate.

    Fails closed before parsing or version allocation if ownership or consent verification fails.
    """
    # 1. Resolve artisan identity from security context
    lesson = await lesson_repo.get_lesson(lesson_id)
    if lesson is None:
        raise NotFoundError(
            message=f"Lesson '{lesson_id}' not found.",
            code="LESSON_NOT_FOUND",
        )

    artisan_profile = await craft_repo.get_artisan_by_user_id(security_context.user_id)
    if artisan_profile is not None:
        effective_artisan_id = artisan_profile.id
    elif security_context.user_id == lesson.artisan_id:
        effective_artisan_id = security_context.user_id
    elif security_context.role == UserRole.ADMIN:
        effective_artisan_id = lesson.artisan_id
    else:
        raise AuthorizationError(
            message="Authenticated user has no artisan profile associated with this lesson.",
            code="UNAUTHORIZED_ARTISAN",
        )

    # 2. Ingest manual via authoritative service
    result: ManualIngestionResult = await manual_ingestion_service.ingest_manual(
        lesson_id=lesson_id,
        media_asset_id=payload.media_asset_id,
        artisan_id=effective_artisan_id,
        raise_on_failure=True,
    )

    return ManualIngestionResponse(
        manual_id=result.manual_id,
        lesson_id=result.lesson_id,
        media_asset_id=result.media_asset_id,
        version_number=result.version_number,
        status=result.status,
        is_active=result.is_active,
        total_pages=result.total_pages,
        pages_with_text=result.pages_with_text,
        total_chunks=result.total_chunks,
        total_characters=result.total_characters,
        is_scanned_only=result.is_scanned_only,
        error=result.error,
        error_code=result.error_code,
    )


@router.get(
    "/{lesson_id}/manuals",
    response_model=list[ManualResponse],
    summary="List all manual versions for a lesson",
)
async def list_lesson_manuals(
    lesson_id: uuid.UUID,
    lesson_repo: Annotated[LessonRepository, Depends(get_lesson_repository)],
) -> list[ManualResponse]:
    """Retrieve all manual versions for a craft lesson ordered by version descending."""
    lesson = await lesson_repo.get_lesson(lesson_id)
    if lesson is None:
        raise NotFoundError(
            message=f"Lesson '{lesson_id}' not found.",
            code="LESSON_NOT_FOUND",
        )
    manuals = await lesson_repo.list_manuals_for_lesson(lesson_id)
    return [ManualResponse.model_validate(m) for m in manuals]


@router.get(
    "/{lesson_id}/manuals/active",
    response_model=ManualResponse,
    summary="Get currently active published manual for a lesson",
)
async def get_active_lesson_manual(
    lesson_id: uuid.UUID,
    lesson_repo: Annotated[LessonRepository, Depends(get_lesson_repository)],
) -> ManualResponse:
    """Retrieve the currently published active manual version for a lesson."""
    lesson = await lesson_repo.get_lesson(lesson_id)
    if lesson is None:
        raise NotFoundError(
            message=f"Lesson '{lesson_id}' not found.",
            code="LESSON_NOT_FOUND",
        )
    active = await lesson_repo.get_active_manual(lesson_id)
    if active is None:
        raise NotFoundError(
            message=f"No active published manual found for lesson '{lesson_id}'.",
            code="ACTIVE_MANUAL_NOT_FOUND",
        )
    return ManualResponse.model_validate(active)


@router.get(
    "/{lesson_id}/manuals/{manual_id}",
    response_model=ManualResponse,
    summary="Get specific manual version status and metrics",
)
async def get_lesson_manual(
    lesson_id: uuid.UUID,
    manual_id: uuid.UUID,
    lesson_repo: Annotated[LessonRepository, Depends(get_lesson_repository)],
) -> ManualResponse:
    """Retrieve details and processing status for a specific manual version."""
    manual = await lesson_repo.get_manual(manual_id)
    if manual is None or manual.lesson_id != lesson_id:
        raise NotFoundError(
            message=f"Manual '{manual_id}' not found for lesson '{lesson_id}'.",
            code="MANUAL_NOT_FOUND",
        )
    return ManualResponse.model_validate(manual)


@router.post(
    "",
    response_model=LessonDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new craft lesson in draft status",
)
async def create_lesson(
    payload: LessonCreateRequest,
    security_context: Annotated[
        SecurityContext, Depends(require_role(UserRole.ARTISAN, UserRole.ADMIN))
    ],
    lesson_repo: Annotated[LessonRepository, Depends(get_lesson_repository)],
    craft_repo: Annotated[CraftRepository, Depends(get_craft_repository)],
    evidence_repo: Annotated[EvidenceRepository, Depends(get_evidence_repository)],
) -> LessonDetailResponse:
    """Create a new craft lesson in DRAFT status authored by the authenticated artisan.

    Enforces:
    - Caller must have ARTISAN or ADMIN role.
    - Associated craft tradition must exist.
    - If video_media_id is provided, media asset must exist and belong to the artisan.
    - Auto-provisions artisan profile for authenticated contributors if needed.
    - Generates unique slug for clean URL referencing.
    """
    # 1. Resolve tradition
    tradition = await craft_repo.get_tradition(payload.tradition_id)
    if tradition is None:
        raise ValidationError(
            message=f"Craft tradition '{payload.tradition_id}' not found.",
            code="TRADITION_NOT_FOUND",
        )

    # 2. Resolve or provision artisan profile
    artisan_profile = await craft_repo.get_artisan_by_user_id(security_context.user_id)
    if artisan_profile is not None:
        effective_artisan_id = artisan_profile.id
        effective_artisan_name = artisan_profile.full_name
    else:
        username_part = (
            security_context.email.split("@")[0] if security_context.email else "Artisan"
        )
        new_profile = await craft_repo.create_artisan(
            tradition_id=payload.tradition_id,
            user_id=security_context.user_id,
            full_name=username_part,
            vernacular_name=None,
            workshop_name="Kaivinai Workshop",
            geographic_cluster=None,
            years_of_experience=5,
            biography="Authenticated Kaivinai community artisan",
        )
        effective_artisan_id = new_profile.id
        effective_artisan_name = new_profile.full_name

    # 3. Validate video source if provided
    if payload.video_media_id is not None:
        media = await evidence_repo.get_master_media(payload.video_media_id)
        if media is None:
            raise NotFoundError(
                message=f"Video media asset '{payload.video_media_id}' not found.",
                code="MEDIA_NOT_FOUND",
            )
        if security_context.role != UserRole.ADMIN and media.artisan_id != effective_artisan_id:
            raise AuthorizationError(
                message="Video media asset does not belong to the authenticated artisan.",
                code="UNAUTHORIZED_MEDIA_ASSET",
            )

    if payload.video_external_url:
        trimmed_url = payload.video_external_url.strip()
        if not (trimmed_url.startswith("http://") or trimmed_url.startswith("https://")):
            raise ValidationError(
                message="External video URL must start with http:// or https://.",
                code="INVALID_VIDEO_URL",
            )

    # 4. Generate URL slug
    clean_title = re.sub(r"[^a-z0-9]+", "-", payload.title.lower()).strip("-")
    short_suffix = uuid.uuid4().hex[:6]
    slug = f"{clean_title[:50]}-{short_suffix}" if clean_title else f"lesson-{short_suffix}"

    # 5. Create lesson in DRAFT status
    lesson = await lesson_repo.create_lesson(
        artisan_id=effective_artisan_id,
        tradition_id=payload.tradition_id,
        title=payload.title.strip(),
        slug=slug,
        description=payload.description.strip() if payload.description else None,
        difficulty_level=payload.difficulty_level,
        status=LessonStatus.DRAFT,
        video_media_id=payload.video_media_id,
        video_external_url=payload.video_external_url.strip()
        if payload.video_external_url
        else None,
    )

    return LessonDetailResponse(
        id=lesson.id,
        title=lesson.title,
        slug=lesson.slug,
        description=lesson.description,
        difficulty_level=lesson.difficulty_level,
        status=lesson.status,
        artisan_id=lesson.artisan_id,
        tradition_id=lesson.tradition_id,
        artisan_name=effective_artisan_name,
        tradition_name=tradition.name,
        video_media_id=lesson.video_media_id,
        video_external_url=lesson.video_external_url,
        active_manual=None,
        created_at=lesson.created_at,
        updated_at=lesson.updated_at,
    )


@router.get(
    "/mine",
    response_model=list[LessonSummaryResponse],
    summary="List all craft lessons authored by the authenticated artisan",
)
async def list_my_lessons(
    security_context: Annotated[
        SecurityContext, Depends(require_role(UserRole.ARTISAN, UserRole.ADMIN))
    ],
    lesson_repo: Annotated[LessonRepository, Depends(get_lesson_repository)],
    craft_repo: Annotated[CraftRepository, Depends(get_craft_repository)],
    limit: int = 50,
    offset: int = 0,
) -> list[LessonSummaryResponse]:
    """Retrieve all craft lessons authored by the caller (DRAFT, PUBLISHED, ARCHIVED)."""
    artisan_profile = await craft_repo.get_artisan_by_user_id(security_context.user_id)
    if artisan_profile is not None:
        effective_artisan_id = artisan_profile.id
    else:
        effective_artisan_id = security_context.user_id

    lessons = await lesson_repo.list_lessons_by_artisan(
        artisan_id=effective_artisan_id,
        limit=min(limit, 100),
        offset=offset,
    )

    results: list[LessonSummaryResponse] = []
    for lesson_item in lessons:
        active = await lesson_repo.get_active_manual(lesson_item.id)
        results.append(
            LessonSummaryResponse(
                id=lesson_item.id,
                title=lesson_item.title,
                slug=lesson_item.slug,
                description=lesson_item.description,
                difficulty_level=lesson_item.difficulty_level,
                status=lesson_item.status,
                artisan_id=lesson_item.artisan_id,
                tradition_id=lesson_item.tradition_id,
                has_active_manual=active is not None,
                created_at=lesson_item.created_at,
            )
        )
    return results


@router.get(
    "",
    response_model=list[LessonSummaryResponse],
    summary="List published craft lessons",
)
async def list_lessons(
    lesson_repo: Annotated[LessonRepository, Depends(get_lesson_repository)],
    limit: int = 50,
    offset: int = 0,
) -> list[LessonSummaryResponse]:
    """Retrieve published craft lessons with manual availability."""
    lessons = await lesson_repo.list_published_lessons(limit=min(limit, 100), offset=offset)
    results: list[LessonSummaryResponse] = []
    for lesson_item in lessons:
        active = await lesson_repo.get_active_manual(lesson_item.id)
        results.append(
            LessonSummaryResponse(
                id=lesson_item.id,
                title=lesson_item.title,
                slug=lesson_item.slug,
                description=lesson_item.description,
                difficulty_level=lesson_item.difficulty_level,
                status=lesson_item.status,
                artisan_id=lesson_item.artisan_id,
                tradition_id=lesson_item.tradition_id,
                has_active_manual=active is not None,
                created_at=lesson_item.created_at,
            )
        )
    return results


@router.get(
    "/{lesson_id}",
    response_model=LessonDetailResponse,
    summary="Retrieve lesson details and active manual summary",
)
async def get_lesson(
    lesson_id: uuid.UUID,
    lesson_repo: Annotated[LessonRepository, Depends(get_lesson_repository)],
    craft_repo: Annotated[CraftRepository, Depends(get_craft_repository)],
    security_context: Annotated[
        SecurityContext | None, Depends(get_optional_security_context)
    ] = None,
) -> LessonDetailResponse:
    """Retrieve full details of a craft lesson for student learning.

    Fails closed: if the lesson is in DRAFT or ARCHIVED status, only the author artisan
    or an ADMIN can view it. Learners and anonymous callers receive 404 LESSON_NOT_FOUND
    to prevent draft existence leakage.
    """
    lesson = await lesson_repo.get_lesson(lesson_id)
    if lesson is None:
        raise NotFoundError(
            message=f"Lesson '{lesson_id}' not found.",
            code="LESSON_NOT_FOUND",
        )

    if lesson.status != LessonStatus.PUBLISHED:
        can_view = False
        if security_context is not None:
            if security_context.role == UserRole.ADMIN:
                can_view = True
            elif security_context.role == UserRole.ARTISAN:
                artisan = await craft_repo.get_artisan_by_user_id(security_context.user_id)
                if artisan and artisan.id == lesson.artisan_id:
                    can_view = True
                elif security_context.user_id == lesson.artisan_id:
                    can_view = True
        if not can_view:
            raise NotFoundError(
                message=f"Lesson '{lesson_id}' not found.",
                code="LESSON_NOT_FOUND",
            )

    artisan = await craft_repo.get_artisan(lesson.artisan_id)
    artisan_name = artisan.full_name if artisan else None

    tradition = await craft_repo.get_tradition(lesson.tradition_id)
    tradition_name = tradition.name if tradition else None

    active_manual = await lesson_repo.get_active_manual(lesson_id)
    manual_resp = ManualResponse.model_validate(active_manual) if active_manual else None

    return LessonDetailResponse(
        id=lesson.id,
        title=lesson.title,
        slug=lesson.slug,
        description=lesson.description,
        difficulty_level=lesson.difficulty_level,
        status=lesson.status,
        artisan_id=lesson.artisan_id,
        tradition_id=lesson.tradition_id,
        artisan_name=artisan_name,
        tradition_name=tradition_name,
        video_media_id=lesson.video_media_id,
        video_external_url=lesson.video_external_url,
        active_manual=manual_resp,
        created_at=lesson.created_at,
        updated_at=lesson.updated_at,
    )


@router.post(
    "/{lesson_id}/publish",
    response_model=LessonDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Publish a craft lesson",
)
async def publish_lesson(
    lesson_id: uuid.UUID,
    security_context: Annotated[
        SecurityContext, Depends(require_role(UserRole.ARTISAN, UserRole.ADMIN))
    ],
    lesson_repo: Annotated[LessonRepository, Depends(get_lesson_repository)],
    craft_repo: Annotated[CraftRepository, Depends(get_craft_repository)],
) -> LessonDetailResponse:
    """Publish a draft craft lesson after validating authorization and publishing readiness.

    Enforces:
    - Author artisan ownership (or ADMIN override).
    - Presence of demonstration video (external URL or vault media) per domain invariants.
    - Transitions status from DRAFT to PUBLISHED.
    """
    lesson = await lesson_repo.get_lesson(lesson_id)
    if lesson is None:
        raise NotFoundError(
            message=f"Lesson '{lesson_id}' not found.",
            code="LESSON_NOT_FOUND",
        )

    artisan_profile = await craft_repo.get_artisan_by_user_id(security_context.user_id)
    effective_artisan_id = artisan_profile.id if artisan_profile else security_context.user_id

    if security_context.role != UserRole.ADMIN and lesson.artisan_id != effective_artisan_id:
        raise AuthorizationError(
            message="Authenticated artisan does not own this lesson.",
            code="UNAUTHORIZED_ARTISAN",
        )

    # 1. Validate video source (vault media or external link) per domain rule
    if lesson.video_media_id is None and not (
        lesson.video_external_url and lesson.video_external_url.strip()
    ):
        raise ValidationError(
            message="A lesson must provide a video_external_url or video_media_id before it can be published.",
            code="MISSING_VIDEO_SOURCE",
        )

    # 2. Validate active manual readiness (must exist, be active, published, and contain usable chunks)
    active_manual = await lesson_repo.get_active_manual(lesson_id)
    if active_manual is None:
        manuals = await lesson_repo.list_manuals_for_lesson(lesson_id)
        if manuals:
            latest = manuals[0]
            if latest.status == ManualStatus.PROCESSING:
                raise ValidationError(
                    message="Craft manual is still processing. Please wait for ingestion to complete before publishing.",
                    code="MANUAL_PROCESSING",
                )
            if latest.status == ManualStatus.FAILED:
                raise ValidationError(
                    message=f"Craft manual processing failed ({latest.processing_error or 'Unknown error'}). Please upload a valid craft manual before publishing.",
                    code="MANUAL_FAILED",
                )
        raise ValidationError(
            message="An instructional manual PDF must be uploaded and successfully processed before the lesson can be published.",
            code="MISSING_ACTIVE_MANUAL",
        )

    if active_manual.lesson_id != lesson_id:
        raise ValidationError(
            message="Active manual does not belong to this lesson.",
            code="MANUAL_LESSON_MISMATCH",
        )

    if active_manual.status != ManualStatus.PUBLISHED or not active_manual.is_active:
        raise ValidationError(
            message="Active craft manual is not in published status.",
            code="MANUAL_INVALID_STATUS",
        )

    if active_manual.is_scanned_only:
        raise ValidationError(
            message="Active craft manual contains only scanned images with no extractable text chunks. Text manuals are required for AI tutoring.",
            code="MANUAL_SCANNED_ONLY",
        )

    if active_manual.total_chunks <= 0 or active_manual.total_characters <= 0:
        raise ValidationError(
            message="Active craft manual contains no usable text chunks for AI tutoring.",
            code="MANUAL_NO_USABLE_CHUNKS",
        )

    persisted_chunks = await lesson_repo.list_chunks_for_manual(active_manual.id)
    if not persisted_chunks:
        raise ValidationError(
            message="Active craft manual has no persisted chunks in the database.",
            code="MANUAL_NO_USABLE_CHUNKS",
        )

    published = await lesson_repo.update_lesson_status(lesson_id, LessonStatus.PUBLISHED)
    if published is None:
        raise NotFoundError(
            message=f"Failed to publish lesson '{lesson_id}'.",
            code="LESSON_UPDATE_FAILED",
        )

    artisan = await craft_repo.get_artisan(published.artisan_id)
    artisan_name = artisan.full_name if artisan else None

    tradition = await craft_repo.get_tradition(published.tradition_id)
    tradition_name = tradition.name if tradition else None

    manual_resp = ManualResponse.model_validate(active_manual)

    return LessonDetailResponse(
        id=published.id,
        title=published.title,
        slug=published.slug,
        description=published.description,
        difficulty_level=published.difficulty_level,
        status=published.status,
        artisan_id=published.artisan_id,
        tradition_id=published.tradition_id,
        artisan_name=artisan_name,
        tradition_name=tradition_name,
        video_media_id=published.video_media_id,
        video_external_url=published.video_external_url,
        active_manual=manual_resp,
        created_at=published.created_at,
        updated_at=published.updated_at,
    )


@router.get(
    "/{lesson_id}/manuals/active/document",
    response_model=ManualDocumentResponse,
    summary="Get time-limited presigned viewing URL for the active manual PDF",
)
async def get_active_manual_document(
    lesson_id: uuid.UUID,
    lesson_repo: Annotated[LessonRepository, Depends(get_lesson_repository)],
    evidence_repo: Annotated[EvidenceRepository, Depends(get_evidence_repository)],
    craft_repo: Annotated[CraftRepository, Depends(get_craft_repository)],
    security_context: Annotated[
        SecurityContext | None, Depends(get_optional_security_context)
    ] = None,
) -> ManualDocumentResponse:
    """Resolve a secure, time-limited presigned URL to view the active published PDF manual.

    Respects private vault storage and signed-URL expiration without exposing internal storage keys.
    """
    lesson = await lesson_repo.get_lesson(lesson_id)
    if lesson is None:
        raise NotFoundError(
            message=f"Lesson '{lesson_id}' not found.",
            code="LESSON_NOT_FOUND",
        )

    if lesson.status != LessonStatus.PUBLISHED:
        can_view = False
        if security_context is not None:
            if security_context.role == UserRole.ADMIN:
                can_view = True
            elif security_context.role == UserRole.ARTISAN:
                artisan = await craft_repo.get_artisan_by_user_id(security_context.user_id)
                if artisan and artisan.id == lesson.artisan_id:
                    can_view = True
                elif security_context.user_id == lesson.artisan_id:
                    can_view = True
        if not can_view:
            raise NotFoundError(
                message=f"Lesson '{lesson_id}' not found.",
                code="LESSON_NOT_FOUND",
            )

    active = await lesson_repo.get_active_manual(lesson_id)
    if active is None:
        raise NotFoundError(
            message=f"No active published manual found for lesson '{lesson_id}'.",
            code="ACTIVE_MANUAL_NOT_FOUND",
        )

    media = await evidence_repo.get_master_media(active.media_asset_id)
    if media is None:
        raise NotFoundError(
            message=f"Master media asset '{active.media_asset_id}' not found for manual.",
            code="MEDIA_ASSET_NOT_FOUND",
        )

    document_url: str
    expires_in_seconds: int = 900
    try:
        storage = get_storage_adapter()
        presigned = storage.generate_presigned_get_url(
            key=media.s3_key,
            expires_in_seconds=expires_in_seconds,
        )
        document_url = presigned.url
        expires_in_seconds = presigned.expires_in_seconds
    except StorageNotConfiguredError as exc:
        raise StorageNotConfiguredError(
            message="Object storage is not configured; cannot generate a presigned URL for the active manual PDF.",
            code="STORAGE_NOT_CONFIGURED",
        ) from exc

    return ManualDocumentResponse(
        manual_id=active.id,
        lesson_id=lesson_id,
        version_number=active.version_number,
        total_pages=active.total_pages,
        filename=media.filename,
        document_url=document_url,
        expires_in_seconds=expires_in_seconds,
    )


class LessonQARequest(BaseModel):
    """Payload for student question answering over a lesson's published manual."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(
        ...,
        min_length=3,
        max_length=1000,
        description="Craft learning question strictly grounded in the instructional manual.",
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=10,
        description="Maximum number of manual chunks to retrieve as evidence.",
    )


class LessonQACitationResponse(BaseModel):
    """Structured page citation referencing an exact page of the active manual."""

    model_config = ConfigDict(frozen=True)

    citation_index: int
    page_number: int
    chunk_id: uuid.UUID
    snippet: str
    page_url: str


class LessonQAResponse(BaseModel):
    """Response returned for student Q&A over the lesson's published manual."""

    model_config = ConfigDict(frozen=True)

    lesson_id: uuid.UUID
    manual_id: uuid.UUID | None
    version_number: int | None
    answer: str
    citations: list[LessonQACitationResponse]
    is_abstained: bool
    abstention_category: str | None = None
    abstention_reason: str | None = None


@router.post(
    "/{lesson_id}/qa",
    response_model=LessonQAResponse,
    status_code=status.HTTP_200_OK,
    summary="Ask a question grounded in the lesson's published instructional manual",
)
async def ask_lesson_question(
    lesson_id: uuid.UUID,
    payload: LessonQARequest,
    security_context: Annotated[
        SecurityContext, Depends(require_role(UserRole.LEARNER, UserRole.ARTISAN, UserRole.ADMIN))
    ],
    lesson_qa_service: Annotated[LessonQAService, Depends(get_lesson_qa_service)],
) -> LessonQAResponse:
    """Answer student questions strictly bounded by the lesson's active published PDF manual.

    Enforces:
    - Learner role access to published lessons.
    - SQL-scoped vector retrieval against the active published manual.
    - Validated 1-based PDF page citations.
    - Fail-safe domain abstentions on evidentiary gaps.
    - Zero prompt injection vulnerability from manual text.
    """
    result: LessonQAResult = await lesson_qa_service.answer_question(
        lesson_id=lesson_id,
        question=payload.question,
        security_context=security_context,
        top_k=payload.top_k,
    )

    return LessonQAResponse(
        lesson_id=result.lesson_id,
        manual_id=result.manual_id,
        version_number=result.version_number,
        answer=result.answer,
        citations=[
            LessonQACitationResponse(
                citation_index=c.citation_index,
                page_number=c.page_number,
                chunk_id=c.chunk_id,
                snippet=c.snippet,
                page_url=c.page_url,
            )
            for c in result.citations
        ],
        is_abstained=result.is_abstained,
        abstention_category=result.abstention_category,
        abstention_reason=result.abstention_reason,
    )
