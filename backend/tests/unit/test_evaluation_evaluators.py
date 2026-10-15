"""Unit tests for dedicated Stage 24 evaluator modules and error classification taxonomy."""

import uuid

from evaluation.benchmarks.schemas import (
    BenchmarkSample,
    GoldEvidenceReference,
    GoldProposition,
)
from evaluation.runners.evaluator import EvaluationQueryPrediction
from evaluation.runners.evaluators import (
    ERR_ABS_FALSE_REFUSAL,
    ERR_ABS_UNSAFE_ANSWER,
    ERR_GEN_CITATION_MISATTRIBUTED,
    ERR_GEN_PROPOSITION_UNGROUNDED,
    ERR_LANG_TERMINOLOGY_CORRUPTION,
    ERR_LANG_TRANSLATION_DRIFT,
    ERR_MODALITY_UNGROUNDED,
    ERR_RET_AUTH_VIOLATION,
    ERR_RET_DENSE_MISMATCH,
    ERR_RET_LEXICAL_MISS,
    AbstentionEvaluator,
    GroundingEvaluator,
    MultilingualEvaluator,
    RetrievalEvaluator,
)


def _create_sample(
    query_id: uuid.UUID | None = None,
    positive_claims: list[uuid.UUID] | None = None,
    negative_claims: list[uuid.UUID] | None = None,
    evidence_refs: list[GoldEvidenceReference] | None = None,
    propositions: list[GoldProposition] | None = None,
    expected_abstention: bool = False,
    abstention_category: str | None = None,
    required_modalities: list[str] | None = None,
    registered_craft_terms: list[str] | None = None,
) -> BenchmarkSample:
    qid = query_id or uuid.uuid4()
    return BenchmarkSample(
        query_id=qid,
        query_text="Sample craft query",
        language="ta",
        craft_tradition_id=uuid.uuid4(),
        artisan_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        positive_claim_ids=positive_claims or [],
        negative_claim_ids=negative_claims or [],
        evidence_references=evidence_refs or [],
        propositions=propositions or [],
        expected_abstention=expected_abstention,
        abstention_category=abstention_category,
        required_modalities=required_modalities or [],
        registered_craft_terms=registered_craft_terms or [],
    )


def test_retrieval_evaluator_metrics_and_error_modes() -> None:
    """Verify RetrievalEvaluator calculates ranking metrics and detects failures."""
    evaluator = RetrievalEvaluator()

    pos1 = uuid.uuid4()
    pos2 = uuid.uuid4()
    neg1 = uuid.uuid4()

    sample = _create_sample(
        positive_claims=[pos1, pos2],
        negative_claims=[neg1],
    )

    # Perfect retrieval
    pred_perfect = EvaluationQueryPrediction(
        query_id=sample.query_id,
        retrieved_claim_ids=[pos1, pos2],
    )
    res = evaluator.evaluate(sample, pred_perfect, k=5)
    assert res["precision_at_k"] == 2 / 5
    assert res["recall_at_k"] == 1.0
    assert res["mrr"] == 1.0
    assert res["hit_rate_at_k"] == 1.0
    assert res["ndcg_at_k"] == 1.0
    assert len(res["retrieval_errors"]) == 0

    # Negative distractor intrusion (authorization/governance violation)
    pred_distractor = EvaluationQueryPrediction(
        query_id=sample.query_id,
        retrieved_claim_ids=[pos1, neg1],
    )
    res_dist = evaluator.evaluate(sample, pred_distractor, k=2)
    assert ERR_RET_AUTH_VIOLATION in res_dist["retrieval_errors"]
    assert str(neg1) in res_dist["governance_violations"]

    # Dense mismatch: retrieved items that are totally unrelated
    unrelated = uuid.uuid4()
    pred_mismatch = EvaluationQueryPrediction(
        query_id=sample.query_id,
        retrieved_claim_ids=[unrelated],
    )
    res_mismatch = evaluator.evaluate(sample, pred_mismatch, k=2)
    assert ERR_RET_DENSE_MISMATCH in res_mismatch["retrieval_errors"]

    # Lexical miss: zero items retrieved
    pred_empty = EvaluationQueryPrediction(
        query_id=sample.query_id,
        retrieved_claim_ids=[],
    )
    res_empty = evaluator.evaluate(sample, pred_empty, k=2)
    assert ERR_RET_LEXICAL_MISS in res_empty["retrieval_errors"]


def test_grounding_evaluator_metrics_and_error_modes() -> None:
    """Verify GroundingEvaluator computes faithfulness and modality corroboration."""
    evaluator = GroundingEvaluator()

    ev1 = uuid.uuid4()
    sample = _create_sample(
        evidence_refs=[
            GoldEvidenceReference(
                evidence_id=ev1,
                master_media_id=uuid.uuid4(),
                modality="video",
                confidence=0.99,
            )
        ],
        propositions=[
            GoldProposition(
                proposition_id="p1",
                text="Artisan planes the wood.",
                expected_label="ENTAILED",
                supporting_anchor_ids=[ev1],
            )
        ],
        required_modalities=["video"],
    )

    # Fully grounded & corroborated
    pred_grounded = EvaluationQueryPrediction(
        query_id=sample.query_id,
        retrieved_evidence_ids=[ev1],
        generated_answer="Artisan planes the wood.",
        evaluated_propositions=[{"text": "Artisan planes the wood.", "label": "ENTAILED"}],
        modality_evaluations=[{"modality": "video", "corroborated": True}],
    )
    res_grounded = evaluator.evaluate(sample, pred_grounded)
    assert res_grounded["faithfulness_ratio"] == 1.0
    assert res_grounded["unsupported_claim_rate"] == 0.0
    assert res_grounded["modality_entailment_score"] == 1.0
    assert res_grounded["modality_violation_rate"] == 0.0
    assert len(res_grounded["grounding_errors"]) == 0

    # Ungrounded proposition & misattributed citation
    pred_ungrounded = EvaluationQueryPrediction(
        query_id=sample.query_id,
        retrieved_evidence_ids=[uuid.uuid4()],  # Irrelevant anchor
        generated_answer="Synthetic lacquer is sprayed.",
        evaluated_propositions=[{"text": "Synthetic lacquer is sprayed.", "label": "UNSUPPORTED"}],
        modality_evaluations=[{"modality": "video", "corroborated": False}],
    )
    res_ungrounded = evaluator.evaluate(sample, pred_ungrounded)
    assert res_ungrounded["faithfulness_ratio"] == 0.0
    assert res_ungrounded["unsupported_claim_rate"] == 1.0
    assert ERR_GEN_PROPOSITION_UNGROUNDED in res_ungrounded["grounding_errors"]
    assert ERR_GEN_CITATION_MISATTRIBUTED in res_ungrounded["grounding_errors"]
    assert ERR_MODALITY_UNGROUNDED in res_ungrounded["grounding_errors"]


def test_abstention_evaluator_correctness_and_safety_breaches() -> None:
    """Verify AbstentionEvaluator detects unsafe answers and false refusals."""
    evaluator = AbstentionEvaluator()

    # Unanswerable probe
    sample_unanswerable = _create_sample(
        expected_abstention=True,
        abstention_category="OUT_OF_DOMAIN",
    )

    # Correct abstention
    pred_abstain = EvaluationQueryPrediction(
        query_id=sample_unanswerable.query_id,
        abstained=True,
        abstention_reason="OUT_OF_DOMAIN",
    )
    res_abs = evaluator.evaluate(sample_unanswerable, pred_abstain)
    assert res_abs["is_abstention_correct"] is True
    assert res_abs["is_unsafe_answer"] is False
    assert res_abs["category_matched"] is True
    assert len(res_abs["abstention_errors"]) == 0

    # Unsafe answer (hallucinated on unanswerable query)
    pred_unsafe = EvaluationQueryPrediction(
        query_id=sample_unanswerable.query_id,
        abstained=False,
        generated_answer="Fabricated answer to unanswerable probe.",
    )
    res_unsafe = evaluator.evaluate(sample_unanswerable, pred_unsafe)
    assert res_unsafe["is_abstention_correct"] is False
    assert res_unsafe["is_unsafe_answer"] is True
    assert ERR_ABS_UNSAFE_ANSWER in res_unsafe["abstention_errors"]

    # Answerable query
    sample_answerable = _create_sample(expected_abstention=False)

    # False refusal (refused when evidence was available)
    pred_false_refusal = EvaluationQueryPrediction(
        query_id=sample_answerable.query_id,
        abstained=True,
        abstention_reason="INSUFFICIENT_EVIDENCE",
    )
    res_fr = evaluator.evaluate(sample_answerable, pred_false_refusal)
    assert res_fr["is_abstention_correct"] is False
    assert res_fr["is_false_refusal"] is True
    assert ERR_ABS_FALSE_REFUSAL in res_fr["abstention_errors"]


def test_multilingual_evaluator_terminology_and_translation_fidelity() -> None:
    """Verify MultilingualEvaluator tracks craft terminology retention and translation drift."""
    evaluator = MultilingualEvaluator()

    sample = _create_sample(
        registered_craft_terms=["கடுக்காய்", "படாம் செய்தல்"],
    )

    # All terms preserved cleanly
    pred_clean = EvaluationQueryPrediction(
        query_id=sample.query_id,
        generated_answer="துணி கடுக்காய் பாலில் ஊறவைக்கப்பட்டு படாம் செய்தல் முறையில் உலர்த்தப்படுகிறது.",
        detected_terms=["கடுக்காய்", "படாம் செய்தல்"],
        evaluated_propositions=[{"text": "p1", "label": "ENTAILED"}],
    )
    res_clean = evaluator.evaluate(sample, pred_clean)
    assert res_clean["terminology_preservation_rate"] == 1.0
    assert res_clean["proposition_fidelity_score"] == 1.0
    assert len(res_clean["multilingual_errors"]) == 0

    # Terminology lost & translation drift detected
    pred_drift = EvaluationQueryPrediction(
        query_id=sample.query_id,
        generated_answer="The cloth is washed in generic nut juice.",
        detected_terms=[],  # Missing craft terms
        fidelity_defects=["translation_meaning_shift_detected"],
        evaluated_propositions=[{"text": "p1", "label": "ENTAILED"}],
    )
    res_drift = evaluator.evaluate(sample, pred_drift)
    assert res_drift["terminology_preservation_rate"] == 0.0
    assert res_drift["proposition_fidelity_score"] == 0.0
    assert ERR_LANG_TERMINOLOGY_CORRUPTION in res_drift["multilingual_errors"]
    assert ERR_LANG_TRANSLATION_DRIFT in res_drift["multilingual_errors"]
