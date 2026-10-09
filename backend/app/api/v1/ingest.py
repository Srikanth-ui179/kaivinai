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
from typing import Annotated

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

from app.api.deps import (
    get_ingestion_service,
    get_redis,
    get_security_context,
)
from app.core.errors import ConflictError, ValidationError
from app.domain.identity import SecurityContext
from app.services.ingestion_service import (
    MAX_UPLOAD_SIZE_BYTES,
    IngestionService,
    MediaAssetResponse,
    MediaUploadInitiateRequest,
    MediaUploadInitiateResponse,
    MediaUploadVerifyRequest,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ingest", tags=["ingest"])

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
    artisan_id: Annotated[uuid.UUID, Form(description="Contributing artisan ID")],
    tradition_id: Annotated[uuid.UUID, Form(description="Associated craft tradition ID")],
    file: Annotated[UploadFile, File(description="Media file stream")],
    security_context: Annotated[SecurityContext, Depends(get_security_context)],
    ingestion_service: Annotated[IngestionService, Depends(get_ingestion_service)],
    redis_client: Annotated[aioredis.Redis, Depends(get_redis)],
    response: Response,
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
                message=f"Uploaded media exceeds maximum permitted size of {MAX_UPLOAD_SIZE_BYTES} bytes.",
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
        f"{artisan_id}:{tradition_id}:{filename}:{mime_type}:{len(content)}:{sha256_checksum or computed_sha}:{consent_deed_id}".encode()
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
        artisan_id=artisan_id,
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
