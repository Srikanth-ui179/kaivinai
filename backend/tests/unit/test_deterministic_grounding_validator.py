"""Unit tests for DeterministicGroundingValidatorAdapter and GroundedQAService integration.

Covers Phase 2 requirements:
1. Valid supported answers (entailed propositions, matching citations).
2. Fabricated references (unknown claim_id, unknown evidence_ref).
3. Mismatched claim/reference pairs (evidence_ref belonging to another claim in bundle).
4. Contradictory propositions (explicit contradiction keywords, synthetic vs natural conflict).
5. Unsupported propositions (lexical overlap alone does NOT prove entailment; weak overlap rejected).
6. Missing evidence (empty claims in bundle fails closed).
7. Protocol compliance (isinstance check against GroundingValidatorProvider).
"""

import pytest

from app.adapters.generation.mock import MockGroundedGenerationAdapter
from app.adapters.interfaces import (
    CitationBinding,
    EntailmentStatus,
    GenerationDraft,
    GroundedGenerationProvider,
    GroundingValidatorProvider,
    RetrievedEvidenceBundle,
    ValidationVerdict,
)
from app.adapters.validation.deterministic import DeterministicGroundingValidatorAdapter
from app.domain.grounded_generation import (
    GroundedAnswerStatus,
    GroundedGenerationConfig,
)
from app.services.grounded_qa_service import GroundedQAService


@pytest.fixture
def craft_evidence_bundle() -> RetrievedEvidenceBundle:
    """Fixture providing a standard, multi-claim verified evidence bundle."""
    return RetrievedEvidenceBundle(
        bundle_id="bundle-kalamkari-101",
        query="What mordant is used for cotton fabric in kalamkari?",
        craft_scope="sikalnayakanpet_kalamkari",
        claims=[
            {
                "id": "claim-101",
                "claim_id": "claim-101",
                "assertion": "The artisan uses alum as a natural mordant to help fix dye to cotton fabric.",
                "assertion_original": "The artisan uses alum as a natural mordant to help fix dye to cotton fabric.",
                "artisan_id": "artisan-ramesh",
                "tradition_id": "sikalnayakanpet_kalamkari",
                "status": "ARTISAN_APPROVED",
            },
            {
                "id": "claim-102",
                "claim_id": "claim-102",
                "assertion": "The cotton cloth is soaked in buffalo milk before painting to prevent dye spreading.",
                "assertion_original": "The cotton cloth is soaked in buffalo milk before painting to prevent dye spreading.",
                "artisan_id": "artisan-ramesh",
                "tradition_id": "sikalnayakanpet_kalamkari",
                "status": "ARTISAN_APPROVED",
            },
        ],
        evidence_anchors=[
            {
                "anchor_id": "anc-101",
                "claim_id": "claim-101",
                "evidence_ref": "ev_alum_mordant_token_001",
                "media_type": "VIDEO",
                "transcript_excerpt": "Raw rock alum crystals are dissolved in water to fix the natural dye.",
            },
            {
                "anchor_id": "anc-102",
                "claim_id": "claim-102",
                "evidence_ref": "ev_milk_soaking_token_002",
                "media_type": "VIDEO",
                "transcript_excerpt": "Buffalo milk and myrobalan prevent colors from bleeding across fibers.",
            },
        ],
        usage_rights=[
            {"claim_id": "claim-101", "allows_ai_processing": True},
            {"claim_id": "claim-102", "allows_ai_processing": True},
        ],
    )


# ==============================================================================
# Protocol & Setup Tests
# ==============================================================================


def test_validator_satisfies_protocol() -> None:
    """Verify DeterministicGroundingValidatorAdapter satisfies GroundingValidatorProvider."""
    validator = DeterministicGroundingValidatorAdapter()
    assert isinstance(validator, GroundingValidatorProvider)


# ==============================================================================
# 1. Valid Supported Answers
# ==============================================================================


@pytest.mark.asyncio
async def test_valid_supported_answer_is_entailed_and_grounded(
    craft_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Propositions with strong evidence support are marked ENTAILED and PASSED."""
    validator = DeterministicGroundingValidatorAdapter()
    propositions = [
        "The artisan uses alum as a mordant to help fix dye to cotton fabric [1].",
        "Cotton cloth is soaked in buffalo milk before painting [2].",
    ]

    report = await validator.validate_entailment(
        candidate_propositions=propositions,
        evidence_bundle=craft_evidence_bundle,
    )

    assert report.is_grounded is True
    assert report.verdict == ValidationVerdict.PASSED
    assert report.unsupported_claim_rate == 0.0
    assert len(report.propositions) == 2

    prop1 = report.propositions[0]
    assert prop1.entailment_status == EntailmentStatus.ENTAILED
    assert "claim-101" in prop1.supporting_claim_ids

    prop2 = report.propositions[1]
    assert prop2.entailment_status == EntailmentStatus.ENTAILED
    assert "claim-102" in prop2.supporting_claim_ids


# ==============================================================================
# 2. Fabricated References
# ==============================================================================


def test_validate_citations_detects_fabricated_claim_id(
    craft_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Citations with non-existent claim_ids are flagged as violations."""
    validator = DeterministicGroundingValidatorAdapter()
    citations = [
        CitationBinding(
            citation_index=1,
            claim_id="claim-fabricated-999",
            evidence_ref="ev_alum_mordant_token_001",
        )
    ]

    violations = validator.validate_citations(
        citations=citations,
        evidence_bundle=craft_evidence_bundle,
    )
    assert len(violations) == 1
    assert "claim-fabricated-999" in violations[0]


def test_validate_citations_detects_fabricated_evidence_ref(
    craft_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Citations with non-existent evidence_refs are flagged as violations."""
    validator = DeterministicGroundingValidatorAdapter()
    citations = [
        CitationBinding(
            citation_index=1,
            claim_id="claim-101",
            evidence_ref="ev_completely_fake_token_not_in_bundle",
        )
    ]

    violations = validator.validate_citations(
        citations=citations,
        evidence_bundle=craft_evidence_bundle,
    )
    assert len(violations) == 1
    assert "ev_completely_fake_token_not_in_bundle" in violations[0]


# ==============================================================================
# 3. Mismatched Claim/Reference Pairs
# ==============================================================================


def test_validate_citations_detects_mismatched_claim_and_evidence_ref(
    craft_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Citations pairing claim-101 with an evidence_ref belonging to claim-102 are rejected."""
    validator = DeterministicGroundingValidatorAdapter()
    # claim-101 cited, but ev_milk_soaking_token_002 belongs to claim-102
    citations = [
        CitationBinding(
            citation_index=1,
            claim_id="claim-101",
            evidence_ref="ev_milk_soaking_token_002",
        )
    ]

    violations = validator.validate_citations(
        citations=citations,
        evidence_bundle=craft_evidence_bundle,
    )
    assert len(violations) == 1
    assert "ev_milk_soaking_token_002" in violations[0]
    assert "claim-102" in violations[0]
    assert "claim-101" in violations[0]


@pytest.mark.asyncio
async def test_grounded_qa_service_rejects_mismatched_claim_evidence_pair(
    craft_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """GroundedQAService rejects answer where evidence_ref belongs to a different claim in the bundle."""

    class MismatchedPairGenerator(GroundedGenerationProvider):
        async def generate_grounded_answer(
            self, prompt: str, evidence_bundle: RetrievedEvidenceBundle
        ) -> GenerationDraft:
            return GenerationDraft(
                answer_text="Alum is used to fix dye [1].",
                citations=[
                    # claim-101 exists, but ev_milk_soaking_token_002 belongs to claim-102
                    CitationBinding(
                        citation_index=1,
                        claim_id="claim-101",
                        evidence_ref="ev_milk_soaking_token_002",
                    )
                ],
                propositions=["Alum is used to fix dye [1]."],
                is_abstained=False,
            )

    service = GroundedQAService(
        generation_provider=MismatchedPairGenerator(),
        validation_provider=DeterministicGroundingValidatorAdapter(),
        default_config=GroundedGenerationConfig(max_regeneration_attempts=1),
    )

    answer = await service.synthesize_and_validate(evidence_bundle=craft_evidence_bundle)
    assert any(
        "belongs to claim 'claim-102', not cited claim 'claim-101'" in d
        for d in answer.validation_report.diagnostics
    )


# ==============================================================================
# 4. Contradictory Propositions
# ==============================================================================


@pytest.mark.asyncio
async def test_explicit_contradiction_keyword_rejected(
    craft_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Propositions with explicit contradiction terms are classified CONTRADICTED."""
    validator = DeterministicGroundingValidatorAdapter()
    propositions = ["This statement is a fabricated hallucination about alum mordant."]

    report = await validator.validate_entailment(
        candidate_propositions=propositions,
        evidence_bundle=craft_evidence_bundle,
    )
    assert report.is_grounded is False
    assert report.verdict == ValidationVerdict.REJECTED
    assert report.propositions[0].entailment_status == EntailmentStatus.CONTRADICTED


@pytest.mark.asyncio
async def test_synthetic_material_conflict_rejected(
    craft_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Propositions asserting synthetic/chemical materials contradict natural craft assertions."""
    validator = DeterministicGroundingValidatorAdapter()
    propositions = ["The artisan uses synthetic chemical dye on machine-made fabric."]

    report = await validator.validate_entailment(
        candidate_propositions=propositions,
        evidence_bundle=craft_evidence_bundle,
    )
    assert report.is_grounded is False
    assert report.verdict == ValidationVerdict.REJECTED
    assert report.propositions[0].entailment_status == EntailmentStatus.CONTRADICTED


# ==============================================================================
# 5. Unsupported Propositions & Weak Lexical Overlap
# ==============================================================================


@pytest.mark.asyncio
async def test_unsupported_external_assertion_rejected(
    craft_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Propositions asserting facts completely absent from the evidence are UNSUPPORTED."""
    validator = DeterministicGroundingValidatorAdapter()
    propositions = ["The artisan paints in Paris using petroleum solvents and turpentine."]

    report = await validator.validate_entailment(
        candidate_propositions=propositions,
        evidence_bundle=craft_evidence_bundle,
    )
    assert report.is_grounded is False
    assert report.verdict == ValidationVerdict.REJECTED
    assert report.propositions[0].entailment_status == EntailmentStatus.UNSUPPORTED


@pytest.mark.asyncio
async def test_weak_lexical_overlap_not_treated_as_entailed(
    craft_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Lexical overlap of common stop words or a single isolated token does NOT prove entailment."""
    validator = DeterministicGroundingValidatorAdapter()
    # "cotton" is in the bundle, but the proposition asserts completely unsupported space exploration facts
    propositions = ["Astronauts wear cotton spacesuits to explore the surface of Mars."]

    report = await validator.validate_entailment(
        candidate_propositions=propositions,
        evidence_bundle=craft_evidence_bundle,
    )
    assert report.is_grounded is False
    assert report.verdict == ValidationVerdict.REJECTED
    assert report.propositions[0].entailment_status == EntailmentStatus.UNSUPPORTED


@pytest.mark.asyncio
async def test_speculative_language_rejected_as_unsupported(
    craft_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Speculative statements ('allegedly', 'might be') cannot establish reliable entailment."""
    validator = DeterministicGroundingValidatorAdapter()
    propositions = ["Alum could possibly be used as a mordant, as rumored to be true."]

    report = await validator.validate_entailment(
        candidate_propositions=propositions,
        evidence_bundle=craft_evidence_bundle,
    )
    assert report.is_grounded is False
    assert report.verdict == ValidationVerdict.REJECTED
    assert report.propositions[0].entailment_status == EntailmentStatus.UNSUPPORTED


# ==============================================================================
# 6. Missing Evidence
# ==============================================================================


@pytest.mark.asyncio
async def test_empty_evidence_bundle_fails_closed() -> None:
    """An empty evidence bundle immediately rejects all candidate propositions."""
    validator = DeterministicGroundingValidatorAdapter()
    empty_bundle = RetrievedEvidenceBundle(
        bundle_id="empty-bundle",
        query="What mordant is used?",
        claims=[],
        evidence_anchors=[],
    )

    report = await validator.validate_entailment(
        candidate_propositions=["Alum is used as a mordant."],
        evidence_bundle=empty_bundle,
    )
    assert report.is_grounded is False
    assert report.verdict == ValidationVerdict.REJECTED
    assert report.unsupported_claim_rate == 1.0
    assert report.rejection_reason is not None
    assert "no authorized claims" in report.rejection_reason


# ==============================================================================
# 7. GroundedQAService Integration with Deterministic Validator
# ==============================================================================


@pytest.mark.asyncio
async def test_grounded_qa_service_with_deterministic_validator_happy_path(
    craft_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """End-to-end GroundedQAService accepts supported answer with Deterministic validator."""
    service = GroundedQAService(
        generation_provider=MockGroundedGenerationAdapter(),
        validation_provider=DeterministicGroundingValidatorAdapter(),
        default_config=GroundedGenerationConfig(max_regeneration_attempts=1),
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=craft_evidence_bundle,
        query="What mordant is used?",
        target_language="eng",
    )

    assert answer.status == GroundedAnswerStatus.FULLY_GROUNDED
    assert answer.validation_report.is_grounded is True
    assert answer.validation_report.verdict.value == ValidationVerdict.PASSED.value
    assert len(answer.citations) >= 1
    assert answer.citations[0].claim_id in ("claim-101", "claim-102")
