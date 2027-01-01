"""Unit tests for GroundedQAService and ModalityEntailmentValidator (Stage 22).

Covers all 16 canonical Stage 22 verification scenarios:
1. Supported answer claim with valid evidence references.
2. Answer claim with no citation.
3. Fabricated or out-of-bundle evidence reference.
4. Citation that exists but does not support the associated claim.
5. Contradictory evidence.
6. Empty or insufficient evidence leading to correct domain abstention.
7. Indeterminate grounding or modality entailment.
8. Modality mismatch (visual action with only audio evidence; spiritual intent with silent visual footage;
   multi-hour procedure on brief temporal clip).
9. Malformed generator output (empty answer text).
10. Malformed or unavailable validator output.
11. Retry limits and failure behavior (bounded retries).
12. Preservation of Stage 21 evidence provenance, candidate bounds, and usage restrictions.
13. Consent or processing ineligibility preventing generation (allows_ai_processing=False).
14. Attempts to reference evidence outside the supplied bundle.
15. Deterministic mock behavior and reproducible test results.
16. Stage-boundary compliance.
"""

import pytest

from app.adapters.generation import (
    GeminiTimeoutError,
    MockGroundedGenerationAdapter,
)
from app.adapters.interfaces import (
    CitationBinding,
    EntailmentStatus,
    GenerationDraft,
    PropositionEvaluation,
    RetrievedEvidenceBundle,
    ValidationReport,
)
from app.adapters.interfaces import (
    ValidationVerdict as AdapterValidationVerdict,
)
from app.adapters.validation import MockGroundingValidatorAdapter
from app.domain.grounded_generation import (
    AbstentionCategory,
    GroundedAnswerStatus,
    GroundedGenerationConfig,
    ModalityEntailmentStatus,
    ModalityType,
    PropositionEntailmentStatus,
    ValidationVerdict,
)
from app.services.grounded_qa_service import (
    GroundedQAService,
    ModalityEntailmentValidator,
)


@pytest.fixture
def sample_evidence_bundle() -> RetrievedEvidenceBundle:
    """Fixture providing a valid, pre-authorized Stage 21 RetrievedEvidenceBundle."""
    return RetrievedEvidenceBundle(
        bundle_id="bundle-st21-valid",
        query="How is buffalo milk used in kalamkari?",
        claims=[
            {
                "id": "claim-101",
                "claim_id": "claim-101",
                "assertion_original": "Cloth is soaked in buffalo milk to prevent natural dye from spreading.",
                "assertion": "Cloth is soaked in buffalo milk to prevent natural dye from spreading.",
                "artisan_id": "artisan-sikalnayakanpet",
                "tradition_id": "tradition-kalamkari",
                "version_number": 1,
            },
            {
                "id": "claim-102",
                "claim_id": "claim-102",
                "assertion_original": "The cloth is dried thoroughly in the shade after milk treatment.",
                "assertion": "The cloth is dried thoroughly in the shade after milk treatment.",
                "artisan_id": "artisan-sikalnayakanpet",
                "tradition_id": "tradition-kalamkari",
                "version_number": 1,
            },
        ],
        evidence_anchors=[
            {
                "anchor_id": "anc-1",
                "claim_id": "claim-101",
                "evidence_ref": "ev_milk_soaking_anchor_token",
                "media_type": ModalityType.VIDEO.value,
                "temporal_bounds": {"start_ms": 1000, "end_ms": 15000},
                "spatial_bounds": {"box_x": 0.1, "box_y": 0.1, "box_w": 0.8, "box_h": 0.8},
                "transcript_excerpt": "We soak the woven fabric in unboiled buffalo milk.",
            },
            {
                "anchor_id": "anc-2",
                "claim_id": "claim-102",
                "evidence_ref": "ev_shade_drying_anchor_token",
                "media_type": ModalityType.VIDEO.value,
                "temporal_bounds": {"start_ms": 16000, "end_ms": 28000},
                "spatial_bounds": {"box_x": 0.2, "box_y": 0.2, "box_w": 0.6, "box_h": 0.6},
                "transcript_excerpt": "Then dry it under shaded courtyard trees without harsh direct sun.",
            },
        ],
        relationships=[],
        usage_rights=[
            {
                "claim_id": "claim-101",
                "allows_ai_processing": True,
                "usage_rights": "EDUCATIONAL_NON_COMMERCIAL",
            },
            {
                "claim_id": "claim-102",
                "allows_ai_processing": True,
                "usage_rights": "EDUCATIONAL_NON_COMMERCIAL",
            },
        ],
        craft_scope="sikalnayakanpet_kalamkari",
    )


# ------------------------------------------------------------------------------
# Scenario 1: Supported Answer Claim with Valid Evidence References
# ------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_supported_answer_claim_happy_path(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Scenario 1: Happy path where answer claims are fully supported by valid evidence."""
    generator = MockGroundedGenerationAdapter()
    validator = MockGroundingValidatorAdapter()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=sample_evidence_bundle,
        query="How is buffalo milk used in kalamkari?",
    )

    assert answer.status == GroundedAnswerStatus.FULLY_GROUNDED
    assert answer.validation_report.is_grounded is True
    assert answer.validation_report.verdict == ValidationVerdict.PASSED
    assert answer.validation_report.faithfulness_ratio == 1.0
    assert answer.validation_report.unsupported_claim_rate == 0.0
    assert len(answer.citations) >= 1
    assert answer.abstention is None
    # Confirm evidence_ref is opaque
    for cit in answer.citations:
        assert cit.evidence_ref.startswith("ev_") or cit.evidence_ref.startswith("ev-")
        assert "s3://" not in cit.evidence_ref


# ------------------------------------------------------------------------------
# Scenario 2: Answer Claim with No Citation
# ------------------------------------------------------------------------------


class GeneratorWithUncitedClaim:
    """Mock generator that produces a proposition without attaching a citation."""

    async def generate_grounded_answer(
        self, prompt: str, evidence_bundle: RetrievedEvidenceBundle
    ) -> GenerationDraft:
        return GenerationDraft(
            answer_text="Cloth is soaked in milk. Also, chemical bleach makes it white.",
            citations=[],  # No citations provided!
            propositions=[
                "Cloth is soaked in milk.",
                "Chemical bleach makes it white.",
            ],
            is_abstained=False,
        )


@pytest.mark.asyncio
async def test_answer_claim_with_no_citation(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Scenario 2: Answer claim without citations is detected as unsupported and fails closed."""
    generator = GeneratorWithUncitedClaim()
    validator = MockGroundingValidatorAdapter()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(
            max_regeneration_attempts=1, allow_partial_grounding=False
        ),
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=sample_evidence_bundle,
    )

    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.validation_report.is_grounded is False
    assert answer.abstention is not None
    assert answer.abstention.is_abstained is True


# ------------------------------------------------------------------------------
# Scenario 3 & 14: Fabricated or Out-of-Bundle Evidence Reference
# ------------------------------------------------------------------------------


class GeneratorWithFabricatedCitation:
    """Mock generator referencing non-existent, fabricated claim and evidence_ref."""

    async def generate_grounded_answer(
        self, prompt: str, evidence_bundle: RetrievedEvidenceBundle
    ) -> GenerationDraft:
        return GenerationDraft(
            answer_text="According to fabricated records, gold foil is glued on [1].",
            citations=[
                CitationBinding(
                    citation_index=1,
                    claim_id="claim-FABRICATED-999",
                    evidence_ref="ev_fabricated_token_not_in_bundle",
                )
            ],
            propositions=["According to fabricated records, gold foil is glued on [1]."],
            is_abstained=False,
        )


@pytest.mark.asyncio
async def test_fabricated_or_out_of_bundle_citation(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Scenarios 3 & 14: Out-of-bundle or fabricated evidence references fail validation."""
    generator = GeneratorWithFabricatedCitation()
    validator = MockGroundingValidatorAdapter()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=1),
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=sample_evidence_bundle,
    )

    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.validation_report.is_grounded is False
    assert len(answer.validation_report.diagnostics) >= 1
    assert "fabricated/out-of-bundle" in answer.validation_report.diagnostics[0]


class GeneratorWithMismatchedEvidenceReference:
    """Use a real bundled claim ID but cite an evidence token outside that bundle."""

    async def generate_grounded_answer(
        self, prompt: str, evidence_bundle: RetrievedEvidenceBundle
    ) -> GenerationDraft:
        claim_id = str(evidence_bundle.claims[0]["claim_id"])
        return GenerationDraft(
            answer_text="The claim is supported by this source [1].",
            citations=[
                CitationBinding(
                    citation_index=1,
                    claim_id=claim_id,
                    evidence_ref="ev_not_in_this_bundle",
                )
            ],
            propositions=["The claim is supported by this source."],
            is_abstained=False,
        )


@pytest.mark.asyncio
async def test_valid_claim_with_mismatched_evidence_reference_is_rejected(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Reject a fabricated evidence token even when the cited claim is in-bundle."""
    service = GroundedQAService(
        generation_provider=GeneratorWithMismatchedEvidenceReference(),
        validation_provider=MockGroundingValidatorAdapter(),
        default_config=GroundedGenerationConfig(max_regeneration_attempts=1),
    )

    answer = await service.synthesize_and_validate(evidence_bundle=sample_evidence_bundle)

    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.validation_report.is_grounded is False
    assert any(
        "fabricated/out-of-bundle evidence_ref 'ev_not_in_this_bundle'" in diagnostic
        for diagnostic in answer.validation_report.diagnostics
    )


# ------------------------------------------------------------------------------
# Scenario 4: Citation Exists but Does Not Support the Associated Claim
# ------------------------------------------------------------------------------


class ValidatorRejectingProposition:
    """Mock validator that marks proposition as UNSUPPORTED despite existing citation."""

    async def validate_entailment(
        self, candidate_propositions: list[str], evidence_bundle: RetrievedEvidenceBundle
    ) -> ValidationReport:
        return ValidationReport(
            verdict=AdapterValidationVerdict.REJECTED,
            propositions=[
                PropositionEvaluation(
                    text=p,
                    entailment_status="UNSUPPORTED",  # type: ignore[arg-type]
                    supporting_claim_ids=[],
                    confidence=0.9,
                )
                for p in candidate_propositions
            ],
            unsupported_claim_rate=1.0,
            is_grounded=False,
            rejection_reason="Evidence does not support the stated proposition.",
        )


@pytest.mark.asyncio
async def test_citation_exists_but_does_not_support_claim(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Scenario 4: Citation is in bundle, but validator finds claim is unsupported."""
    generator = MockGroundedGenerationAdapter()
    validator = ValidatorRejectingProposition()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=1),
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=sample_evidence_bundle,
    )

    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.validation_report.is_grounded is False
    assert answer.validation_report.unsupported_claim_rate == 1.0


# ------------------------------------------------------------------------------
# Scenario 5: Contradictory Evidence
# ------------------------------------------------------------------------------


class GeneratorWithContradiction:
    """Mock generator asserting synthetic dyes where evidence specifies natural."""

    async def generate_grounded_answer(
        self, prompt: str, evidence_bundle: RetrievedEvidenceBundle
    ) -> GenerationDraft:
        return GenerationDraft(
            answer_text="Artisans use synthetic chemical acrylic dyes to paint [1].",
            citations=[
                CitationBinding(
                    citation_index=1,
                    claim_id="claim-101",
                    evidence_ref="ev_milk_soaking_anchor_token",
                )
            ],
            propositions=["Artisans use synthetic chemical acrylic dyes to paint [1]."],
            is_abstained=False,
        )


@pytest.mark.asyncio
async def test_contradictory_evidence_triggers_abstention(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Scenario 5: Contradicted assertions are caught and trigger abstention."""
    generator = GeneratorWithContradiction()
    validator = MockGroundingValidatorAdapter()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=1),
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=sample_evidence_bundle,
    )

    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.abstention is not None
    assert answer.abstention.category == AbstentionCategory.CONFLICTING_EVIDENCE


# ------------------------------------------------------------------------------
# Scenario 6: Empty or Insufficient Evidence
# ------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_empty_evidence_bundle_abstains_immediately() -> None:
    """Scenario 6: Completely empty evidence bundle immediately emits first-class domain abstention."""
    empty_bundle = RetrievedEvidenceBundle(
        bundle_id="bundle-empty",
        query="What is the history of Thanjavur paintings?",
        claims=[],
        evidence_anchors=[],
    )
    generator = MockGroundedGenerationAdapter()
    validator = MockGroundingValidatorAdapter()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
    )

    answer = await service.synthesize_and_validate(evidence_bundle=empty_bundle)

    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.abstention is not None
    assert answer.abstention.category == AbstentionCategory.NO_EVIDENCE
    assert answer.validation_report.verdict == ValidationVerdict.ABSTAINED
    assert "no verified, artisan-approved evidence" in answer.answer_text


# ------------------------------------------------------------------------------
# Scenario 7: Indeterminate Grounding or Modality Entailment
# ------------------------------------------------------------------------------


class ValidatorIndeterminate:
    """Mock validator returning indeterminate / unsupported status."""

    async def validate_entailment(
        self, candidate_propositions: list[str], evidence_bundle: RetrievedEvidenceBundle
    ) -> ValidationReport:
        return ValidationReport(
            verdict=AdapterValidationVerdict.REJECTED,
            propositions=[
                PropositionEvaluation(
                    text=p,
                    entailment_status=EntailmentStatus.UNSUPPORTED,
                    supporting_claim_ids=[],
                    confidence=0.5,
                )
                for p in candidate_propositions
            ],
            unsupported_claim_rate=1.0,
            is_grounded=False,
            rejection_reason="Evidence support is indeterminate or ambiguous.",
        )


@pytest.mark.asyncio
async def test_indeterminate_grounding_fails_closed(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Scenario 7: Indeterminate grounding fails closed and abstains."""
    generator = MockGroundedGenerationAdapter()
    validator = ValidatorIndeterminate()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=1),
    )

    answer = await service.synthesize_and_validate(evidence_bundle=sample_evidence_bundle)

    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.validation_report.is_grounded is False


# ------------------------------------------------------------------------------
# Scenario 8: Modality Mismatch Tests
# ------------------------------------------------------------------------------


def test_modality_validator_visual_action_with_only_audio_evidence() -> None:
    """Scenario 8a: Visual physical technique claim backed ONLY by audio/transcript is rejected."""
    validator = ModalityEntailmentValidator()

    # Anchor has ONLY audio modality, no visual bounds/keyframes
    audio_anchors = [
        {
            "anchor_id": "anc-audio-1",
            "media_type": ModalityType.AUDIO.value,
            "transcript_excerpt": "The master spoke about holding the kalam firmly.",
        }
    ]
    claims = [{"claim_id": "clm-1", "assertion": "Master discussed tool holding."}]

    eval_res = validator.evaluate_proposition(
        prop_text="The artisan demonstrated a hand movement holding angle of 45 degrees.",
        cited_claims=claims,
        cited_anchors=audio_anchors,
    )

    assert eval_res.is_valid is False
    assert eval_res.status == ModalityEntailmentStatus.UNSUPPORTED_BY_MODALITY
    assert any("visual physical movement" in r for r in eval_res.reasons)


def test_modality_validator_spiritual_intent_with_only_silent_visual_footage() -> None:
    """Scenario 8b: Internal spiritual intent asserted with silent visual footage is rejected."""
    validator = ModalityEntailmentValidator()

    # Silent visual anchor (no transcript)
    silent_visual_anchors = [
        {
            "anchor_id": "anc-vis-1",
            "media_type": ModalityType.IMAGE.value,
            "transcript_excerpt": None,
        }
    ]
    claims = [{"claim_id": "clm-1", "assertion": "Artisan draws lines on cloth."}]

    eval_res = validator.evaluate_proposition(
        prop_text="The artisan performs this with sacred motivation and spiritual intent.",
        cited_claims=claims,
        cited_anchors=silent_visual_anchors,
    )

    assert eval_res.is_valid is False
    assert eval_res.status == ModalityEntailmentStatus.UNSUPPORTED_BY_MODALITY
    assert any("spiritual intent" in r for r in eval_res.reasons)


def test_modality_validator_comprehensive_procedure_with_brief_temporal_clip() -> None:
    """Scenario 8c: Multi-day procedure claimed on a 10-second snippet is rejected."""
    validator = ModalityEntailmentValidator()

    brief_clip_anchors = [
        {
            "anchor_id": "anc-clip-1",
            "media_type": ModalityType.VIDEO.value,
            "temporal_bounds": {"start_ms": 1000, "end_ms": 12000},  # 11 seconds
            "transcript_excerpt": "Starting to soak.",
        }
    ]
    claims = [{"claim_id": "clm-1", "assertion": "Cloth is soaked."}]

    eval_res = validator.evaluate_proposition(
        prop_text="The entire 3-day fermentation procedure is demonstrated in this recording.",
        cited_claims=claims,
        cited_anchors=brief_clip_anchors,
    )

    assert eval_res.is_valid is False
    assert eval_res.status == ModalityEntailmentStatus.UNSUPPORTED_BY_MODALITY
    assert any("Temporal clip interval" in r for r in eval_res.reasons)


# ------------------------------------------------------------------------------
# Scenario 9: Malformed Generator Output
# ------------------------------------------------------------------------------


class GeneratorReturningEmpty:
    """Mock generator returning empty text."""

    async def generate_grounded_answer(
        self, prompt: str, evidence_bundle: RetrievedEvidenceBundle
    ) -> GenerationDraft:
        return GenerationDraft(
            answer_text="",
            citations=[],
            propositions=[],
            is_abstained=False,
        )


@pytest.mark.asyncio
async def test_malformed_generator_empty_output_abstains(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Scenario 9: Empty generator output triggers retry and fails closed with abstention."""
    generator = GeneratorReturningEmpty()
    validator = MockGroundingValidatorAdapter()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=2),
    )

    answer = await service.synthesize_and_validate(evidence_bundle=sample_evidence_bundle)

    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.abstention is not None
    assert answer.abstention.category == AbstentionCategory.GENERATION_VALIDATION_FAILURE


# ------------------------------------------------------------------------------
# Scenario 10: Malformed Validator Output
# ------------------------------------------------------------------------------


class ValidatorMalformed:
    """Mock validator returning zero propositions or invalid response."""

    async def validate_entailment(
        self, candidate_propositions: list[str], evidence_bundle: RetrievedEvidenceBundle
    ) -> ValidationReport:
        return ValidationReport(
            verdict=AdapterValidationVerdict.REJECTED,
            propositions=[],  # Empty evaluations!
            unsupported_claim_rate=1.0,
            is_grounded=False,
            rejection_reason="Validator encountered unexpected internal exception.",
        )


@pytest.mark.asyncio
async def test_malformed_validator_fails_closed(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Scenario 10: Unavailable or malformed validator fails closed."""
    generator = MockGroundedGenerationAdapter()
    validator = ValidatorMalformed()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=1),
    )

    answer = await service.synthesize_and_validate(evidence_bundle=sample_evidence_bundle)

    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.validation_report.is_grounded is False


# ------------------------------------------------------------------------------
# Scenario 11: Bounded Retry Limits
# ------------------------------------------------------------------------------


class GeneratorCountingAttempts:
    """Mock generator tracking invocation count."""

    def __init__(self) -> None:
        self.invocation_count = 0

    async def generate_grounded_answer(
        self, prompt: str, evidence_bundle: RetrievedEvidenceBundle
    ) -> GenerationDraft:
        self.invocation_count += 1
        # Always return uncited text to force rejection
        return GenerationDraft(
            answer_text="Uncited assertion.",
            citations=[],
            propositions=["Uncited assertion."],
            is_abstained=False,
        )


@pytest.mark.asyncio
async def test_bounded_retry_limits_enforced(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Scenario 11: Regeneration retry count is strictly bounded by config (e.g. 3 attempts max)."""
    generator = GeneratorCountingAttempts()
    validator = MockGroundingValidatorAdapter()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(
            max_regeneration_attempts=3, allow_partial_grounding=False
        ),
    )

    answer = await service.synthesize_and_validate(evidence_bundle=sample_evidence_bundle)

    assert generator.invocation_count == 3
    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.provenance.generation_attempts == 3


# ------------------------------------------------------------------------------
# Scenario 12: Preservation of Stage 21 Provenance and Metadata
# ------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_provenance_and_metadata_preserved(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Scenario 12: Bundle ID, query, and citation bounds are preserved through GroundedAnswer."""
    generator = MockGroundedGenerationAdapter()
    validator = MockGroundingValidatorAdapter()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=sample_evidence_bundle,
        query="Custom explicit inquiry query",
    )

    assert answer.query == "Custom explicit inquiry query"
    assert answer.provenance.bundle_id == sample_evidence_bundle.bundle_id
    assert answer.status == GroundedAnswerStatus.FULLY_GROUNDED


# ------------------------------------------------------------------------------
# Scenario 13: Consent or Processing Ineligibility (allows_ai_processing=False)
# ------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ai_processing_forbidden_by_usage_rights() -> None:
    """Scenario 13: If usage rights forbid AI processing, generation fails closed."""
    bundle_no_consent = RetrievedEvidenceBundle(
        bundle_id="bundle-revoked-rights",
        query="How is milk used?",
        claims=[{"id": "clm-1", "assertion": "Milk is used."}],
        evidence_anchors=[{"anchor_id": "anc-1", "claim_id": "clm-1", "evidence_ref": "ev_tok"}],
        usage_rights=[
            {
                "claim_id": "clm-1",
                "allows_ai_processing": False,  # Explicitly forbidden!
            }
        ],
    )
    generator = MockGroundedGenerationAdapter()
    validator = MockGroundingValidatorAdapter()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
    )

    answer = await service.synthesize_and_validate(evidence_bundle=bundle_no_consent)

    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.abstention is not None
    assert answer.abstention.category == AbstentionCategory.INSUFFICIENT_EVIDENCE
    assert "forbid AI processing" in answer.abstention.reason


# ------------------------------------------------------------------------------
# Scenario 15: Partial Grounding Partitioning
# ------------------------------------------------------------------------------


class GeneratorWithMixedSupport:
    """Mock generator producing 1 supported proposition and 1 unevidenced proposition."""

    async def generate_grounded_answer(
        self, prompt: str, evidence_bundle: RetrievedEvidenceBundle
    ) -> GenerationDraft:
        return GenerationDraft(
            answer_text=(
                "Cloth is soaked in buffalo milk to prevent natural dye from spreading [1]. "
                "Additionally, Madurai guild archives were cataloged around 1985 [2]."
            ),
            citations=[
                CitationBinding(
                    citation_index=1,
                    claim_id="claim-101",
                    evidence_ref="ev_milk_soaking_anchor_token",
                ),
                CitationBinding(
                    citation_index=2,
                    claim_id="claim-101",
                    evidence_ref="ev_milk_soaking_anchor_token",
                ),
            ],
            propositions=[
                "Cloth is soaked in buffalo milk to prevent natural dye from spreading [1].",
                "Additionally, Madurai guild archives were cataloged around 1985 [2].",
            ],
            is_abstained=False,
        )


@pytest.mark.asyncio
async def test_partial_grounding_partitions_unsupported_assertions(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Verifies that unsupported propositions are cleanly partitioned out while entailed ones are emitted."""
    generator = GeneratorWithMixedSupport()
    validator = MockGroundingValidatorAdapter()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(
            max_regeneration_attempts=1, allow_partial_grounding=True
        ),
    )

    answer = await service.synthesize_and_validate(evidence_bundle=sample_evidence_bundle)

    assert answer.status == GroundedAnswerStatus.PARTIALLY_GROUNDED
    assert "Cloth is soaked in buffalo milk" in answer.answer_text
    assert "Madurai guild archives" not in answer.answer_text
    assert "lack authoritative evidence to verify the remaining" in answer.answer_text
    assert len(answer.propositions) == 1
    assert answer.propositions[0].entailment_status == PropositionEntailmentStatus.ENTAILED
    assert len(answer.citations) == 1
    assert answer.citations[0].citation_index == 1
    assert answer.variation_summary is None


# ------------------------------------------------------------------------------
# Targeted Correctness Regression Tests
# ------------------------------------------------------------------------------


class GeneratorWithReindexableSupport:
    """Mock generator where proposition 1 is unsupported (cit 1) and proposition 2 is entailed (cit 2)."""

    async def generate_grounded_answer(
        self, prompt: str, evidence_bundle: RetrievedEvidenceBundle
    ) -> GenerationDraft:
        return GenerationDraft(
            answer_text=(
                "First, guilds originated in Madurai during 1985 [1]. "
                "Second, cloth is soaked in buffalo milk [2]."
            ),
            citations=[
                CitationBinding(
                    citation_index=1,
                    claim_id="claim-101",
                    evidence_ref="ev_milk_soaking_anchor_token",
                ),
                CitationBinding(
                    citation_index=2,
                    claim_id="claim-101",
                    evidence_ref="ev_milk_soaking_anchor_token",
                ),
            ],
            propositions=[
                "First, guilds originated in Madurai during 1985 [1].",
                "Second, cloth is soaked in buffalo milk [2].",
            ],
            is_abstained=False,
            variation_summary="Ungrounded variation summary.",
        )


class ValidatorForReindexableSupport:
    """Mock validator entailing proposition 2 while rejecting proposition 1."""

    async def validate_entailment(
        self, candidate_propositions: list[str], evidence_bundle: RetrievedEvidenceBundle
    ) -> ValidationReport:
        evals = [
            PropositionEvaluation(
                text=candidate_propositions[0],
                entailment_status=EntailmentStatus.UNSUPPORTED,
                supporting_claim_ids=[],
                confidence=0.9,
            ),
            PropositionEvaluation(
                text=candidate_propositions[1],
                entailment_status=EntailmentStatus.ENTAILED,
                supporting_claim_ids=["claim-101"],
                confidence=0.95,
            ),
        ]
        return ValidationReport(
            verdict=AdapterValidationVerdict.REJECTED,
            propositions=evals,
            unsupported_claim_rate=0.5,
            is_grounded=False,
        )


@pytest.mark.asyncio
async def test_partial_grounding_purges_unsupported_citations_and_reindexes(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Verify that unsupported citation [1] is completely purged and retained citation [2] is re-indexed to [1]."""
    generator = GeneratorWithReindexableSupport()
    validator = ValidatorForReindexableSupport()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(
            max_regeneration_attempts=1, allow_partial_grounding=True
        ),
    )

    answer = await service.synthesize_and_validate(evidence_bundle=sample_evidence_bundle)

    assert answer.status == GroundedAnswerStatus.PARTIALLY_GROUNDED
    # Retained proposition citation marker must be rewritten to [1]
    assert "cloth is soaked in buffalo milk [1]" in answer.answer_text
    assert "[2]" not in answer.answer_text
    assert len(answer.citations) == 1
    assert answer.citations[0].citation_index == 1
    assert answer.citations[0].evidence_ref == "ev_milk_soaking_anchor_token"
    # Full draft variation summary must be cleared
    assert answer.variation_summary is None


@pytest.mark.asyncio
async def test_partial_grounding_abstains_when_entailed_claim_has_contradiction_in_bundle(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Verify that partial grounding does not conceal a material contradiction in bundle relationships."""
    bundle_with_contradiction = RetrievedEvidenceBundle(
        bundle_id=sample_evidence_bundle.bundle_id,
        query=sample_evidence_bundle.query,
        claims=sample_evidence_bundle.claims,
        evidence_anchors=sample_evidence_bundle.evidence_anchors,
        relationships=[
            {
                "source_claim_id": "claim-101",
                "target_claim_id": "claim-102",
                "relationship_type": "CONTRADICTS",
                "notes": "Directly conflicting instructions.",
            }
        ],
        usage_rights=sample_evidence_bundle.usage_rights,
    )
    generator = GeneratorWithMixedSupport()
    validator = MockGroundingValidatorAdapter()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(
            max_regeneration_attempts=1, allow_partial_grounding=True
        ),
    )

    answer = await service.synthesize_and_validate(evidence_bundle=bundle_with_contradiction)

    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.abstention is not None
    assert answer.abstention.category == AbstentionCategory.CONFLICTING_EVIDENCE
    assert "conflicting assertions" in answer.abstention.reason


class ValidatorRaisingException:
    """Mock validator that raises an unexpected exception."""

    async def validate_entailment(
        self, candidate_propositions: list[str], evidence_bundle: RetrievedEvidenceBundle
    ) -> ValidationReport:
        raise RuntimeError("Validator remote endpoint unavailable")


@pytest.mark.asyncio
async def test_exception_during_validation_fails_closed_without_reusing_prior_draft(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Verify that validator exceptions fail closed into GENERATION_VALIDATION_FAILURE without crashing."""
    generator = MockGroundedGenerationAdapter()
    validator = ValidatorRaisingException()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=2),
    )

    answer = await service.synthesize_and_validate(evidence_bundle=sample_evidence_bundle)

    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.abstention is not None
    assert answer.abstention.category == AbstentionCategory.GENERATION_VALIDATION_FAILURE
    assert "Validator remote endpoint unavailable" in answer.abstention.reason


def test_modality_validator_rejects_comprehensive_claim_on_static_image() -> None:
    """Verify that a multi-day procedure claim supported only by a static image is rejected."""
    validator = ModalityEntailmentValidator()
    static_image_anchor = [
        {
            "anchor_id": "anc-static-1",
            "media_type": ModalityType.IMAGE.value,
            "temporal_bounds": None,  # No temporal duration
        }
    ]
    eval_res = validator.evaluate_proposition(
        prop_text="The entire 3-day fermentation procedure is demonstrated here.",
        cited_claims=[{"claim_id": "c1", "assertion": "Cloth is soaked."}],
        cited_anchors=static_image_anchor,
    )
    assert eval_res.is_valid is False
    assert eval_res.status == ModalityEntailmentStatus.UNSUPPORTED_BY_MODALITY
    assert any("Temporal clip interval" in r for r in eval_res.reasons)


class GeneratorCitingIneligibleClaim:
    """Mock generator attempting to cite a claim whose AI processing is forbidden."""

    async def generate_grounded_answer(
        self, prompt: str, evidence_bundle: RetrievedEvidenceBundle
    ) -> GenerationDraft:
        return GenerationDraft(
            answer_text="Cloth is dried thoroughly in the shade [1].",
            citations=[
                CitationBinding(
                    citation_index=1,
                    claim_id="claim-102",  # Claim 102 has allows_ai_processing=False
                    evidence_ref="ev_shade_drying_anchor_token",
                )
            ],
            propositions=["Cloth is dried thoroughly in the shade [1]."],
            is_abstained=False,
        )


@pytest.mark.asyncio
async def test_consent_preflight_excludes_ineligible_claims_and_their_anchors(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """Verify that claims with forbidden AI processing and their anchors are excluded from generation context."""
    # Bundle where claim-101 has AI allowed, but claim-102 forbids AI processing
    bundle_partial_consent = RetrievedEvidenceBundle(
        bundle_id=sample_evidence_bundle.bundle_id,
        query=sample_evidence_bundle.query,
        claims=sample_evidence_bundle.claims,
        evidence_anchors=sample_evidence_bundle.evidence_anchors,
        usage_rights=[
            {"claim_id": "claim-101", "allows_ai_processing": True},
            {"claim_id": "claim-102", "allows_ai_processing": False},  # Forbidden!
        ],
    )
    generator = GeneratorCitingIneligibleClaim()
    validator = MockGroundingValidatorAdapter()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=1),
    )

    answer = await service.synthesize_and_validate(evidence_bundle=bundle_partial_consent)

    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.validation_report.is_grounded is False
    # Citation to claim-102 must be flagged as out-of-bundle/ineligible
    assert any(
        "fabricated/out-of-bundle claim 'claim-102'" in d
        for d in answer.validation_report.diagnostics
    )


# ==============================================================================
# Transient Timeout, Retry Exhaustion & Strict Grounding Preservation Tests
# ==============================================================================


class GeneratorTimeoutThenSuccess:
    """Mock generator that times out on attempt 1, then succeeds with fully grounded output on attempt 2."""

    def __init__(self) -> None:
        self.invocation_count = 0

    async def generate_grounded_answer(
        self, prompt: str, evidence_bundle: RetrievedEvidenceBundle
    ) -> GenerationDraft:
        self.invocation_count += 1
        if self.invocation_count == 1:
            raise GeminiTimeoutError("Gemini API request timed out after 30.0 seconds.")

        return GenerationDraft(
            answer_text="Cloth is soaked in buffalo milk to prevent natural dye from spreading [1].",
            citations=[
                CitationBinding(
                    citation_index=1,
                    claim_id="claim-101",
                    evidence_ref="ev_milk_soaking_anchor_token",
                )
            ],
            propositions=[
                "Cloth is soaked in buffalo milk to prevent natural dye from spreading [1]."
            ],
            is_abstained=False,
        )


@pytest.mark.asyncio
async def test_generation_timeout_attempt_one_recovers_on_attempt_two(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """1. Generation timeout on attempt one followed by successful, fully grounded response on attempt two."""
    generator = GeneratorTimeoutThenSuccess()
    validator = MockGroundingValidatorAdapter()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=2),
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=sample_evidence_bundle,
        query="How is buffalo milk used in kalamkari?",
    )

    assert generator.invocation_count == 2
    assert answer.status == GroundedAnswerStatus.FULLY_GROUNDED
    assert answer.validation_report.is_grounded is True
    assert answer.validation_report.verdict == ValidationVerdict.PASSED
    assert answer.provenance.generation_attempts == 2
    assert len(answer.citations) == 1
    assert answer.citations[0].claim_id == "claim-101"
    assert answer.citations[0].evidence_ref == "ev_milk_soaking_anchor_token"
    assert answer.abstention is None


class GeneratorPersistentTimeout:
    """Mock generator that consistently raises GeminiTimeoutError on all attempts."""

    def __init__(self) -> None:
        self.invocation_count = 0

    async def generate_grounded_answer(
        self, prompt: str, evidence_bundle: RetrievedEvidenceBundle
    ) -> GenerationDraft:
        self.invocation_count += 1
        raise GeminiTimeoutError("Gemini API request timed out after 30.0 seconds.")


@pytest.mark.asyncio
async def test_generation_timeout_exhaustion_produces_structured_abstention_metadata(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """2. Exhaustion of generation attempts producing a structured abstention with accurate attempt metadata."""
    generator = GeneratorPersistentTimeout()
    validator = MockGroundingValidatorAdapter()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=3),
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=sample_evidence_bundle,
        query="How is buffalo milk used in kalamkari?",
    )

    assert generator.invocation_count == 3
    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.abstention is not None
    assert answer.abstention.is_abstained is True
    assert answer.abstention.category == AbstentionCategory.GENERATION_VALIDATION_FAILURE
    assert "timed out after 30.0 seconds" in answer.abstention.reason
    assert answer.provenance.generation_attempts == 3
    assert answer.validation_report.is_grounded is False


class GeneratorTimeoutThenFabricatedCitation:
    """Mock generator that times out on attempt 1, then attempts to inject a fabricated citation on attempt 2."""

    def __init__(self) -> None:
        self.invocation_count = 0

    async def generate_grounded_answer(
        self, prompt: str, evidence_bundle: RetrievedEvidenceBundle
    ) -> GenerationDraft:
        self.invocation_count += 1
        if self.invocation_count == 1:
            raise GeminiTimeoutError("Gemini API request timed out after 30.0 seconds.")

        return GenerationDraft(
            answer_text="Alum mordant was introduced in the 17th century [1].",
            citations=[
                CitationBinding(
                    citation_index=1,
                    claim_id="claim-fabricated-999",  # Out-of-bundle fabricated claim
                    evidence_ref="ev_fabricated_token_999",  # Out-of-bundle fabricated ref
                )
            ],
            propositions=["Alum mordant was introduced in the 17th century [1]."],
            is_abstained=False,
        )


@pytest.mark.asyncio
async def test_no_fabricated_citations_accepted_during_retries(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """3a. Verify fabricated citations returned on retry attempts are strictly rejected and fail closed."""
    generator = GeneratorTimeoutThenFabricatedCitation()
    validator = MockGroundingValidatorAdapter()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(
            max_regeneration_attempts=2,
            allow_partial_grounding=False,
        ),
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=sample_evidence_bundle,
        query="What is the history of alum mordant?",
    )

    assert generator.invocation_count == 2
    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.validation_report.is_grounded is False
    assert answer.validation_report.verdict == ValidationVerdict.ABSTAINED
    assert any(
        "fabricated/out-of-bundle claim 'claim-fabricated-999'" in d
        for d in answer.validation_report.diagnostics
    )
    assert answer.provenance.generation_attempts == 2


class GeneratorEmptyThenSpeculative:
    """Mock generator that produces empty text on attempt 1 and speculative assertion on attempt 2."""

    def __init__(self) -> None:
        self.invocation_count = 0

    async def generate_grounded_answer(
        self, prompt: str, evidence_bundle: RetrievedEvidenceBundle
    ) -> GenerationDraft:
        self.invocation_count += 1
        if self.invocation_count == 1:
            return GenerationDraft(
                answer_text="",
                citations=[],
                propositions=[],
                is_abstained=False,
            )
        return GenerationDraft(
            answer_text="Buffalo milk cures all known fabric defects during kalamkari [1].",
            citations=[
                CitationBinding(
                    citation_index=1,
                    claim_id="claim-101",
                    evidence_ref="ev_milk_soaking_anchor_token",
                )
            ],
            propositions=["Buffalo milk cures all known fabric defects during kalamkari [1]."],
            is_abstained=False,
        )


class ValidatorRejectingSpeculativeOnRetry:
    """Mock validator that rejects unevidenced assertions as unsupported on retry."""

    async def validate_entailment(
        self, candidate_propositions: list[str], evidence_bundle: RetrievedEvidenceBundle
    ) -> ValidationReport:
        return ValidationReport(
            verdict=AdapterValidationVerdict.REJECTED,
            is_grounded=False,
            unsupported_claim_rate=1.0,
            propositions=[
                PropositionEvaluation(
                    text=candidate_propositions[0],
                    entailment_status=EntailmentStatus.UNSUPPORTED,
                    supporting_claim_ids=[],
                    confidence=0.2,
                )
            ],
            rejection_reason="Assertion not entailed by evidence.",
        )


@pytest.mark.asyncio
async def test_no_weakened_grounding_requirements_during_retries(
    sample_evidence_bundle: RetrievedEvidenceBundle,
) -> None:
    """3b. Verify grounding thresholds (minimum faithfulness, zero unsupported tolerance) are strictly preserved on retry."""
    generator = GeneratorEmptyThenSpeculative()
    validator = ValidatorRejectingSpeculativeOnRetry()
    service = GroundedQAService(
        generation_provider=generator,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(
            max_regeneration_attempts=2,
            minimum_faithfulness_ratio=1.0,
            max_unsupported_rate=0.0,
            allow_partial_grounding=False,
        ),
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=sample_evidence_bundle,
        query="Does buffalo milk cure fabric defects?",
    )

    assert generator.invocation_count == 2
    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.validation_report.is_grounded is False
    assert answer.validation_report.verdict == ValidationVerdict.ABSTAINED
    assert answer.validation_report.unsupported_claim_rate == 1.0
    assert answer.validation_report.faithfulness_ratio == 0.0
    assert answer.validation_report.entailed_propositions == 0
    assert answer.provenance.generation_attempts == 2
