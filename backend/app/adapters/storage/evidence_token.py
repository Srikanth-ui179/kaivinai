"""Opaque Evidence Token generation and resolution subsystem.

Enforces critical architectural invariants:
1. Zero Storage Path Leakage: External clients never see raw S3 bucket names or internal storage keys.
2. Controlled Resolution: Opaque evidence_ref tokens resolve to short-lived presigned URLs strictly
   after evaluating caller security context and consent state via PolicyService.
3. Delivery Rights Attachment: Presigned URLs carry delivery restrictions (stream-only, no download).
"""

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.adapters.storage.base import StorageAdapter
from app.core.errors import AuthorizationError
from app.domain.claims import KnowledgeClaim
from app.domain.consent import ConsentDeed
from app.domain.evidence import Keyframe, MasterMediaAsset, MediaSegment
from app.domain.identity import SecurityContext
from app.services.policy_service import PolicyAction, PolicyService


class ResolvedEvidenceStream(BaseModel):
    """Secure resolved evidence payload returned to authorized callers."""

    model_config = ConfigDict(frozen=True)

    evidence_ref: str
    media_type: str
    presigned_url: str
    expires_in_seconds: int
    delivery_rights: dict[str, Any] = Field(
        default_factory=lambda: {
            "in_browser_stream_only": True,
            "download_allowed": False,
            "watermark_required": True,
        }
    )
    start_ms: int | None = None
    end_ms: int | None = None
    box_x: float | None = None
    box_y: float | None = None
    box_w: float | None = None
    box_h: float | None = None


def generate_evidence_token(prefix: str = "ev_ref") -> str:
    """Generate an opaque, non-guessable evidence reference token."""
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def resolve_evidence_stream(
    evidence_ref: str,
    master_media: MasterMediaAsset,
    context: SecurityContext,
    policy_service: PolicyService,
    consent: ConsentDeed | None,
    storage_adapter: StorageAdapter,
    claim: KnowledgeClaim | None = None,
    segment: MediaSegment | None = None,
    keyframe: Keyframe | None = None,
    expires_in_seconds: int = 300,
) -> ResolvedEvidenceStream:
    """Resolve an opaque evidence_ref to a secure time-limited presigned streaming URL.

    Enforces contextual authorization and consent verification:
    - Fails closed if caller is unauthorized to view the media.
    - Never leaks the raw storage key (e.g. s3://... or internal bucket path) in the return payload.
    """
    # 1. Authoritative Policy Evaluation
    decision = policy_service.evaluate_contextual_policy(
        context=context,
        action=PolicyAction.VIEW_MEDIA,
        claim=claim,
        consent=consent,
    )
    if not decision.allowed:
        raise AuthorizationError(
            message=decision.reason,
            code=decision.code,
            details=decision.details,
        )

    # 2. Select target storage key (keyframe image or master media)
    target_key = keyframe.s3_key if keyframe is not None else master_media.s3_key

    # 3. Generate secure time-limited presigned GET URL
    presigned_result = storage_adapter.generate_presigned_get_url(
        key=target_key,
        expires_in_seconds=expires_in_seconds,
    )

    # 4. Extract temporal and spatial bounding anchors
    start_ms = segment.start_ms if segment is not None else None
    end_ms = segment.end_ms if segment is not None else None

    box_x = keyframe.box_x if keyframe is not None else None
    box_y = keyframe.box_y if keyframe is not None else None
    box_w = keyframe.box_w if keyframe is not None else None
    box_h = keyframe.box_h if keyframe is not None else None

    return ResolvedEvidenceStream(
        evidence_ref=evidence_ref,
        media_type=master_media.media_type.value,
        presigned_url=presigned_result.url,
        expires_in_seconds=presigned_result.expires_in_seconds,
        start_ms=start_ms,
        end_ms=end_ms,
        box_x=box_x,
        box_y=box_y,
        box_w=box_w,
        box_h=box_h,
    )
