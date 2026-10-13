"""Unit tests for Stage 21 Evidence Bundle domain entities and invariants."""

import pytest
from pydantic import ValidationError

from app.domain.claims import ClaimType
from app.domain.evidence_bundle import (
    BundledClaim,
    BundledEvidenceAnchor,
    BundledRelationship,
    BundledUsageRights,
    BundleProvenance,
    CandidateBoundingConfig,
    ProvenanceIntegrityError,
)
from app.domain.relationships import RelationshipType


def test_bundled_claim_valid() -> None:
    """Verify BundledClaim validates correct attributes."""
    claim = BundledClaim(
        claim_id="clm-1",
        lineage_id="lin-1",
        version_number=2,
        claim_type=ClaimType.TECHNIQUE.value,
        assertion_original="Cire-perdue wax formula",
        assertion_normalized_en="Lost wax casting formula",
        language_code="tam",
        artisan_id="art-1",
        tradition_id="trad-1",
        retrieval_rank=1,
        retrieval_score=0.95,
    )
    assert claim.claim_id == "clm-1"
    assert claim.version_number == 2
    assert claim.retrieval_rank == 1
    assert claim.retrieval_score == 0.95


def test_bundled_claim_rejects_empty_assertion() -> None:
    """Verify BundledClaim rejects empty or whitespace assertion."""
    with pytest.raises((ValidationError, ProvenanceIntegrityError)):
        BundledClaim(
            claim_id="clm-1",
            lineage_id="lin-1",
            version_number=1,
            assertion_original="   ",
            artisan_id="art-1",
            tradition_id="trad-1",
            retrieval_rank=1,
            retrieval_score=0.8,
        )


def test_bundled_claim_rejects_negative_rank_or_score() -> None:
    """Verify BundledClaim validates rank >= 1 and score >= 0.0."""
    with pytest.raises(ValidationError):
        BundledClaim(
            claim_id="clm-1",
            lineage_id="lin-1",
            version_number=1,
            assertion_original="Test claim",
            artisan_id="art-1",
            tradition_id="trad-1",
            retrieval_rank=0,
            retrieval_score=0.5,
        )

    with pytest.raises(ValidationError):
        BundledClaim(
            claim_id="clm-1",
            lineage_id="lin-1",
            version_number=1,
            assertion_original="Test claim",
            artisan_id="art-1",
            tradition_id="trad-1",
            retrieval_rank=1,
            retrieval_score=-0.1,
        )


def test_bundled_evidence_anchor_opaque_ref() -> None:
    """Verify BundledEvidenceAnchor permits opaque references and rejects storage paths."""
    anchor = BundledEvidenceAnchor(
        anchor_id="anc-123",
        claim_id="clm-456",
        evidence_ref="ev-anc-123",
        master_media_id="med-789",
        temporal_bounds={"start_ms": 1000, "end_ms": 5000},
        spatial_bounds={"box_x": 0.1, "box_y": 0.2, "box_w": 0.5, "box_h": 0.4},
        transcript_excerpt="Vessel casting technique",
        confidence_score=0.92,
    )
    assert anchor.evidence_ref == "ev-anc-123"
    assert anchor.temporal_bounds == {"start_ms": 1000, "end_ms": 5000}
    assert anchor.spatial_bounds is not None
    assert anchor.spatial_bounds["box_w"] == 0.5


@pytest.mark.parametrize(
    "prohibited_ref",
    [
        "s3://kaivinai-vault/masters/vid.mp4",
        "masters/vid.mp4",
        "/absolute/path/to/media.mp4",
        "windows\\path\\media.mp4",
        "",
        "   ",
    ],
)
def test_bundled_evidence_anchor_rejects_prohibited_refs(prohibited_ref: str) -> None:
    """Verify BundledEvidenceAnchor rejects empty, s3, and filesystem paths."""
    with pytest.raises((ValidationError, ProvenanceIntegrityError)):
        BundledEvidenceAnchor(
            anchor_id="anc-123",
            claim_id="clm-456",
            evidence_ref=prohibited_ref,
            master_media_id="med-789",
        )


def test_bundled_relationship_valid() -> None:
    """Verify BundledRelationship validates properly."""
    rel = BundledRelationship(
        relationship_id="rel-1",
        source_claim_id="clm-1",
        target_claim_id="clm-2",
        relationship_type=RelationshipType.VARIES_FROM.value,
        description="Regional variation in wax cooling",
    )
    assert rel.relationship_id == "rel-1"
    assert rel.source_claim_id == "clm-1"
    assert rel.relationship_type == RelationshipType.VARIES_FROM.value


def test_bundled_usage_rights_valid() -> None:
    """Verify BundledUsageRights validates properly."""
    ur = BundledUsageRights(
        claim_id="clm-1",
        artisan_id="art-1",
        media_asset_id="med-1",
        access_scope="PUBLIC",
        usage_rights="EDUCATIONAL_NON_COMMERCIAL",
        allows_ai_processing=True,
        allows_evaluation_use=False,
    )
    assert ur.allows_ai_processing is True
    assert ur.allows_evaluation_use is False


def test_bundle_provenance_valid() -> None:
    """Verify BundleProvenance records audit trail correctly."""
    prov = BundleProvenance(
        retrieval_trace_id="trace-123",
        total_candidates_evaluated=10,
        admitted_candidates_count=3,
        total_anchors_count=6,
        bounded_max_candidates=5,
    )
    assert prov.total_candidates_evaluated == 10
    assert prov.admitted_candidates_count == 3


def test_candidate_bounding_config_defaults_and_validation() -> None:
    """Verify CandidateBoundingConfig default limits and constraints."""
    cfg = CandidateBoundingConfig()
    assert cfg.max_candidates == 5
    assert cfg.max_anchors_per_claim == 5
    assert cfg.max_total_anchors == 25
    assert cfg.max_relationships == 20
    assert cfg.include_variations is True
    assert cfg.require_physical_media is True

    # Custom bounded config
    custom = CandidateBoundingConfig(
        max_candidates=10,
        max_anchors_per_claim=3,
        max_total_anchors=30,
        max_relationships=15,
        include_variations=False,
        require_physical_media=False,
    )
    assert custom.max_candidates == 10
    assert custom.include_variations is False
    assert custom.require_physical_media is False
