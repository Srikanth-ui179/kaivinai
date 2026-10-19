"""Unit tests for pure domain entities and business invariants.

Validates that domain entities:
1. Enforce business invariants and validation rules without database access.
2. Are strictly immutable (frozen Pydantic models).
3. Do not permit invalid lifecycle transitions or illegal states.
4. Generate and accept time-ordered UUIDv7 identifiers.
"""

import uuid

import pytest
from pydantic import ValidationError

from app.domain.base import generate_uuid7
from app.domain.claims import (
    ClaimLineage,
    ClaimStatus,
    ClaimType,
    ClaimVersion,
    KnowledgeClaim,
)
from app.domain.consent import (
    AccessScope,
    ConsentDeed,
    UsageRights,
)
from app.domain.craft import (
    CANONICAL_CRAFT_TRADITIONS,
    ArtisanProfile,
    CraftTradition,
    Material,
    MaterialUsage,
    Tool,
    ToolUsage,
    resolve_tradition_id,
)
from app.domain.evidence import (
    ClaimEvidenceAnchor,
    Keyframe,
    MasterMediaAsset,
    MediaSegment,
    MediaType,
    TranscriptSpan,
)
from app.domain.governance import (
    GovernanceAuditLog,
    ReviewAction,
    ReviewEvent,
    ReviewRole,
)
from app.domain.identity import (
    User,
    UserRole,
)
from app.domain.multilingual import VernacularTerm
from app.domain.relationships import (
    ClaimRelationship,
    RelationshipType,
)


def test_claim_lineage_initialization_and_validation() -> None:
    """Verify ClaimLineage enforces valid topic code and UUIDv7 default."""
    tradition_id = generate_uuid7()
    artisan_id = generate_uuid7()

    lineage = ClaimLineage(
        tradition_id=tradition_id,
        created_by_artisan_id=artisan_id,
        topic_code="KALAMKARI_CHAY_RED",
    )
    assert lineage.id is not None
    assert lineage.topic_code == "KALAMKARI_CHAY_RED"

    # Reject empty topic code
    with pytest.raises(ValidationError):
        ClaimLineage(
            tradition_id=tradition_id,
            created_by_artisan_id=artisan_id,
            topic_code="   ",
        )


def test_knowledge_claim_lifecycle_transitions() -> None:
    """Verify KnowledgeClaim enforces permissible epistemic status progression."""
    claim = KnowledgeClaim(
        lineage_id=generate_uuid7(),
        artisan_id=generate_uuid7(),
        tradition_id=generate_uuid7(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Natural red dye mordanting with Chay root",
        status=ClaimStatus.CANDIDATE,
    )
    # Candidate -> Curator Verified is permitted
    assert claim.can_transition_to(ClaimStatus.CURATOR_VERIFIED) is True
    # Candidate -> Artisan Approved is permitted
    assert claim.can_transition_to(ClaimStatus.ARTISAN_APPROVED) is True
    # Candidate -> Rejected is permitted
    assert claim.can_transition_to(ClaimStatus.REJECTED) is True

    # Approved claim cannot regress to Candidate
    approved_claim = claim.model_copy(update={"status": ClaimStatus.ARTISAN_APPROVED})
    assert approved_claim.can_transition_to(ClaimStatus.CANDIDATE) is False
    assert approved_claim.can_transition_to(ClaimStatus.REJECTED) is True


def test_knowledge_claim_empty_assertion_rejection() -> None:
    """Verify KnowledgeClaim rejects empty or whitespace-only assertions."""
    with pytest.raises(ValidationError):
        KnowledgeClaim(
            lineage_id=generate_uuid7(),
            artisan_id=generate_uuid7(),
            tradition_id=generate_uuid7(),
            claim_type=ClaimType.TECHNIQUE,
            assertion_original="   \n\t  ",
        )


def test_claim_version_validation() -> None:
    """Verify ClaimVersion requires positive version number and non-empty snapshot."""
    claim_id = generate_uuid7()
    lineage_id = generate_uuid7()

    version = ClaimVersion(
        claim_id=claim_id,
        lineage_id=lineage_id,
        version_number=1,
        assertion_snapshot="Initial formulation snapshot",
        is_latest_version=True,
    )
    assert version.version_number == 1
    assert version.is_latest_version is True

    # Version number must be >= 1
    with pytest.raises(ValidationError):
        ClaimVersion(
            claim_id=claim_id,
            lineage_id=lineage_id,
            version_number=0,
            assertion_snapshot="Invalid version zero",
        )

    # Empty assertion snapshot rejected
    with pytest.raises(ValidationError):
        ClaimVersion(
            claim_id=claim_id,
            lineage_id=lineage_id,
            version_number=1,
            assertion_snapshot="   ",
        )


def test_claim_relationship_rejects_self_edges() -> None:
    """Verify ClaimRelationship rejects self-referential edges (source == target)."""
    claim_id = generate_uuid7()
    other_claim_id = generate_uuid7()

    # Valid relationship between two distinct claims
    rel = ClaimRelationship(
        source_claim_id=claim_id,
        target_claim_id=other_claim_id,
        relationship_type=RelationshipType.CORROBORATES,
    )
    assert rel.relationship_type == RelationshipType.CORROBORATES

    # Self-edge must raise ValidationError
    with pytest.raises(ValidationError) as exc_info:
        ClaimRelationship(
            source_claim_id=claim_id,
            target_claim_id=claim_id,
            relationship_type=RelationshipType.CORROBORATES,
        )
    assert "Self-referential claim relationship prohibited" in str(exc_info.value)


def test_master_media_asset_hash_and_duration_validation() -> None:
    """Verify MasterMediaAsset enforces valid 64-char hex SHA-256 and non-negative duration."""
    artisan_id = generate_uuid7()
    tradition_id = generate_uuid7()
    valid_hash = "a" * 64

    asset = MasterMediaAsset(
        artisan_id=artisan_id,
        tradition_id=tradition_id,
        sha256_checksum=valid_hash,
        s3_key="vault/test.mp4",
        filename="test.mp4",
        mime_type="video/mp4",
        file_size_bytes=1024,
        media_type=MediaType.VIDEO,
        duration_ms=5000,
    )
    assert asset.sha256_checksum == valid_hash
    assert asset.sha256_hash == valid_hash

    # Reject non-hex or invalid-length hash
    with pytest.raises(ValidationError):
        MasterMediaAsset(
            artisan_id=artisan_id,
            tradition_id=tradition_id,
            sha256_checksum="invalid_short_hash",
            s3_key="vault/test.mp4",
            media_type=MediaType.VIDEO,
        )

    # Reject negative duration
    with pytest.raises(ValidationError):
        MasterMediaAsset(
            artisan_id=artisan_id,
            tradition_id=tradition_id,
            sha256_checksum=valid_hash,
            s3_key="vault/test.mp4",
            media_type=MediaType.VIDEO,
            duration_ms=-100,
        )


def test_media_segment_boundary_validation() -> None:
    """Verify MediaSegment enforces end_ms >= start_ms and start_ms >= 0."""
    media_id = generate_uuid7()

    # Valid segment
    segment = MediaSegment(
        master_media_id=media_id,
        start_ms=1000,
        end_ms=2500,
        segment_label="Mordanting Step 1",
    )
    assert segment.start_ms == 1000
    assert segment.end_ms == 2500

    # Inverted timestamps rejected
    with pytest.raises(ValidationError) as exc_info:
        MediaSegment(
            master_media_id=media_id,
            start_ms=3000,
            end_ms=1000,
        )
    assert "cannot be earlier than start_ms" in str(exc_info.value)


def test_transcript_span_validation() -> None:
    """Verify TranscriptSpan requires non-empty vernacular text."""
    media_id = generate_uuid7()

    span = TranscriptSpan(
        master_media_id=media_id,
        text_vernacular="சாய வேர் ஊறவைத்தல்",
        language_code="tam",
    )
    assert span.text_vernacular == "சாய வேர் ஊறவைத்தல்"

    with pytest.raises(ValidationError):
        TranscriptSpan(
            master_media_id=media_id,
            text_vernacular="   ",
        )


def test_keyframe_bounding_box_normalized_bounds() -> None:
    """Verify Keyframe enforces bounding coordinates in [0.0, 1.0]."""
    media_id = generate_uuid7()

    # Valid keyframe with bounding box
    kf = Keyframe(
        master_media_id=media_id,
        s3_key="vault/kf1.jpg",
        box_x=0.1,
        box_y=0.2,
        box_w=0.5,
        box_h=0.4,
    )
    assert kf.box_x == 0.1

    # Out of bounds coordinate (> 1.0)
    with pytest.raises(ValidationError):
        Keyframe(
            master_media_id=media_id,
            s3_key="vault/kf1.jpg",
            box_x=1.5,
        )

    # Negative coordinate (< 0.0)
    with pytest.raises(ValidationError):
        Keyframe(
            master_media_id=media_id,
            s3_key="vault/kf1.jpg",
            box_y=-0.1,
        )


def test_claim_evidence_anchor_target_validation() -> None:
    """Verify ClaimEvidenceAnchor requires at least one concrete target and valid confidence."""
    claim_id = generate_uuid7()
    media_id = generate_uuid7()
    segment_id = generate_uuid7()

    # Valid anchor pointing to segment
    anchor = ClaimEvidenceAnchor(
        claim_id=claim_id,
        master_media_id=media_id,
        media_segment_id=segment_id,
        confidence_score=0.95,
    )
    assert anchor.media_segment_id == segment_id

    # Anchor pointing to NO target rejected
    with pytest.raises(ValidationError) as exc_info:
        ClaimEvidenceAnchor(
            claim_id=claim_id,
            master_media_id=media_id,
        )
    assert "at least one evidence target" in str(exc_info.value)

    # Invalid confidence score (> 1.0) rejected
    with pytest.raises(ValidationError):
        ClaimEvidenceAnchor(
            claim_id=claim_id,
            master_media_id=media_id,
            media_segment_id=segment_id,
            confidence_score=1.2,
        )


def test_consent_deed_revocation_and_ai_processing_invariant() -> None:
    """Verify ConsentDeed fail-closed semantics on AI processing when revoked."""
    artisan_id = generate_uuid7()

    deed = ConsentDeed(
        artisan_id=artisan_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
    )
    assert deed.is_revoked is False
    assert deed.is_ai_processing_permitted() is True

    # Revoke deed returns an immutable new instance
    revoked_deed = deed.revoke()
    assert revoked_deed.is_revoked is True
    assert revoked_deed.revoked_at is not None
    # Original deed remains unchanged due to immutability
    assert deed.is_revoked is False

    # Fail-closed invariant: revoked consent strictly denies AI processing even if allows_ai_processing was True
    assert revoked_deed.is_ai_processing_permitted() is False

    # Revoked deed without timestamp rejected
    with pytest.raises(ValidationError):
        ConsentDeed(
            artisan_id=artisan_id,
            is_revoked=True,
            revoked_at=None,
        )


def test_craft_domain_models_validation() -> None:
    """Verify CraftTradition, ArtisanProfile, Tool, Material non-empty validations."""
    tradition = CraftTradition(
        name="Kalamkari",
        code="KALAMKARI_SRIKALAHASTI",
    )
    assert tradition.name == "Kalamkari"

    with pytest.raises(ValidationError):
        CraftTradition(name="", code="CODE")

    with pytest.raises(ValidationError):
        CraftTradition(name="Kalamkari", code="")

    artisan = ArtisanProfile(
        tradition_id=tradition.id,
        full_name="Master Artisan S",
        years_of_experience=25,
    )
    assert artisan.full_name == "Master Artisan S"

    with pytest.raises(ValidationError):
        ArtisanProfile(
            tradition_id=tradition.id,
            full_name="",
        )

    # Tool and Material require non-empty names
    tool = Tool(
        tradition_id=tradition.id,
        name_original="Kalam Pen",
        name_normalized_en="Bamboo Pen",
    )
    assert tool.name_original == "Kalam Pen"

    with pytest.raises(ValidationError):
        Tool(
            tradition_id=tradition.id,
            name_original="  ",
            name_normalized_en="Pen",
        )

    tool_usage = ToolUsage(
        tool_id=tool.id,
        context_description="Outlining technique",
    )
    assert tool_usage.context_description == "Outlining technique"

    material = Material(
        tradition_id=tradition.id,
        name_original="Iron Jaggery Mordant",
        name_normalized_en="Fermented Iron",
        material_type="DYE",
    )
    assert material.material_type == "DYE"

    material_usage = MaterialUsage(
        material_id=material.id,
        context_description="Fermentation in earthen pot",
    )
    assert material_usage.context_description == "Fermentation in earthen pot"


def test_governance_and_multilingual_domain_models() -> None:
    """Verify ReviewEvent, GovernanceAuditLog, and VernacularTerm validations."""
    claim_id = generate_uuid7()
    reviewer_id = generate_uuid7()

    review = ReviewEvent(
        claim_id=claim_id,
        reviewer_id=reviewer_id,
        reviewer_role=ReviewRole.CURATOR.value,
        action=ReviewAction.APPROVE.value,
        previous_status=ClaimStatus.CANDIDATE.value,
        new_status=ClaimStatus.CURATOR_VERIFIED.value,
        commentary="Verified by regional field team.",
    )
    assert review.action == "APPROVE"

    audit = GovernanceAuditLog(
        action_type="CONSENT_REVOKED",
        resource_type="CONSENT_DEED",
        resource_id=generate_uuid7(),
    )
    assert audit.action_type == "CONSENT_REVOKED"

    term = VernacularTerm(
        term_original="கலம்",
        language_code="tam",
        transliteration_iso15919="kalam",
        gloss_english="Pen or stylus",
    )
    assert term.term_original == "கலம்"


def test_user_domain_validation() -> None:
    """Verify User entity validates email and username format."""
    user = User(
        email="artisan@example.com",
        username="artisan_one",
        role=UserRole.ARTISAN,
    )
    assert user.email == "artisan@example.com"
    assert user.role == UserRole.ARTISAN

    # Invalid email rejected
    with pytest.raises(ValidationError):
        User(email="notanemail", username="valid_user")

    # Short username rejected
    with pytest.raises(ValidationError):
        User(email="valid@example.com", username="ab")


def test_domain_entity_immutability() -> None:
    """Verify that domain entities cannot be mutated in place (frozen=True)."""
    claim = KnowledgeClaim(
        lineage_id=generate_uuid7(),
        artisan_id=generate_uuid7(),
        tradition_id=generate_uuid7(),
        claim_type=ClaimType.TECHNIQUE,
        assertion_original="Immutable assertion",
    )
    with pytest.raises(ValidationError):
        claim.assertion_original = "Mutated assertion"


def test_canonical_craft_traditions_and_resolver() -> None:
    """Verify canonical craft traditions catalog includes Kanchipuram silk weaving and resolves correctly."""
    codes = {t["code"]: t for t in CANONICAL_CRAFT_TRADITIONS}
    assert "kanchipuram_silk" in codes
    assert "sikalnayakanpet_kalamkari" in codes
    assert "thanjavur_painting" in codes
    assert "swamimalai_bronze" in codes
    assert "wood_carving" in codes

    kanchi = codes["kanchipuram_silk"]
    assert kanchi["id"] == uuid.UUID("0192a000-0000-7000-8000-000000000005")
    assert kanchi["name"] == "Kanchipuram Silk Weaving"
    assert "Kanchipuram" in kanchi["origin_region"]
    assert "Korvai" in kanchi["description"]

    # Test resolver by code
    assert resolve_tradition_id("kanchipuram_silk") == uuid.UUID(
        "0192a000-0000-7000-8000-000000000005"
    )
    assert resolve_tradition_id("sikalnayakanpet_kalamkari") == uuid.UUID(
        "0192a000-0000-7000-8000-000000000004"
    )

    # Test resolver by UUID string
    assert resolve_tradition_id("0192a000-0000-7000-8000-000000000005") == uuid.UUID(
        "0192a000-0000-7000-8000-000000000005"
    )

    # Test resolver fallbacks
    assert resolve_tradition_id(None) is None
    assert resolve_tradition_id("") is None
    assert resolve_tradition_id("unregistered_random_craft") is None
