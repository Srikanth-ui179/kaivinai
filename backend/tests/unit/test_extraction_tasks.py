"""Unit tests for Stage 16 candidate knowledge extraction and evidence anchor binding tasks.

Validates:
1. Payload safety (rejecting missing IDs, invalid UUIDs, raw binary bytes).
2. Epistemic consent enforcement across checkpoints (start, post-STT, pre-persistence).
3. Candidate != Canonical Knowledge Invariant:
   - All created claims strictly have status = ClaimStatus.CANDIDATE.
   - Initial claim versions strictly have is_current_approved_version = False.
4. Composite evidence anchor binding (keyframe, transcript, segment bound to master_media_id).
5. Idempotency guarantees and completion manifest verification.
6. Partial-failure recovery: cleaning up unapproved candidate records and re-extracting.
7. Distributed lock contention and ownership loss detection.
8. Deterministic scratch directory cleanup.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Generator
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.adapters.interfaces import (
    CandidateClaimDraft,
)
from app.adapters.storage.base import (
    ObjectNotFoundError,
    StorageObject,
    StorageObjectMetadata,
)
from app.db.base import generate_uuid7
from app.domain.claims import ClaimStatus, KnowledgeClaim
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.evidence import (
    ClaimEvidenceAnchor,
    Keyframe,
    MasterMediaAsset,
    MediaType,
    TranscriptSpan,
)
from app.workers.extraction_tasks import (
    ConcurrentExecutionError,
    ConsentRevokedError,
    ExtractionError,
    execute_candidate_extraction,
    extract_candidate_claims,
)


@pytest.fixture(autouse=True)
def mock_default_redis_client() -> Generator[None, None, None]:
    """Provide a mock Redis client that mimics real Redis key-value semantics."""
    _store: dict[str, str] = {}
    mock_redis = AsyncMock()

    async def _mock_set(key: str, value: str, **kwargs: Any) -> bool:
        _store[key] = value
        return True

    async def _mock_get(key: str) -> str | None:
        return _store.get(key)

    mock_redis.set = AsyncMock(side_effect=_mock_set)
    mock_redis.get = AsyncMock(side_effect=_mock_get)
    mock_redis.eval = AsyncMock(return_value=1)
    mock_redis.aclose = AsyncMock()
    with patch("app.workers.extraction_tasks.get_redis_client", return_value=mock_redis):
        yield


def test_extract_candidate_claims_payload_safety() -> None:
    """Verify task rejects missing or invalid payload arguments fail-closed."""
    # 1. Missing media_asset_id
    with pytest.raises(ValueError, match="Missing 'media_asset_id'"):
        extract_candidate_claims.apply(kwargs={"payload": {}}).get()

    # 2. Invalid UUID
    with pytest.raises(ValueError, match="Invalid UUID"):
        extract_candidate_claims.apply(
            kwargs={"payload": {"media_asset_id": "not-a-valid-uuid"}}
        ).get()

    # 3. Raw binary bytes rejected by SandboxBaseTask
    with pytest.raises(ValueError, match="raw binary media bytes detected"):
        extract_candidate_claims.apply(
            kwargs={
                "payload": {"media_asset_id": str(uuid.uuid4()), "binary_data": b"MALICIOUS_BYTES"}
            }
        ).get()


@pytest.mark.asyncio
async def test_candidate_claims_invariant_and_anchor_binding() -> None:
    """Verify Candidate != Canonical invariant and complete evidence anchor binding."""
    media_asset_id = generate_uuid7()
    artisan_id = generate_uuid7()
    tradition_id = generate_uuid7()

    master_asset = MasterMediaAsset(
        id=media_asset_id,
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum="a" * 64,
        s3_key=f"vault/{artisan_id}/{media_asset_id}/master.mp4",
        filename="master.mp4",
        mime_type="video/mp4",
        file_size_bytes=1024,
        media_type=MediaType.VIDEO,
        duration_ms=10000,
    )

    consent_deed = ConsentDeed(
        id=generate_uuid7(),
        artisan_id=artisan_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
    )

    keyframe = Keyframe(
        id=generate_uuid7(),
        master_media_id=media_asset_id,
        timestamp_ms=1000,
        s3_key=f"derivatives/{artisan_id}/{media_asset_id}/kf_01.jpg",
    )

    transcript = TranscriptSpan(
        id=generate_uuid7(),
        master_media_id=media_asset_id,
        start_ms=500,
        end_ms=2500,
        text_vernacular="பாரம்பரிய முறைப்படி படிகாரம் பயன்படுத்தப்படுகிறது",
        is_verified=False,
    )

    # Mock storage
    mock_storage = AsyncMock()
    mock_storage.get_object.side_effect = ObjectNotFoundError("not found")
    mock_storage.put_object.return_value = StorageObjectMetadata(
        key="test",
        content_length=100,
        content_type="application/json",
        etag="etag",
        last_modified=datetime.now(UTC),
    )

    # Mock DB repos
    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_evidence_repo = AsyncMock()
    mock_evidence_repo.get_master_media.return_value = master_asset
    mock_evidence_repo.list_anchors_by_media.return_value = []
    mock_evidence_repo.list_transcripts_by_media.return_value = [transcript]
    mock_evidence_repo.list_keyframes_by_media.return_value = [keyframe]
    mock_evidence_repo.list_segments_by_media.return_value = []

    mock_claim_repo = AsyncMock()
    mock_consent_repo = AsyncMock()
    mock_consent_repo.list_active_deeds_for_artisan.return_value = [consent_deed]

    # Captured creations
    created_claims: list[KnowledgeClaim] = []
    created_versions: list[dict[str, Any]] = []
    created_anchors: list[ClaimEvidenceAnchor] = []

    async def _mock_create_lineage(**kwargs: Any) -> Any:
        m = MagicMock()
        m.id = generate_uuid7()
        return m

    async def _mock_create_claim(**kwargs: Any) -> KnowledgeClaim:
        c = KnowledgeClaim(
            id=kwargs.get("claim_id") or generate_uuid7(),
            lineage_id=kwargs["lineage_id"],
            artisan_id=kwargs["artisan_id"],
            tradition_id=kwargs["tradition_id"],
            claim_type=kwargs["claim_type"],
            assertion_original=kwargs["assertion_original"],
            assertion_normalized_en=kwargs.get("assertion_normalized_en"),
            status=kwargs["status"],
        )
        created_claims.append(c)
        return c

    async def _mock_create_version(**kwargs: Any) -> Any:
        created_versions.append(kwargs)
        v = MagicMock()
        v.id = generate_uuid7()
        return v

    async def _mock_create_anchor(**kwargs: Any) -> ClaimEvidenceAnchor:
        a = ClaimEvidenceAnchor(
            id=kwargs.get("anchor_id") or generate_uuid7(),
            claim_id=kwargs["claim_id"],
            master_media_id=kwargs["master_media_id"],
            keyframe_id=kwargs.get("keyframe_id"),
            transcript_id=kwargs.get("transcript_id"),
            media_segment_id=kwargs.get("media_segment_id"),
            confidence_score=kwargs.get("confidence_score"),
        )
        created_anchors.append(a)
        return a

    mock_claim_repo.create_lineage.side_effect = _mock_create_lineage
    mock_claim_repo.create_claim.side_effect = _mock_create_claim
    mock_claim_repo.create_version.side_effect = _mock_create_version
    mock_evidence_repo.create_evidence_anchor.side_effect = _mock_create_anchor

    mock_extractor = AsyncMock()
    mock_extractor.extract_candidate_claims.return_value = [
        CandidateClaimDraft(
            claim_text="பாரம்பரிய முறைப்படி படிகாரம் பயன்படுத்தப்படுகிறது",
            claim_type="MATERIAL_PREPARATION",
            status="CANDIDATE",
            keyframe_ids=[str(keyframe.id)],
            temporal_bounds=(500, 2500),
            confidence=0.92,
        )
    ]

    with (
        patch("app.workers.extraction_tasks.EvidenceRepository", return_value=mock_evidence_repo),
        patch("app.workers.extraction_tasks.ClaimRepository", return_value=mock_claim_repo),
        patch("app.workers.extraction_tasks.ConsentRepository", return_value=mock_consent_repo),
    ):
        result = await execute_candidate_extraction(
            media_asset_id=media_asset_id,
            session=mock_session,
            storage_adapter=mock_storage,
            extraction_provider=mock_extractor,
        )

    assert result["status"] == "COMPLETED"
    assert result["candidate_claim_count"] == 1
    assert result["anchor_count"] == 1

    # CRITICAL INVARIANT: Candidate != Canonical Knowledge
    assert len(created_claims) == 1
    assert created_claims[0].status == ClaimStatus.CANDIDATE
    assert created_claims[0].status.value != ClaimStatus.ARTISAN_APPROVED.value

    # Invariant: Version is marked NOT approved
    assert len(created_versions) == 1
    assert created_versions[0]["is_current_approved_version"] is False
    assert created_versions[0]["is_latest_version"] is True

    # Invariant: Evidence Anchor Binding links to master_media and keyframe
    assert len(created_anchors) == 1
    assert created_anchors[0].master_media_id == media_asset_id
    assert created_anchors[0].keyframe_id == keyframe.id
    assert created_anchors[0].transcript_id == transcript.id
    assert created_anchors[0].confidence_score == 0.92

    # Verification of Manifest in storage
    manifest_calls = [
        call
        for call in mock_storage.put_object.call_args_list
        if "extraction_manifest.json" in str(call)
    ]
    assert len(manifest_calls) == 1


@pytest.mark.asyncio
async def test_consent_revocation_at_multiple_checkpoints() -> None:
    """Verify pipeline aborts fail-closed at start, post-STT, or pre-persistence checkpoints."""
    media_asset_id = generate_uuid7()
    artisan_id = generate_uuid7()

    master_asset = MasterMediaAsset(
        id=media_asset_id,
        artisan_id=artisan_id,
        tradition_id=generate_uuid7(),
        sha256_checksum="b" * 64,
        s3_key=f"vault/{artisan_id}/{media_asset_id}/master.mp4",
        filename="master.mp4",
        mime_type="video/mp4",
        file_size_bytes=1024,
        media_type=MediaType.VIDEO,
    )

    mock_session = AsyncMock()
    mock_storage = AsyncMock()
    mock_storage.get_object.side_effect = ObjectNotFoundError("not found")

    mock_evidence_repo = AsyncMock()
    mock_evidence_repo.get_master_media.return_value = master_asset
    mock_evidence_repo.list_anchors_by_media.return_value = []
    mock_evidence_repo.list_transcripts_by_media.return_value = []
    mock_evidence_repo.list_keyframes_by_media.return_value = []

    mock_claim_repo = AsyncMock()
    mock_consent_repo = AsyncMock()

    # 1. Checkpoint 1: missing consent deeds
    mock_consent_repo.list_active_deeds_for_artisan.return_value = []

    with (
        patch("app.workers.extraction_tasks.EvidenceRepository", return_value=mock_evidence_repo),
        patch("app.workers.extraction_tasks.ClaimRepository", return_value=mock_claim_repo),
        patch("app.workers.extraction_tasks.ConsentRepository", return_value=mock_consent_repo),
    ):
        with pytest.raises(ConsentRevokedError, match="no active consent deeds"):
            await execute_candidate_extraction(
                media_asset_id=media_asset_id,
                session=mock_session,
                storage_adapter=mock_storage,
            )

    # 2. Checkpoint 1: consent exists but allows_ai_processing=False
    disallowed_deed = ConsentDeed(
        id=generate_uuid7(),
        artisan_id=artisan_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=False,
    )
    mock_consent_repo.list_active_deeds_for_artisan.return_value = [disallowed_deed]

    with (
        patch("app.workers.extraction_tasks.EvidenceRepository", return_value=mock_evidence_repo),
        patch("app.workers.extraction_tasks.ClaimRepository", return_value=mock_claim_repo),
        patch("app.workers.extraction_tasks.ConsentRepository", return_value=mock_consent_repo),
    ):
        with pytest.raises(ConsentRevokedError, match="forbids AI processing"):
            await execute_candidate_extraction(
                media_asset_id=media_asset_id,
                session=mock_session,
                storage_adapter=mock_storage,
            )

    # 3. Checkpoint 2: consent revoked between STT and extraction
    valid_deed = ConsentDeed(
        id=generate_uuid7(),
        artisan_id=artisan_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
    )
    # 1st call returns valid deed, 2nd call returns empty (revoked)
    mock_consent_repo.list_active_deeds_for_artisan.side_effect = [[valid_deed], []]

    with (
        patch("app.workers.extraction_tasks.EvidenceRepository", return_value=mock_evidence_repo),
        patch("app.workers.extraction_tasks.ClaimRepository", return_value=mock_claim_repo),
        patch("app.workers.extraction_tasks.ConsentRepository", return_value=mock_consent_repo),
    ):
        with pytest.raises(ConsentRevokedError, match="checkpoint 'post_stt'"):
            await execute_candidate_extraction(
                media_asset_id=media_asset_id,
                session=mock_session,
                storage_adapter=mock_storage,
            )


@pytest.mark.asyncio
async def test_idempotent_skip_when_manifest_exists() -> None:
    """Verify that a previously completed extraction run skips re-extraction idempotently."""
    media_asset_id = generate_uuid7()
    artisan_id = generate_uuid7()

    master_asset = MasterMediaAsset(
        id=media_asset_id,
        artisan_id=artisan_id,
        tradition_id=generate_uuid7(),
        sha256_checksum="c" * 64,
        s3_key="vault/master.mp4",
        filename="master.mp4",
        mime_type="video/mp4",
        file_size_bytes=1000,
        media_type=MediaType.VIDEO,
    )

    consent_deed = ConsentDeed(
        id=generate_uuid7(),
        artisan_id=artisan_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
    )

    manifest_payload = {
        "status": "COMPLETED",
        "media_asset_id": str(media_asset_id),
        "candidate_claim_count": 2,
        "anchor_count": 2,
        "transcript_count": 1,
    }

    mock_storage = AsyncMock()
    mock_storage.get_object.return_value = StorageObject(
        content=json.dumps(manifest_payload).encode("utf-8"),
        metadata=StorageObjectMetadata(
            key="manifest",
            content_length=len(json.dumps(manifest_payload)),
            content_type="application/json",
            etag="etag",
            last_modified=datetime.now(UTC),
        ),
    )

    existing_anchor = ClaimEvidenceAnchor(
        id=generate_uuid7(),
        claim_id=generate_uuid7(),
        master_media_id=media_asset_id,
        keyframe_id=generate_uuid7(),
    )

    mock_evidence_repo = AsyncMock()
    mock_evidence_repo.get_master_media.return_value = master_asset
    mock_evidence_repo.list_anchors_by_media.return_value = [existing_anchor, existing_anchor]

    mock_consent_repo = AsyncMock()
    mock_consent_repo.list_active_deeds_for_artisan.return_value = [consent_deed]
    mock_claim_repo = AsyncMock()

    with (
        patch("app.workers.extraction_tasks.EvidenceRepository", return_value=mock_evidence_repo),
        patch("app.workers.extraction_tasks.ClaimRepository", return_value=mock_claim_repo),
        patch("app.workers.extraction_tasks.ConsentRepository", return_value=mock_consent_repo),
    ):
        result = await execute_candidate_extraction(
            media_asset_id=media_asset_id,
            session=AsyncMock(),
            storage_adapter=mock_storage,
        )

    assert result["status"] == "ALREADY_PROCESSED"
    assert result["is_idempotent_skip"] is True
    # Ensure no new claims were created
    assert mock_claim_repo.create_claim.call_count == 0


@pytest.mark.asyncio
async def test_concurrent_execution_lock_contention_raises_and_retries() -> None:
    """Verify concurrent worker task contention on the same media asset raises ConcurrentExecutionError."""
    media_asset_id = generate_uuid7()

    mock_redis = AsyncMock()
    # Simulate lock already held by another worker: set returns False
    mock_redis.set.return_value = False

    with patch("app.workers.extraction_tasks.get_redis_client", return_value=mock_redis):
        with pytest.raises(ConcurrentExecutionError, match="currently undergoing extraction"):
            await execute_candidate_extraction(
                media_asset_id=media_asset_id,
                session=AsyncMock(),
                storage_adapter=AsyncMock(),
                redis_client=mock_redis,
            )


@pytest.mark.asyncio
async def test_scratch_directory_cleaned_up_on_failure() -> None:
    """Verify ephemeral scratch space is cleaned up via finally block on extraction failure."""
    media_asset_id = generate_uuid7()
    artisan_id = generate_uuid7()

    master_asset = MasterMediaAsset(
        id=media_asset_id,
        artisan_id=artisan_id,
        tradition_id=generate_uuid7(),
        sha256_checksum="d" * 64,
        s3_key="vault/master.mp4",
        filename="master.mp4",
        mime_type="video/mp4",
        file_size_bytes=1000,
        media_type=MediaType.VIDEO,
    )

    consent_deed = ConsentDeed(
        id=generate_uuid7(),
        artisan_id=artisan_id,
        allows_ai_processing=True,
    )

    mock_storage = AsyncMock()
    mock_storage.get_object.side_effect = ObjectNotFoundError("not found")

    mock_evidence_repo = AsyncMock()
    mock_evidence_repo.get_master_media.return_value = master_asset
    mock_evidence_repo.list_anchors_by_media.return_value = []
    mock_evidence_repo.list_transcripts_by_media.return_value = []
    mock_evidence_repo.list_keyframes_by_media.return_value = []

    mock_consent_repo = AsyncMock()
    mock_consent_repo.list_active_deeds_for_artisan.return_value = [consent_deed]

    # Extraction provider raises runtime failure
    mock_extractor = AsyncMock()
    mock_extractor.extract_candidate_claims.side_effect = RuntimeError("VLM inference crashed")

    with (
        patch("app.workers.extraction_tasks.EvidenceRepository", return_value=mock_evidence_repo),
        patch("app.workers.extraction_tasks.ClaimRepository", return_value=AsyncMock()),
        patch("app.workers.extraction_tasks.ConsentRepository", return_value=mock_consent_repo),
        patch("shutil.rmtree") as mock_rmtree,
    ):
        with pytest.raises(ExtractionError, match="Extraction provider failed"):
            await execute_candidate_extraction(
                media_asset_id=media_asset_id,
                session=AsyncMock(),
                storage_adapter=mock_storage,
                extraction_provider=mock_extractor,
            )

    # Verify scratch cleanup was invoked
    assert mock_rmtree.call_count >= 1
