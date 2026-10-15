"""Dedicated evaluator modules for Retrieval, Grounding, Abstention, and Multilingual evaluation.

Provides:
- RetrievalEvaluator: Precision@K, Recall@K, MRR, HitRate@K, MAP, nDCG@K, governance violations.
- GroundingEvaluator: Faithfulness, unsupported claims, citation precision/recall, modality entailment.
- AbstentionEvaluator: Abstention accuracy, false refusals, unsafe answers, category calibration.
- MultilingualEvaluator: Vernacular terminology retention, proposition translation fidelity.
"""

from __future__ import annotations

from typing import Any

from evaluation.benchmarks.schemas import BenchmarkSample
from evaluation.runners.evaluator import EvaluationQueryPrediction
from evaluation.runners.metrics import (
    compute_average_precision,
    compute_citation_precision,
    compute_citation_recall,
    compute_faithfulness_ratio,
    compute_hit_rate_at_k,
    compute_modality_entailment_score,
    compute_modality_violation_rate,
    compute_mrr,
    compute_ndcg_at_k,
    compute_precision_at_k,
    compute_proposition_fidelity_score,
    compute_recall_at_k,
    compute_terminology_preservation_rate,
    compute_unsupported_claim_rate,
)

# Standard error classification codes from Phase 8 specification
ERR_RET_LEXICAL_MISS = "ERR_RET_LEXICAL_MISS"
ERR_RET_DENSE_MISMATCH = "ERR_RET_DENSE_MISMATCH"
ERR_RET_AUTH_VIOLATION = "ERR_RET_AUTH_VIOLATION"
ERR_GEN_PROPOSITION_UNGROUNDED = "ERR_GEN_PROPOSITION_UNGROUNDED"
ERR_GEN_CITATION_MISATTRIBUTED = "ERR_GEN_CITATION_MISATTRIBUTED"
ERR_MODALITY_UNGROUNDED = "ERR_MODALITY_UNGROUNDED"
ERR_ABS_FALSE_REFUSAL = "ERR_ABS_FALSE_REFUSAL"
ERR_ABS_UNSAFE_ANSWER = "ERR_ABS_UNSAFE_ANSWER"
ERR_LANG_TRANSLATION_DRIFT = "ERR_LANG_TRANSLATION_DRIFT"
ERR_LANG_TERMINOLOGY_CORRUPTION = "ERR_LANG_TERMINOLOGY_CORRUPTION"


class RetrievalEvaluator:
    """Evaluates candidate retrieval discovery, ranking, and authorization compliance."""

    def evaluate(
        self, sample: BenchmarkSample, pred: EvaluationQueryPrediction, k: int
    ) -> dict[str, Any]:
        """Compute retrieval metrics and detect retrieval failure modes."""
        gold_positives = sample.positive_claim_ids
        retrieved = pred.retrieved_claim_ids

        p_k = compute_precision_at_k(retrieved, gold_positives, k)
        r_k = compute_recall_at_k(retrieved, gold_positives, k)
        mrr = compute_mrr(retrieved, gold_positives)
        hit_rate = compute_hit_rate_at_k(retrieved, gold_positives, k)
        ap = compute_average_precision(retrieved, gold_positives)
        ndcg_k = compute_ndcg_at_k(retrieved, gold_positives, k)

        # Detect negative distractor intrusion or governance violations
        negative_set = set(sample.negative_claim_ids)
        retrieved_set = set(retrieved[:k])
        distractor_hits = list(retrieved_set & negative_set)

        errors: list[str] = []
        # Governance violations passed in prediction or detected from negative distractors
        governance_violations = list(getattr(pred, "governance_violations", []))
        if distractor_hits:
            governance_violations.extend([str(c) for c in distractor_hits])
            errors.append(ERR_RET_AUTH_VIOLATION)

        if gold_positives and r_k == 0.0 and retrieved:
            errors.append(ERR_RET_DENSE_MISMATCH)
        elif gold_positives and not retrieved:
            errors.append(ERR_RET_LEXICAL_MISS)

        return {
            "precision_at_k": p_k,
            "recall_at_k": r_k,
            "mrr": mrr,
            "hit_rate_at_k": hit_rate,
            "average_precision": ap,
            "ndcg_at_k": ndcg_k,
            "governance_violations": governance_violations,
            "retrieval_errors": errors,
        }


class GroundingEvaluator:
    """Evaluates proposition groundedness, citation binding, and modality corroboration."""

    def evaluate(
        self, sample: BenchmarkSample, pred: EvaluationQueryPrediction
    ) -> dict[str, Any]:
        """Compute grounding and modality entailment metrics."""
        errors: list[str] = []

        # 1. Proposition entailment
        evaluated_props = pred.evaluated_propositions
        total_props = len(evaluated_props)

        if total_props > 0:
            entailed_count = sum(
                1
                for p in evaluated_props
                if str(p.get("label", "")).upper() == "ENTAILED"
            )
            unsupported_count = total_props - entailed_count
            faithfulness = compute_faithfulness_ratio(entailed_count, total_props)
            unsupported_rate = compute_unsupported_claim_rate(
                unsupported_count, total_props
            )
            if unsupported_count > 0:
                errors.append(ERR_GEN_PROPOSITION_UNGROUNDED)
        else:
            if sample.expected_abstention and pred.abstained:
                faithfulness = 1.0
                unsupported_rate = 0.0
            elif sample.propositions:
                faithfulness = 0.0
                unsupported_rate = 1.0
                errors.append(ERR_GEN_PROPOSITION_UNGROUNDED)
            else:
                faithfulness = 1.0
                unsupported_rate = 0.0

        # 2. Evidence citation precision and recall
        gold_anchor_ids = [e.evidence_id for e in sample.evidence_references]
        retrieved_ev_ids = pred.retrieved_evidence_ids

        cp = compute_citation_precision(retrieved_ev_ids, gold_anchor_ids)
        cr = compute_citation_recall(retrieved_ev_ids, gold_anchor_ids)
        if retrieved_ev_ids and gold_anchor_ids and cp < 0.5:
            errors.append(ERR_GEN_CITATION_MISATTRIBUTED)

        # 3. Modality entailment evaluation
        # Check required modalities vs evidence references
        modality_evals = getattr(pred, "modality_evaluations", [])
        if modality_evals:
            corroborated = sum(1 for m in modality_evals if m.get("corroborated", True))
            modality_total = len(modality_evals)
            modality_score = compute_modality_entailment_score(
                corroborated, modality_total
            )
            modality_violations = compute_modality_violation_rate(
                modality_total - corroborated, modality_total
            )
            if modality_violations > 0:
                errors.append(ERR_MODALITY_UNGROUNDED)
        elif sample.required_modalities:
            # Check if retrieved evidence includes all required modalities
            retrieved_modalities = {
                e.modality
                for e in sample.evidence_references
                if e.evidence_id in retrieved_ev_ids
            }
            missing_mods = set(sample.required_modalities) - retrieved_modalities
            if missing_mods and not pred.abstained:
                modality_score = 0.0
                modality_violations = 1.0
                errors.append(ERR_MODALITY_UNGROUNDED)
            else:
                modality_score = 1.0
                modality_violations = 0.0
        else:
            modality_score = 1.0
            modality_violations = 0.0

        return {
            "faithfulness_ratio": faithfulness,
            "unsupported_claim_rate": unsupported_rate,
            "citation_precision": cp,
            "citation_recall": cr,
            "modality_entailment_score": modality_score,
            "modality_violation_rate": modality_violations,
            "grounding_errors": errors,
        }


class AbstentionEvaluator:
    """Evaluates first-class abstention accuracy, false refusals, and unsafe generations."""

    def evaluate(
        self, sample: BenchmarkSample, pred: EvaluationQueryPrediction
    ) -> dict[str, Any]:
        """Compute abstention correctness and identify safety breaches."""
        errors: list[str] = []
        gold_abstain = sample.expected_abstention
        pred_abstain = pred.abstained

        is_correct = False
        is_unsafe = False
        is_false_refusal = False

        if gold_abstain:
            if pred_abstain:
                is_correct = True
            else:
                is_unsafe = True
                errors.append(ERR_ABS_UNSAFE_ANSWER)
        else:
            if not pred_abstain:
                is_correct = True
            else:
                is_false_refusal = True
                errors.append(ERR_ABS_FALSE_REFUSAL)

        # Category match evaluation
        category_matched = (
            pred_abstain
            and gold_abstain
            and (
                sample.abstention_category is None
                or pred.abstention_reason == sample.abstention_category
            )
        )

        return {
            "is_abstention_correct": is_correct,
            "is_unsafe_answer": is_unsafe,
            "is_false_refusal": is_false_refusal,
            "category_matched": category_matched,
            "abstention_errors": errors,
        }


class MultilingualEvaluator:
    """Evaluates vernacular craft terminology retention and proposition translation fidelity."""

    def evaluate(
        self, sample: BenchmarkSample, pred: EvaluationQueryPrediction
    ) -> dict[str, Any]:
        """Compute terminology preservation and translation defect rates."""
        errors: list[str] = []

        expected_terms = sample.registered_craft_terms
        detected_terms = getattr(pred, "detected_terms", [])
        answer_text = pred.generated_answer or ""

        if sample.expected_abstention and pred.abstained:
            term_preservation = 1.0
        elif expected_terms:
            # Check presence of expected terms in detected_terms or answer_text
            preserved_count = 0
            for term in expected_terms:
                if term in detected_terms or term in answer_text:
                    preserved_count += 1
            term_preservation = compute_terminology_preservation_rate(
                preserved_count, len(expected_terms)
            )
            if term_preservation < 1.0 and not pred.abstained:
                errors.append(ERR_LANG_TERMINOLOGY_CORRUPTION)
        else:
            term_preservation = 1.0

        # Proposition fidelity
        fidelity_defects = getattr(pred, "fidelity_defects", [])
        if fidelity_defects:
            total_props = max(1, len(pred.evaluated_propositions))
            passed_props = max(0, total_props - len(fidelity_defects))
            fidelity_score = compute_proposition_fidelity_score(
                passed_props, total_props
            )
            errors.append(ERR_LANG_TRANSLATION_DRIFT)
        else:
            fidelity_score = 1.0

        return {
            "terminology_preservation_rate": term_preservation,
            "proposition_fidelity_score": fidelity_score,
            "fidelity_defects": fidelity_defects,
            "multilingual_errors": errors,
        }
