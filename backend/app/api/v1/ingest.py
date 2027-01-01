"""Media Ingestion API Routes (/v1/ingest/*).

Fulfills Phase 4 Section 12, Phase 10 Section 7, Phase 12 Security & Governance:
- POST /v1/ingest/init (and /v1/ingest/upload/init): Initiate media upload session.
- POST /v1/ingest/verify (and /v1/ingest/upload/verify): Verify S3 staging object & promote to vault.
- POST /v1/ingest/direct (and /v1/ingest/upload/direct): Direct bounded binary stream upload.
- GET /v1/ingest/assets/{asset_id}: Retrieve registered master media metadata.
- Idempotency Key header caching in Redis for 24 hours per Phase 10 Section 18.1.
- Strictly enforces opaque evidence reference isolation: zero storage keys leaked.
"""

import hashlib
import json
import logging
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

import redis.asyncio as aioredis
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel, ConfigDict, Field

from app.adapters.storage.base import StorageAdapter
from app.adapters.storage.evidence_token import (
    resolve_evidence_stream,
    verify_evidence_token,
)
from app.api.deps import (
    get_consent_repository,
    get_craft_repository,
    get_evidence_repository,
    get_ingestion_service,
    get_policy_service,
    get_redis,
    get_security_context,
    get_storage_adapter,
)
from app.core.errors import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from app.domain.base import utc_now
from app.domain.identity import SecurityContext, UserRole
from app.repositories.consent_repo import ConsentRepository
from app.repositories.craft_repo import CraftRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.services.ingestion_service import (
    MAX_UPLOAD_SIZE_BYTES,
    IngestionService,
    MediaAssetResponse,
    MediaUploadInitiateRequest,
    MediaUploadInitiateResponse,
    MediaUploadVerifyRequest,
)
from app.services.policy_service import PolicyService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ingest", tags=["ingest"])
media_router = APIRouter(prefix="/media", tags=["media"])

IDEMPOTENCY_TTL_SECONDS = 86400  # 24 hours per Phase 10 Section 18.1


async def _check_idempotency_cache(
    redis_client: aioredis.Redis,
    user_id: uuid.UUID,
    operation: str,
    idempotency_key: str | None,
    request_fingerprint: str,
    response: Response,
) -> dict[str, object] | None:
    """Retrieve cached idempotent response payload if present, verifying principal, operation, and payload match."""
    if not idempotency_key:
        return None
    try:
        cache_key = f"kaivinai:idempotency:{user_id}:{operation}:{idempotency_key}"
        cached = await redis_client.get(cache_key)
        if cached:
            parsed = json.loads(cached)
            cached_fingerprint = parsed.get("fingerprint")
            if cached_fingerprint and cached_fingerprint != request_fingerprint:
                raise ConflictError(
                    message="Idempotency key already in use with a different request payload.",
                    code="IDEMPOTENCY_CONFLICT",
                    details={
                        "idempotency_key": idempotency_key,
                        "operation": operation,
                    },
                )
            response.headers["X-Cache-Lookup"] = "HIT"
            result: dict[str, object] = parsed.get("data", parsed)
            return result
    except ConflictError:
        raise
    except Exception as exc:
        logger.warning("Redis idempotency cache lookup failed: %s", exc)
    response.headers["X-Cache-Lookup"] = "MISS"
    return None


async def _cache_idempotency_result(
    redis_client: aioredis.Redis,
    user_id: uuid.UUID,
    operation: str,
    idempotency_key: str | None,
    request_fingerprint: str,
    data: dict[str, object],
) -> None:
    """Cache successful idempotent response in Redis for 24 hours bound to principal and request fingerprint."""
    if not idempotency_key:
        return
    try:
        cache_key = f"kaivinai:idempotency:{user_id}:{operation}:{idempotency_key}"
        entry = {
            "fingerprint": request_fingerprint,
            "data": data,
        }
        await redis_client.setex(
            cache_key,
            IDEMPOTENCY_TTL_SECONDS,
            json.dumps(entry, default=str),
        )
    except Exception as exc:
        logger.warning("Redis idempotency cache write failed: %s", exc)


@router.post(
    "/init",
    response_model=MediaUploadInitiateResponse,
    status_code=status.HTTP_200_OK,
    summary="Initiate media upload session and obtain presigned S3 PUT URL",
)
@router.post(
    "/upload/init",
    response_model=MediaUploadInitiateResponse,
    status_code=status.HTTP_200_OK,
    include_in_schema=False,
)
async def initiate_media_upload(
    payload: MediaUploadInitiateRequest,
    security_context: Annotated[SecurityContext, Depends(get_security_context)],
    ingestion_service: Annotated[IngestionService, Depends(get_ingestion_service)],
    redis_client: Annotated[aioredis.Redis, Depends(get_redis)],
    response: Response,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> MediaUploadInitiateResponse:
    """Initiate media upload session.

    Enforces contextual authorization, validates craft tradition, and checks
    natural content deduplication based on (sha256_checksum + artisan_id).
    """
    request_fingerprint = hashlib.sha256(
        f"{payload.artisan_id}:{payload.tradition_id}:{payload.sha256_checksum}:{payload.file_size_bytes}:{payload.filename}:{payload.mime_type}:{payload.consent_deed_id}".encode()
    ).hexdigest()
    cached = await _check_idempotency_cache(
        redis_client,
        security_context.user_id,
        "init",
        idempotency_key,
        request_fingerprint,
        response,
    )
    if cached:
        return MediaUploadInitiateResponse.model_validate(cached)

    result = await ingestion_service.initiate_upload(
        request=payload,
        context=security_context,
    )
    await _cache_idempotency_result(
        redis_client,
        security_context.user_id,
        "init",
        idempotency_key,
        request_fingerprint,
        result.model_dump(),
    )
    return result


@router.post(
    "/verify",
    response_model=MediaAssetResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Verify whole-file SHA-256 and promote uploaded media to immutable vault",
)
@router.post(
    "/upload/verify",
    response_model=MediaAssetResponse,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
async def verify_media_upload(
    payload: MediaUploadVerifyRequest,
    security_context: Annotated[SecurityContext, Depends(get_security_context)],
    ingestion_service: Annotated[IngestionService, Depends(get_ingestion_service)],
    redis_client: Annotated[aioredis.Redis, Depends(get_redis)],
    response: Response,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> MediaAssetResponse:
    """Verify staged media object and atomically promote to immutable master vault.

    Verifies whole-file SHA-256 checksum, ensures master-vault immutability,
    purges temporary staging object, and registers MasterMediaAsset.
    """
    request_fingerprint = hashlib.sha256(
        f"{payload.upload_id}:{payload.sha256_checksum}:{payload.artisan_id}:{payload.tradition_id}".encode()
    ).hexdigest()
    cached = await _check_idempotency_cache(
        redis_client,
        security_context.user_id,
        "verify",
        idempotency_key,
        request_fingerprint,
        response,
    )
    if cached:
        return MediaAssetResponse.model_validate(cached)

    result = await ingestion_service.verify_and_complete_upload(
        request=payload,
        context=security_context,
    )
    await _cache_idempotency_result(
        redis_client,
        security_context.user_id,
        "verify",
        idempotency_key,
        request_fingerprint,
        result.model_dump(),
    )
    return result


@router.post(
    "/direct",
    response_model=MediaAssetResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Direct bounded binary media upload through staging to vault",
)
@router.post(
    "/upload/direct",
    response_model=MediaAssetResponse,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
async def direct_media_upload(
    tradition_id: Annotated[uuid.UUID, Form(description="Associated craft tradition ID")],
    file: Annotated[UploadFile, File(description="Media file stream")],
    security_context: Annotated[SecurityContext, Depends(get_security_context)],
    ingestion_service: Annotated[IngestionService, Depends(get_ingestion_service)],
    craft_repo: Annotated[CraftRepository, Depends(get_craft_repository)],
    consent_repo: Annotated[ConsentRepository, Depends(get_consent_repository)],
    redis_client: Annotated[aioredis.Redis, Depends(get_redis)],
    response: Response,
    artisan_id: Annotated[
        uuid.UUID | None,
        Form(description="Optional contributing artisan ID"),
    ] = None,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    sha256_checksum: Annotated[
        str | None,
        Form(description="Optional client-computed whole-file SHA-256 checksum"),
    ] = None,
    consent_deed_id: Annotated[
        uuid.UUID | None,
        Form(description="Optional associated consent deed ID"),
    ] = None,
) -> MediaAssetResponse:
    """Upload media binary directly into staging and promote to immutable master vault."""
    # If artisan_id is omitted by caller, auto-resolve existing profile or allow only privileged roles to provision
    target_artisan_id = artisan_id
    if target_artisan_id is None:
        artisan_profile = await craft_repo.get_artisan_by_user_id(security_context.user_id)
        if artisan_profile is not None:
            target_artisan_id = artisan_profile.id
        elif security_context.role in (UserRole.ARTISAN, UserRole.CURATOR, UserRole.ADMIN):
            user_name = (
                security_context.email.split("@")[0].replace(".", " ").title()
                if security_context.email
                else "Contributor"
            )
            artisan_profile = await craft_repo.create_artisan(
                tradition_id=tradition_id,
                full_name=user_name,
                user_id=security_context.user_id,
                biography="Authenticated Kaivinai community contributor",
            )
            target_artisan_id = artisan_profile.id
        else:
            raise AuthorizationError(
                message="An artisan profile is required to upload media.",
                code="ARTISAN_PROFILE_REQUIRED",
            )

    # Consent deed resolution: require explicit or existing active unrevoked deed (never auto-create)
    if consent_deed_id is None:
        active_deeds = await consent_repo.list_active_deeds_for_artisan(target_artisan_id)
        unrevoked_deeds = [
            d for d in active_deeds if not d.is_revoked and d.revoked_at is None
        ]
        if not unrevoked_deeds:
            raise AuthorizationError(
                message=(
                    f"Artisan '{target_artisan_id}' has no valid, unrevoked consent deed on file. "
                    "A valid consent deed is required before media upload."
                ),
                code="CONSENT_DEED_REQUIRED",
            )
        consent_deed_id = unrevoked_deeds[0].id
    else:
        deed = await consent_repo.get_deed(consent_deed_id)
        if deed is None:
            raise NotFoundError(
                message=f"Consent deed '{consent_deed_id}' not found.",
                code="CONSENT_DEED_NOT_FOUND",
            )
        if deed.artisan_id != target_artisan_id:
            raise AuthorizationError(
                message="Supplied consent deed does not belong to the contributing artisan.",
                code="UNAUTHORIZED_CONSENT_DEED",
            )
        if deed.is_revoked or deed.revoked_at is not None:
            raise AuthorizationError(
                message="Supplied consent deed has been revoked.",
                code="CONSENT_REVOKED",
            )

    # Read bounded streaming chunks to avoid memory exhaustion from unbounded streams
    chunks: list[bytes] = []
    total_bytes = 0
    chunk_size = 1024 * 1024  # 1 MB chunks
    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > MAX_UPLOAD_SIZE_BYTES:
            raise ValidationError(
                message=f"Uploaded media exceeds maximum permitted size of 50 MB ({MAX_UPLOAD_SIZE_BYTES} bytes).",
                code="FILE_TOO_LARGE",
            )
        chunks.append(chunk)

    if total_bytes == 0:
        raise ValidationError(
            message="Uploaded media object is empty (0 bytes).",
            code="EMPTY_MEDIA_OBJECT",
        )

    content = b"".join(chunks)
    filename = file.filename or "upload.bin"
    mime_type = file.content_type or "application/octet-stream"
    computed_sha = hashlib.sha256(content).hexdigest()

    request_fingerprint = hashlib.sha256(
        f"{target_artisan_id}:{tradition_id}:{filename}:{mime_type}:{len(content)}:{sha256_checksum or computed_sha}:{consent_deed_id}".encode()
    ).hexdigest()

    cached = await _check_idempotency_cache(
        redis_client,
        security_context.user_id,
        "direct",
        idempotency_key,
        request_fingerprint,
        response,
    )
    if cached:
        return MediaAssetResponse.model_validate(cached)

    result = await ingestion_service.direct_upload(
        artisan_id=target_artisan_id,
        tradition_id=tradition_id,
        filename=filename,
        mime_type=mime_type,
        content=content,
        context=security_context,
        sha256_checksum=sha256_checksum,
        consent_deed_id=consent_deed_id,
    )
    await _cache_idempotency_result(
        redis_client,
        security_context.user_id,
        "direct",
        idempotency_key,
        request_fingerprint,
        result.model_dump(),
    )
    return result


@router.get(
    "/assets/{asset_id}",
    response_model=MediaAssetResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve registered master media asset metadata",
)
async def get_media_asset(
    asset_id: uuid.UUID,
    security_context: Annotated[SecurityContext, Depends(get_security_context)],
    ingestion_service: Annotated[IngestionService, Depends(get_ingestion_service)],
) -> MediaAssetResponse:
    """Fetch master media metadata enforcing contextual authorization and IDOR prevention."""
    return await ingestion_service.get_media_asset(
        asset_id=asset_id,
        context=security_context,
    )


# =============================================================================
# Asynchronous Ingestion Pipeline Dispatch (Phase 10 Section 8 & 26.3)
# =============================================================================


class IngestionRequest(BaseModel):
    """Payload to dispatch asynchronous ingestion pipeline for a master media asset."""

    model_config = ConfigDict(extra="forbid")

    media_asset_id: uuid.UUID = Field(..., description="Master media asset identity")
    pipeline_version: str = Field(
        default="pipe_v2.0", description="Target ingestion pipeline version"
    )
    priority: Literal["NORMAL", "HIGH"] = Field(
        default="NORMAL", description="Task execution priority"
    )
    focus_craft_category: str | None = Field(
        default=None, description="Optional focus craft category"
    )


class IngestionJobResponse(BaseModel):
    """Asynchronous ingestion dispatch response matching Phase 10 Section 26.3."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    ingestion_run_id: str
    media_asset_id: uuid.UUID
    status: Literal["ENQUEUED", "PROCESSING", "COMPLETED", "FAILED"]
    created_at: datetime


class EvidenceResolutionRequest(BaseModel):
    """Payload to resolve an opaque evidence_ref token to a secure stream URL."""

    model_config = ConfigDict(extra="forbid")

    evidence_ref: str = Field(..., min_length=1, description="Opaque evidence reference token")
    requested_quality: str | None = Field(default=None, description="Optional quality tier")


class EvidenceStreamResponse(BaseModel):
    """Resolved secure evidence stream payload matching Phase 10 Section 7.2."""

    model_config = ConfigDict(extra="forbid")

    evidence_ref: str
    media_type: str
    presigned_url: str
    expires_in_seconds: int
    delivery_rights: dict[str, Any]
    start_ms: int | None = None
    end_ms: int | None = None
    box_x: float | None = None
    box_y: float | None = None
    box_w: float | None = None
    box_h: float | None = None


@router.post(
    "/dispatch",
    response_model=IngestionJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Dispatch asynchronous media ingestion pipeline",
)
async def dispatch_ingestion(
    request: IngestionRequest,
    security_context: Annotated[SecurityContext, Depends(get_security_context)],
    evidence_repo: Annotated[EvidenceRepository, Depends(get_evidence_repository)],
    consent_repo: Annotated[ConsentRepository, Depends(get_consent_repository)],
    craft_repo: Annotated[CraftRepository, Depends(get_craft_repository)],
    redis_client: Annotated[aioredis.Redis, Depends(get_redis)],
    ingestion_service: Annotated[IngestionService, Depends(get_ingestion_service)],
) -> IngestionJobResponse:
    """Enqueue asynchronous media ingestion task enforcing consent and artisan ownership."""
    # 1. Media asset existence check
    media_asset = await evidence_repo.get_master_media(request.media_asset_id)
    if media_asset is None:
        raise NotFoundError(
            message=f"Media asset '{request.media_asset_id}' not found.",
            code="MEDIA_ASSET_NOT_FOUND",
        )

    # 2. Ownership check: verify asset belongs to the caller's artisan profile or user
    caller_profile = await craft_repo.get_artisan_by_user_id(security_context.user_id)
    caller_artisan_id = caller_profile.id if caller_profile else security_context.user_id

    if (
        security_context.role != UserRole.ADMIN
        and media_asset.artisan_id != caller_artisan_id
        and media_asset.artisan_id != security_context.user_id
    ):
        raise AuthorizationError(
            message="Contributors may only dispatch ingestion pipelines for their own media assets.",
            code="MEDIA_OWNERSHIP_VIOLATION",
        )

    # 4. Consent and AI extraction usage rights check (ALLOW_AI_EXTRACTION)
    media_deeds = await consent_repo.list_deeds_for_media(media_asset.id)
    active_deed = next((d for d in media_deeds if not d.is_revoked), None)
    if active_deed is None:
        artisan_deeds = await consent_repo.list_active_deeds_for_artisan(media_asset.artisan_id)
        active_deed = artisan_deeds[0] if artisan_deeds else None

    if active_deed is None or not active_deed.allows_ai_processing:
        raise AuthorizationError(
            message="Media asset does not permit AI extraction: valid consent deed allowing AI processing is required.",
            code="CONSENT_USAGE_RESTRICTION",
        )

    # 5. Semantic idempotency: check if identical dispatch was already submitted
    idempotency_cache_key = f"ingest:dispatch:{request.media_asset_id}:{request.pipeline_version}"
    try:
        cached_job_data = await redis_client.get(idempotency_cache_key)
        if cached_job_data:
            return IngestionJobResponse.model_validate(json.loads(cached_job_data))
    except Exception as exc:
        logger.debug("Idempotency lookup failed for dispatch: %s", exc)

    # 6. Generate IDs and dispatch
    job_id = f"job_{uuid.uuid4()}"
    ingestion_run_id = f"run_{uuid.uuid4()}"
    created_at = utc_now()

    # Best-effort task dispatch via Celery
    try:
        ingestion_service._dispatch_media_ingestion_task(media_asset)
    except Exception as exc:
        logger.debug("Celery worker dispatch notification: %s", exc)

    job_response = IngestionJobResponse(
        job_id=job_id,
        ingestion_run_id=ingestion_run_id,
        media_asset_id=request.media_asset_id,
        status="ENQUEUED",
        created_at=created_at,
    )

    # Cache job in Redis for GET /v1/jobs/{job_id} and for idempotency
    try:
        async_job_payload = {
            "job_id": job_id,
            "job_type": "MEDIA_INGESTION",
            "status": "IN_PROGRESS",
            "created_at": created_at.isoformat(),
            "started_at": created_at.isoformat(),
            "completed_at": None,
            "progress": {
                "current_stage": "SIGNAL_DECOMPOSITION",
                "completed_units": 0,
                "total_units": 4,
                "stage_message": f"Ingestion pipeline {request.pipeline_version} enqueued",
            },
            "result_reference": None,
            "error_detail": None,
            "correlation_id": f"corr_{uuid.uuid4().hex[:12]}",
        }
        await redis_client.setex(
            f"job:{job_id}", IDEMPOTENCY_TTL_SECONDS, json.dumps(async_job_payload)
        )
        await redis_client.setex(
            idempotency_cache_key,
            IDEMPOTENCY_TTL_SECONDS,
            json.dumps(job_response.model_dump(mode="json")),
        )
    except Exception as exc:
        logger.debug("Failed to cache dispatch in Redis: %s", exc)

    return job_response


async def _resolve_evidence_stream_internal(
    request: EvidenceResolutionRequest,
    security_context: SecurityContext,
    evidence_repo: EvidenceRepository,
    consent_repo: ConsentRepository,
    policy_service: PolicyService,
    storage_adapter: StorageAdapter,
) -> EvidenceStreamResponse:
    """Core evidence resolution logic enforcing token integrity, policy, and non-leakage."""
    token_payload = verify_evidence_token(request.evidence_ref)
    master_media = await evidence_repo.get_master_media(token_payload.master_media_id)
    if master_media is None:
        raise NotFoundError(
            message=f"Master media asset '{token_payload.master_media_id}' not found.",
            code="MEDIA_ASSET_NOT_FOUND",
        )

    # Active consent lookup
    media_deeds = await consent_repo.list_deeds_for_media(master_media.id)
    active_deed = next((d for d in media_deeds if not d.is_revoked), None)
    if active_deed is None:
        artisan_deeds = await consent_repo.list_active_deeds_for_artisan(master_media.artisan_id)
        active_deed = artisan_deeds[0] if artisan_deeds else None

    # Fetch segment or keyframe if bound in token
    segment = None
    if token_payload.media_segment_id:
        segment = await evidence_repo.get_segment(token_payload.media_segment_id)

    keyframe = None
    if token_payload.keyframe_id:
        keyframe = await evidence_repo.get_keyframe(token_payload.keyframe_id)

    resolved = resolve_evidence_stream(
        evidence_ref=request.evidence_ref,
        master_media=master_media,
        context=security_context,
        policy_service=policy_service,
        consent=active_deed,
        storage_adapter=storage_adapter,
        segment=segment,
        keyframe=keyframe,
    )

    return EvidenceStreamResponse(
        evidence_ref=resolved.evidence_ref,
        media_type=resolved.media_type,
        presigned_url=resolved.presigned_url,
        expires_in_seconds=resolved.expires_in_seconds,
        delivery_rights=resolved.delivery_rights,
        start_ms=resolved.start_ms,
        end_ms=resolved.end_ms,
        box_x=resolved.box_x,
        box_y=resolved.box_y,
        box_w=resolved.box_w,
        box_h=resolved.box_h,
    )


@media_router.post(
    "/evidence/resolve",
    response_model=EvidenceStreamResponse,
    status_code=status.HTTP_200_OK,
    summary="Resolve opaque evidence reference to secure streaming URL",
)
async def resolve_evidence_media(
    request: EvidenceResolutionRequest,
    security_context: Annotated[SecurityContext, Depends(get_security_context)],
    evidence_repo: Annotated[EvidenceRepository, Depends(get_evidence_repository)],
    consent_repo: Annotated[ConsentRepository, Depends(get_consent_repository)],
    policy_service: Annotated[PolicyService, Depends(get_policy_service)],
    storage_adapter: Annotated[StorageAdapter, Depends(get_storage_adapter)],
) -> EvidenceStreamResponse:
    """Canonical Phase 10 Section 7.2 & 16.2 endpoint: POST /v1/media/evidence/resolve."""
    return await _resolve_evidence_stream_internal(
        request=request,
        security_context=security_context,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        policy_service=policy_service,
        storage_adapter=storage_adapter,
    )
