"""Opaque Evidence Token generation and resolution subsystem.

Enforces critical architectural invariants:
1. Zero Storage Path Leakage: External clients never see raw S3 bucket names or internal storage keys.
2. Controlled Resolution: Opaque evidence_ref tokens resolve to short-lived presigned URLs strictly
   after evaluating caller security context and consent state via PolicyService.
3. Delivery Rights Attachment: Presigned URLs carry delivery restrictions (stream-only, no download).
"""

import base64
import hashlib
import hmac
import json
import time
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.adapters.storage.base import StorageAdapter
from app.core.config import get_settings
from app.core.errors import AuthorizationError
from app.domain.claims import KnowledgeClaim
from app.domain.consent import ConsentDeed
from app.domain.evidence import Keyframe, MasterMediaAsset, MediaSegment
from app.domain.identity import SecurityContext
from app.services.policy_service import PolicyAction, PolicyService


class EvidenceTokenPayload(BaseModel):
    """Cryptographically bound, tamper-proof payload inside an opaque evidence_ref."""

    model_config = ConfigDict(frozen=True)

    master_media_id: uuid.UUID
    claim_id: uuid.UUID | None = None
    media_segment_id: uuid.UUID | None = None
    keyframe_id: uuid.UUID | None = None
    exp: int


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


def _get_signing_secret(secret_key: str | None = None) -> bytes:
    if secret_key:
        return secret_key.encode("utf-8")
    settings = get_settings()
    return settings.SECRET_KEY.encode("utf-8")


def generate_evidence_token(
    master_media_id: uuid.UUID,
    claim_id: uuid.UUID | None = None,
    media_segment_id: uuid.UUID | None = None,
    keyframe_id: uuid.UUID | None = None,
    ttl_seconds: int = 86400,
    secret_key: str | None = None,
) -> str:
    """Generate an opaque, tamper-proof, resource-bound evidence reference token."""
    exp = int(time.time() + ttl_seconds)
    payload_dict = {
        "mid": str(master_media_id),
        "cid": str(claim_id) if claim_id else None,
        "seg": str(media_segment_id) if media_segment_id else None,
        "kfr": str(keyframe_id) if keyframe_id else None,
        "exp": exp,
        "nonce": uuid.uuid4().hex[:16],
    }
    raw_json = json.dumps(payload_dict, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(raw_json).decode("ascii").rstrip("=")

    secret = _get_signing_secret(secret_key)
    sig = hmac.new(secret, payload_b64.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")

    return f"ev_{payload_b64}.{sig_b64}"


def verify_evidence_token(
    token: str,
    secret_key: str | None = None,
) -> EvidenceTokenPayload:
    """Verify cryptographic integrity, bound resources, and expiration of evidence_ref."""
    if not token.startswith("ev_") or "." not in token:
        raise AuthorizationError(
            message="Malformed or invalid evidence reference token structure.",
            code="INVALID_EVIDENCE_TOKEN",
            details={"token_prefix_valid": token.startswith("ev_")},
        )

    parts = token[3:].split(".", 1)
    if len(parts) != 2:
        raise AuthorizationError(
            message="Malformed evidence reference token envelope.",
            code="INVALID_EVIDENCE_TOKEN",
        )

    payload_b64, sig_b64 = parts[0], parts[1]

    # Verify HMAC-SHA256 signature
    secret = _get_signing_secret(secret_key)
    expected_sig = hmac.new(secret, payload_b64.encode("ascii"), hashlib.sha256).digest()
    expected_sig_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")

    if not hmac.compare_digest(sig_b64, expected_sig_b64):
        raise AuthorizationError(
            message="Evidence reference token signature verification failed (tampered or forged).",
            code="INVALID_EVIDENCE_TOKEN",
        )

    # Decode payload
    padding = "=" * (-len(payload_b64) % 4)
    try:
        raw_json = base64.urlsafe_b64decode((payload_b64 + padding).encode("ascii"))
        data = json.loads(raw_json.decode("utf-8"))
    except Exception as exc:
        raise AuthorizationError(
            message="Failed to decode evidence reference token payload.",
            code="INVALID_EVIDENCE_TOKEN",
            details={"error": str(exc)},
        ) from exc

    exp = int(data.get("exp", 0))
    if time.time() > exp:
        raise AuthorizationError(
            message="Evidence reference token has expired.",
            code="EVIDENCE_TOKEN_EXPIRED",
            details={"expired_at": exp},
        )

    try:
        mid = uuid.UUID(data["mid"])
        cid = uuid.UUID(data["cid"]) if data.get("cid") else None
        seg = uuid.UUID(data["seg"]) if data.get("seg") else None
        kfr = uuid.UUID(data["kfr"]) if data.get("kfr") else None
    except (KeyError, ValueError) as exc:
        raise AuthorizationError(
            message="Evidence reference token payload contains invalid resource identifiers.",
            code="INVALID_EVIDENCE_TOKEN",
            details={"error": str(exc)},
        ) from exc

    return EvidenceTokenPayload(
        master_media_id=mid,
        claim_id=cid,
        media_segment_id=seg,
        keyframe_id=kfr,
        exp=exp,
    )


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
    secret_key: str | None = None,
) -> ResolvedEvidenceStream:
    """Resolve an opaque evidence_ref to a secure time-limited presigned streaming URL.

    Enforces contextual authorization, cryptographic token integrity, and resource binding:
    - Verifies token signature, expiry, and binding to master_media, claim, segment, keyframe.
    - Evaluates contextual policy via PolicyService (fails closed if caller is unauthorized).
    - Never leaks the raw storage key (e.g. s3://... or internal bucket path) in the return payload.
    """
    # 1. Cryptographic token integrity and resource-binding verification
    token_payload = verify_evidence_token(evidence_ref, secret_key=secret_key)
    if token_payload.master_media_id != master_media.id:
        raise AuthorizationError(
            message="Evidence reference token is not bound to the requested master media asset.",
            code="EVIDENCE_RESOURCE_MISMATCH",
            details={
                "token_master_media_id": str(token_payload.master_media_id),
                "requested_master_media_id": str(master_media.id),
            },
        )

    if (
        claim is not None
        and token_payload.claim_id is not None
        and token_payload.claim_id != claim.id
    ):
        raise AuthorizationError(
            message="Evidence reference token is not bound to the specified knowledge claim.",
            code="EVIDENCE_RESOURCE_MISMATCH",
            details={
                "token_claim_id": str(token_payload.claim_id),
                "requested_claim_id": str(claim.id),
            },
        )

    if (
        keyframe is not None
        and token_payload.keyframe_id is not None
        and token_payload.keyframe_id != keyframe.id
    ):
        raise AuthorizationError(
            message="Evidence reference token is not bound to the specified keyframe.",
            code="EVIDENCE_RESOURCE_MISMATCH",
            details={
                "token_keyframe_id": str(token_payload.keyframe_id),
                "requested_keyframe_id": str(keyframe.id),
            },
        )

    if (
        segment is not None
        and token_payload.media_segment_id is not None
        and token_payload.media_segment_id != segment.id
    ):
        raise AuthorizationError(
            message="Evidence reference token is not bound to the specified media segment.",
            code="EVIDENCE_RESOURCE_MISMATCH",
            details={
                "token_segment_id": str(token_payload.media_segment_id),
                "requested_segment_id": str(segment.id),
            },
        )

    # 2. Authoritative Policy Evaluation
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

    # 3. Select target storage key (keyframe image or master media)
    target_key = keyframe.s3_key if keyframe is not None else master_media.s3_key

    # 4. Generate secure time-limited presigned GET URL
    presigned_result = storage_adapter.generate_presigned_get_url(
        key=target_key,
        expires_in_seconds=expires_in_seconds,
    )

    # 5. Extract temporal and spatial bounding anchors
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
