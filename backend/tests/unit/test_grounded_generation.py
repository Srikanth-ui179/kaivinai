"""Unit tests for Grounded Generation domain entities and value objects (Stage 22).

Validates:
- Pure domain decoupling and Pydantic v2 immutability.
- Invariant validations on AnswerCitation, AnswerProposition, and GroundedAnswer.
- Strict rejection of raw storage keys, S3 URIs, and filesystem paths.
- GroundedGenerationConfig limits and bounds.
"""

import pytest
from pydantic import ValidationError

from app.domain.grounded_generation import (
    AbstentionCategory,
    AbstentionPayload,
    AnswerCitation,
    AnswerProposition,
    CitationIntegrityError,
    GenerationProvenance,
    GroundedAnswer,
    GroundedAnswerStatus,
    GroundedGenerationConfig,
    GroundedGenerationDomainError,
    GroundingValidationReport,
    ModalityEntailmentStatus,
    ModalityType,
    PropositionEntailmentStatus,
    ValidationVerdict,
)


def test_answer_citation_valid() -> None:
    """Verify construction of valid AnswerCitation with opaque token."""
    cit = AnswerCitation(
        citation_index=1,
        claim_id="clm-100",
        evidence_ref="ev_payload_abc123.sig456",
        artisan_id="art-200",
        tradition_id="trad-300",
        media_type=ModalityType.VIDEO.value,
        temporal_bounds={"start_ms": 1000, "end_ms": 5000},
        spatial_bounds={"box_x": 0.1, "box_y": 0.2, "box_w": 0.3, "box_h": 0.4},
        transcript_excerpt="soaking fabric in myrobalan solution",
    )
    assert cit.citation_index == 1
    assert cit.claim_id == "clm-100"
    assert cit.evidence_ref == "ev_payload_abc123.sig456"
    assert cit.temporal_bounds == {"start_ms": 1000, "end_ms": 5000}


def test_answer_citation_rejects_storage_paths() -> None:
    """Verify AnswerCitation rejects direct storage keys or paths."""
    forbidden = [
        "s3://kaivinai-vault/masters/video.mp4",
        "masters/video.mp4",
        "/var/storage/video.mp4",
        "C:\\vault\\video.mp4",
        "raw_token_without_prefix",
        "",
        "   ",
    ]
    for ref in forbidden:
        with pytest.raises((ValidationError, CitationIntegrityError)):
            AnswerCitation(
                citation_index=1,
                claim_id="clm-1",
                evidence_ref=ref,
                artisan_id="art-1",
            )


def test_answer_proposition_valid() -> None:
    """Verify construction of valid AnswerProposition."""
    prop = AnswerProposition(
        proposition_id="prop-1",
        text="Cloth is pre-treated with buffalo milk to prevent bleeding.",
        citation_indices=[1],
        entailment_status=PropositionEntailmentStatus.ENTAILED,
        modality_status=ModalityEntailmentStatus.DIRECTLY_DEMONSTRATED,
        supporting_claim_ids=["clm-1"],
        supporting_evidence_refs=["ev_token1"],
        source_modalities=[ModalityType.VIDEO.value],
        confidence=0.98,
        rationale="Directly demonstrated in video snippet.",
    )
    assert prop.proposition_id == "prop-1"
    assert prop.entailment_status == PropositionEntailmentStatus.ENTAILED
    assert prop.confidence == 0.98


def test_answer_proposition_rejects_empty_text() -> None:
    """Verify AnswerProposition rejects empty text."""
    with pytest.raises((ValidationError, GroundedGenerationDomainError)):
        AnswerProposition(
            proposition_id="prop-1",
            text="   ",
            entailment_status=PropositionEntailmentStatus.ENTAILED,
        )


def test_grounding_validation_report_construction() -> None:
    """Verify GroundingValidationReport aggregates metrics and proposition evaluations."""
    report = GroundingValidationReport(
        verdict=ValidationVerdict.PASSED,
        is_grounded=True,
        faithfulness_ratio=1.0,
        unsupported_claim_rate=0.0,
        citation_precision=1.0,
        total_propositions=2,
        entailed_propositions=2,
        unsupported_propositions=0,
        contradicted_propositions=0,
        indeterminate_propositions=0,
        modality_violations_count=0,
        propositions=[],
        modality_evaluations=[],
        rejection_reason=None,
        diagnostics=[],
    )
    assert report.is_grounded is True
    assert report.faithfulness_ratio == 1.0


def test_abstention_payload_construction() -> None:
    """Verify AbstentionPayload records category and reason."""
    payload = AbstentionPayload(
        is_abstained=True,
        category=AbstentionCategory.NO_EVIDENCE,
        reason="No evidence found in repository.",
        abstention_message="Kaivinai possesses no evidence on this craft technique.",
        candidate_claims_evaluated=0,
    )
    assert payload.is_abstained is True
    assert payload.category == AbstentionCategory.NO_EVIDENCE


def test_grounded_answer_model_immutability() -> None:
    """Verify GroundedAnswer model immutability."""
    report = GroundingValidationReport(
        verdict=ValidationVerdict.PASSED,
        is_grounded=True,
        faithfulness_ratio=1.0,
        unsupported_claim_rate=0.0,
        citation_precision=1.0,
        total_propositions=0,
        entailed_propositions=0,
        unsupported_propositions=0,
        contradicted_propositions=0,
        indeterminate_propositions=0,
        modality_violations_count=0,
    )
    prov = GenerationProvenance(
        bundle_id="bundle-1",
        generation_attempts=1,
        execution_duration_ms=10,
    )
    answer = GroundedAnswer(
        query="How is the kalam carved?",
        target_language="tam",
        answer_text="The bamboo reed is split at 45 degrees [1].",
        status=GroundedAnswerStatus.FULLY_GROUNDED,
        validation_report=report,
        provenance=prov,
    )
    with pytest.raises(ValidationError):
        # Attempt mutation on frozen model
        answer.answer_text = "mutated text"


def test_grounded_generation_config_defaults() -> None:
    """Verify GroundedGenerationConfig defaults and numeric bounds."""
    cfg = GroundedGenerationConfig()
    assert cfg.max_regeneration_attempts == 2
    assert cfg.strict_citation_resolution is True
    assert cfg.enforce_modality_entailment is True
    assert cfg.allow_partial_grounding is True

    # Upper bound check
    with pytest.raises(ValidationError):
        GroundedGenerationConfig(max_regeneration_attempts=10)

    # Lower bound check
    with pytest.raises(ValidationError):
        GroundedGenerationConfig(max_regeneration_attempts=0)
