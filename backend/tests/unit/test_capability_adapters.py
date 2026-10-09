"""Unit and contract tests for Phase 9 capability adapters (Stage 13).

Validates:
1. All eight adapters conform to their @runtime_checkable Protocol interfaces.
2. Zero vendor SDK leakage: adapters operate purely in Python.
3. Deterministic execution: identical inputs produce identical outputs.
4. Output contracts: shapes, types, normalizations, and metadata.
5. Epistemic invariants:
   - Candidate claims strictly have status="CANDIDATE" (never automatically canonical).
   - Empty evidence bundles trigger first-class domain abstention.
   - Grounding validation fails closed on unentailed propositions.
   - Vernacular craft terms are preserved across translations.
   - Transliterations support ISO 15919, learner phonetic, and canonical entity schemes.
"""

import math

import pytest

from app.adapters.embeddings import MockEmbeddingAdapter
from app.adapters.extraction import MockExtractionAdapter
from app.adapters.generation import MockGroundedGenerationAdapter
from app.adapters.interfaces import (
    AbstentionCategory,
    CandidateClaimDraft,
    EmbeddingProvider,
    EntailmentStatus,
    ExtractionProvider,
    GroundedGenerationProvider,
    GroundingValidatorProvider,
    KeyframeData,
    RerankerCandidate,
    RerankerProvider,
    RetrievedEvidenceBundle,
    SpeechToTextProvider,
    TranscriptResult,
    TranslationProvider,
    TransliterationProvider,
    TransliterationScheme,
    ValidationVerdict,
)
from app.adapters.reranker import MockRerankerAdapter
from app.adapters.stt import MockSpeechToTextAdapter
from app.adapters.translation import MockTranslationAdapter
from app.adapters.transliteration import MockTransliterationAdapter
from app.adapters.validation import MockGroundingValidatorAdapter

# ==============================================================================
# 1. Speech-to-Text Adapter Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_stt_adapter_implements_protocol() -> None:
    """Verify MockSpeechToTextAdapter satisfies SpeechToTextProvider protocol."""
    adapter = MockSpeechToTextAdapter()
    assert isinstance(adapter, SpeechToTextProvider)


@pytest.mark.asyncio
async def test_stt_adapter_deterministic_transcription() -> None:
    """Verify transcription produces deterministic timestamped segments and words."""
    adapter = MockSpeechToTextAdapter()
    audio = b"dummy_pcm_audio_bytes_for_testing" * 100

    result1 = await adapter.transcribe(audio, language="ta")
    result2 = await adapter.transcribe(audio, language="ta")

    assert isinstance(result1, TranscriptResult)
    assert result1.full_text == result2.full_text
    assert len(result1.segments) == len(result2.segments)
    assert len(result1.words) == len(result2.words)
    assert result1.detected_language == "ta"

    # Invariants on timestamps
    for seg in result1.segments:
        assert seg.start_ms <= seg.end_ms
        assert seg.confidence > 0.0

    for word in result1.words:
        assert word.start_ms <= word.end_ms
        assert word.confidence > 0.0

    assert result1.trace is not None
    assert result1.trace.capability == "speech_to_text"


@pytest.mark.asyncio
async def test_stt_adapter_glossary_integration() -> None:
    """Verify glossary terms are incorporated when provided."""
    adapter = MockSpeechToTextAdapter()
    audio = b"audio_bytes" * 50
    glossary = ["கலம்சாரி", "சாயங்கள்"]

    result = await adapter.transcribe(audio, language="ta", glossary=glossary)
    assert "கலம்சாரி" in result.full_text
    assert "சாயங்கள்" in result.full_text


# ==============================================================================
# 2. Embedding Adapter Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_embedding_adapter_implements_protocol() -> None:
    """Verify MockEmbeddingAdapter satisfies EmbeddingProvider protocol."""
    adapter = MockEmbeddingAdapter(dimension=1024)
    assert isinstance(adapter, EmbeddingProvider)


@pytest.mark.asyncio
async def test_embedding_adapter_vectors_normalized_and_deterministic() -> None:
    """Verify embeddings are deterministic and L2 unit-normalized to length 1.0."""
    adapter = MockEmbeddingAdapter(dimension=1024)
    text1 = "Natural mordant boiling in brass vessel"
    text2 = "Hand-drawn Kalamkari motifs using bamboo pen"

    vectors = await adapter.embed_texts([text1, text2])
    assert len(vectors) == 2
    assert len(vectors[0]) == 1024
    assert len(vectors[1]) == 1024

    # Verify L2 normalization: sum(x^2) == 1.0
    for vec in vectors:
        norm = math.sqrt(sum(x * x for x in vec))
        assert abs(norm - 1.0) < 1e-4

    # Determinism: identical text produces identical vector
    repeat_vectors = await adapter.embed_texts([text1])
    assert vectors[0] == repeat_vectors[0]

    # Distinct texts produce distinct vectors
    assert vectors[0] != vectors[1]


@pytest.mark.asyncio
async def test_embedding_adapter_result_metadata() -> None:
    """Verify embed_result provides dimension, token counts, and execution trace."""
    adapter = MockEmbeddingAdapter(dimension=512)
    res = await adapter.embed_result(["Short text", "Another longer craft text description"])
    assert res.dimension == 512
    assert len(res.token_counts) == 2
    assert res.trace is not None
    assert res.trace.capability == "embedding"
    assert res.trace.cost_telemetry.input_tokens > 0


# ==============================================================================
# 3. Reranker Adapter Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_reranker_adapter_implements_protocol() -> None:
    """Verify MockRerankerAdapter satisfies RerankerProvider protocol."""
    adapter = MockRerankerAdapter()
    assert isinstance(adapter, RerankerProvider)


@pytest.mark.asyncio
async def test_reranker_scores_bounded_and_discriminate_relevance() -> None:
    """Verify reranker returns scores in [0.0, 1.0] and prefers relevant passages."""
    adapter = MockRerankerAdapter()
    query = "alum mordant boiling"
    candidate_relevant = "The artisan prepares an alum mordant by boiling in copper pot."
    candidate_irrelevant = "Weaving silk sarees on wooden frame loom without any dye."

    scores = await adapter.rerank(query, [candidate_relevant, candidate_irrelevant])
    assert len(scores) == 2
    for s in scores:
        assert 0.0 <= s <= 1.0

    # Relevant candidate must score strictly higher
    assert scores[0] > scores[1]


@pytest.mark.asyncio
async def test_reranker_candidates_ordering() -> None:
    """Verify rerank_candidates sorts by relevance rank with execution trace."""
    adapter = MockRerankerAdapter()
    query = "bamboo kalam pen"
    candidates = [
        RerankerCandidate(candidate_id="c1", text="Iron jaggery fermented solution"),
        RerankerCandidate(candidate_id="c2", text="Drawing with bamboo kalam pen on cotton"),
    ]

    result = await adapter.rerank_candidates(query, candidates)
    assert len(result.ranked_results) == 2
    # c2 is more relevant, should be rank 1
    assert result.ranked_results[0].candidate_id == "c2"
    assert result.ranked_results[0].rank == 1
    assert result.ranked_results[1].candidate_id == "c1"
    assert result.ranked_results[1].rank == 2
    assert result.trace is not None
    assert result.trace.capability == "reranker"


# ==============================================================================
# 4. Multimodal Extraction Adapter Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_extraction_adapter_implements_protocol() -> None:
    """Verify MockExtractionAdapter satisfies ExtractionProvider protocol."""
    adapter = MockExtractionAdapter()
    assert isinstance(adapter, ExtractionProvider)


@pytest.mark.asyncio
async def test_extraction_strictly_produces_candidates() -> None:
    """Verify candidate claim drafts strictly retain status='CANDIDATE' (never canonical)."""
    adapter = MockExtractionAdapter()
    transcript = "The artisan uses an alum mordant to fix red dye. Then a bamboo pen is dipped in iron solution."
    keyframes = [
        KeyframeData(keyframe_id="kf-1", timestamp_ms=1200, s3_key="vault/kf-1.jpg"),
        KeyframeData(keyframe_id="kf-2", timestamp_ms=4500, s3_key="vault/kf-2.jpg"),
    ]

    drafts = await adapter.extract_candidate_claims(transcript, keyframes)
    assert len(drafts) >= 1
    for d in drafts:
        assert isinstance(d, CandidateClaimDraft)
        # Constitutional Invariant: Candidate != Canonical Knowledge
        assert d.status == "CANDIDATE"
        assert d.trace is not None
        assert d.trace.capability == "extraction"
        if d.temporal_bounds:
            assert d.temporal_bounds[0] <= d.temporal_bounds[1]

    # Verify extracted craft keywords
    mordant_draft = next(d for d in drafts if "alum" in d.claim_text.lower())
    assert "alum" in mordant_draft.materials or "mordant" in mordant_draft.materials


# ==============================================================================
# 5. Grounded Generation Adapter Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_grounded_generation_implements_protocol() -> None:
    """Verify MockGroundedGenerationAdapter satisfies GroundedGenerationProvider protocol."""
    adapter = MockGroundedGenerationAdapter()
    assert isinstance(adapter, GroundedGenerationProvider)


@pytest.mark.asyncio
async def test_grounded_generation_abstention_on_empty_evidence() -> None:
    """Verify generation emits first-class domain abstention when evidence bundle is empty."""
    adapter = MockGroundedGenerationAdapter()
    empty_bundle = RetrievedEvidenceBundle(
        query="What is the chemical formulation of modern synthetic dyes?",
        claims=[],
    )

    draft = await adapter.generate_grounded_answer("test prompt", empty_bundle)
    assert draft.is_abstained is True
    assert draft.abstention_category == AbstentionCategory.NO_EVIDENCE
    assert draft.abstention_reason is not None
    assert len(draft.citations) == 0
    assert len(draft.propositions) == 0
    assert "abstains" in draft.answer_text.lower()


@pytest.mark.asyncio
async def test_grounded_generation_with_evidence_and_citations() -> None:
    """Verify generation synthesizes answer bounded by evidence with citation bindings."""
    adapter = MockGroundedGenerationAdapter()
    bundle = RetrievedEvidenceBundle(
        query="How is red dye fixed in Kalamkari?",
        claims=[
            {
                "id": "claim-001",
                "assertion_original": "Boiling fabric with chay root and alum mordant creates vibrant red.",
            }
        ],
        evidence_anchors=[
            {
                "claim_id": "claim-001",
                "evidence_ref": "token-ev-9988",
            }
        ],
        relationships=[{"relationship_type": "VARIES_FROM", "target_claim_id": "claim-002"}],
    )

    draft = await adapter.generate_grounded_answer("Explain red dye fixing", bundle)
    assert draft.is_abstained is False
    assert len(draft.citations) == 1
    assert draft.citations[0].claim_id == "claim-001"
    assert draft.citations[0].evidence_ref == "token-ev-9988"
    assert len(draft.propositions) == 1
    assert "[1]" in draft.answer_text
    # Multi-artisan variation preserved
    assert draft.variation_summary is not None
    assert "variations" in draft.variation_summary.lower()


# ==============================================================================
# 6. Grounding Validator Adapter Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_grounding_validator_implements_protocol() -> None:
    """Verify MockGroundingValidatorAdapter satisfies GroundingValidatorProvider protocol."""
    adapter = MockGroundingValidatorAdapter()
    assert isinstance(adapter, GroundingValidatorProvider)


@pytest.mark.asyncio
async def test_grounding_validator_passes_entailed_propositions() -> None:
    """Verify validator passes report when propositions are supported by claims."""
    adapter = MockGroundingValidatorAdapter()
    bundle = RetrievedEvidenceBundle(
        query="Kalamkari dye",
        claims=[{"id": "c1", "assertion_original": "Alum mordant is boiled with chay root."}],
    )
    propositions = ["Alum mordant is boiled with chay root."]

    report = await adapter.validate_entailment(propositions, bundle)
    assert report.verdict == ValidationVerdict.PASSED
    assert report.is_grounded is True
    assert report.unsupported_claim_rate == 0.0
    assert report.rejection_reason is None
    assert len(report.propositions) == 1
    assert report.propositions[0].entailment_status == EntailmentStatus.ENTAILED
    assert "c1" in report.propositions[0].supporting_claim_ids


@pytest.mark.asyncio
async def test_grounding_validator_rejects_unsupported_or_contradicted() -> None:
    """Verify validator rejects ungrounded or contradicted propositions."""
    adapter = MockGroundingValidatorAdapter()
    bundle = RetrievedEvidenceBundle(
        query="Kalamkari dye",
        claims=[{"id": "c1", "assertion_original": "Natural mordant boiling."}],
    )
    propositions = [
        "Natural mordant boiling.",
        "Fabric is bleached using synthetic chemical chlorine.",  # Unsupported
        "This is a fabricated statement.",  # Contradicted
    ]

    report = await adapter.validate_entailment(propositions, bundle)
    assert report.verdict == ValidationVerdict.REJECTED
    assert report.is_grounded is False
    assert report.unsupported_claim_rate > 0.0
    assert report.rejection_reason is not None


# ==============================================================================
# 7. Translation Adapter Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_translation_adapter_implements_protocol() -> None:
    """Verify MockTranslationAdapter satisfies TranslationProvider protocol."""
    adapter = MockTranslationAdapter()
    assert isinstance(adapter, TranslationProvider)


@pytest.mark.asyncio
async def test_translation_preserves_vernacular_terms() -> None:
    """Verify translation preserves registered vernacular terms without erasing them."""
    adapter = MockTranslationAdapter()
    text = "இயற்கை சாயங்கள் மற்றும் கலம்சாரி"

    # Preserving vernacular term 'கலம்சாரி'
    res = await adapter.translate_with_verification(
        text,
        source_lang="ta",
        target_lang="en",
        preserved_terms=["கலம்சாரி"],
    )

    assert res.preserved_terms_verified is True
    assert "கலம்சாரி" in res.translated_text
    assert len(res.missing_preserved_terms) == 0


@pytest.mark.asyncio
async def test_translation_identity_on_same_language() -> None:
    """Verify translation returns text unchanged when source and target match."""
    adapter = MockTranslationAdapter()
    text = "Traditional Kalamkari craft"
    out = await adapter.translate(text, source_lang="en", target_lang="en")
    assert out == text


# ==============================================================================
# 8. Transliteration Adapter Tests
# ==============================================================================


@pytest.mark.asyncio
async def test_transliteration_adapter_implements_protocol() -> None:
    """Verify MockTransliterationAdapter satisfies TransliterationProvider protocol."""
    adapter = MockTransliterationAdapter()
    assert isinstance(adapter, TransliterationProvider)


@pytest.mark.asyncio
async def test_transliteration_schemes() -> None:
    """Verify transliteration generates appropriate representations for each scheme."""
    adapter = MockTransliterationAdapter()
    term = "கலம்"

    # ISO 15919
    iso_res = await adapter.transliterate_result(term, "ta", TransliterationScheme.ISO_15919)
    assert iso_res.transliterated_text == "kalam"
    assert iso_res.scheme == TransliterationScheme.ISO_15919

    # Learner Phonetic
    learner_res = await adapter.transliterate_result(
        term, "ta", TransliterationScheme.LEARNER_PHONETIC
    )
    assert learner_res.transliterated_text == "kalam"

    # Canonical Entity
    entity_res = await adapter.transliterate_result(
        term, "ta", TransliterationScheme.CANONICAL_ENTITY
    )
    assert "Pen" in (entity_res.canonical_term or "")

    # Multi-term phrase
    phrase_iso = await adapter.transliterate("சாயங்கள் தஞ்சாவூர்", "ta", TransliterationScheme.ISO_15919)
    assert "cāyaṅkaḷ" in phrase_iso
    assert "tañcāvūr" in phrase_iso
