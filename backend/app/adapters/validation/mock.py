"""Mock Grounding Validator Adapter for Stage 13.

Deterministic, pure-Python entailment and grounding verification adapter adjudicating
proposition-level entailment against retrieved evidence bundles without external NLI models.
"""

import re
from datetime import UTC, datetime

from app.adapters.interfaces import (
    CostTelemetry,
    EntailmentStatus,
    ExecutionTraceMetadata,
    PropositionEvaluation,
    RetrievedEvidenceBundle,
    ValidationReport,
    ValidationVerdict,
)


class MockGroundingValidatorAdapter:
    """Deterministic mock grounding validator adapter implementing GroundingValidatorProvider."""

    def __init__(
        self,
        model_id: str = "mock-grounding-validator-v1",
        model_version: str = "1.0.0",
        provider_id: str = "mock-internal",
    ) -> None:
        self.model_id = model_id
        self.model_version = model_version
        self.provider_id = provider_id

    def _tokenize(self, text: str) -> set[str]:
        return set(re.findall(r"\w+", text.lower()))

    async def validate_entailment(
        self,
        candidate_propositions: list[str],
        evidence_bundle: RetrievedEvidenceBundle,
    ) -> ValidationReport:
        """Validate proposition-level entailment strictly against evidence bundle."""
        start_time = datetime.now(UTC).isoformat()

        if not candidate_propositions:
            trace = ExecutionTraceMetadata(
                capability="grounding_validator",
                provider_id=self.provider_id,
                model_id=self.model_id,
                model_version=self.model_version,
                execution_start_time=start_time,
                execution_duration_ms=5,
            )
            return ValidationReport(
                verdict=ValidationVerdict.PASSED,
                propositions=[],
                unsupported_claim_rate=0.0,
                is_grounded=True,
                rejection_reason=None,
                trace=trace,
            )

        evaluations: list[PropositionEvaluation] = []
        unsupported_count = 0

        # Extract all claim assertions and IDs
        claim_data: list[tuple[str, set[str]]] = []
        for idx, claim in enumerate(evidence_bundle.claims):
            c_id = str(claim.get("id") or claim.get("claim_id") or f"claim-{idx + 1}")
            assertion = str(
                claim.get("assertion")
                or claim.get("assertion_original")
                or claim.get("assertion_normalized_en")
                or claim.get("text")
                or claim.get("claim_text")
                or claim.get("assertion_snapshot")
                or ""
            )
            claim_data.append((c_id, self._tokenize(assertion)))

        for prop_text in candidate_propositions:
            prop_tokens = self._tokenize(prop_text)

            # Check for explicit contradiction triggers
            if any(
                term in prop_tokens
                for term in ("contradict", "fabricated", "hallucination", "untrue")
            ):
                evaluations.append(
                    PropositionEvaluation(
                        text=prop_text,
                        entailment_status=EntailmentStatus.CONTRADICTED,
                        supporting_claim_ids=[],
                        confidence=0.95,
                    )
                )
                unsupported_count += 1
                continue

            # Check support across claims
            matching_claim_ids: list[str] = []
            for c_id, c_tokens in claim_data:
                # If there is substantial overlap or common keywords
                if prop_tokens and c_tokens:
                    overlap = prop_tokens.intersection(c_tokens)
                    if len(overlap) >= 1:
                        matching_claim_ids.append(c_id)

            if matching_claim_ids:
                evaluations.append(
                    PropositionEvaluation(
                        text=prop_text,
                        entailment_status=EntailmentStatus.ENTAILED,
                        supporting_claim_ids=matching_claim_ids,
                        confidence=0.98,
                    )
                )
            else:
                evaluations.append(
                    PropositionEvaluation(
                        text=prop_text,
                        entailment_status=EntailmentStatus.UNSUPPORTED,
                        supporting_claim_ids=[],
                        confidence=0.85,
                    )
                )
                unsupported_count += 1

        total_props = len(candidate_propositions)
        unsupported_rate = unsupported_count / total_props if total_props > 0 else 0.0
        is_grounded = unsupported_count == 0
        verdict = ValidationVerdict.PASSED if is_grounded else ValidationVerdict.REJECTED
        rejection_reason = (
            None
            if is_grounded
            else f"Found {unsupported_count} ungrounded or contradicted proposition(s)."
        )

        total_tokens = sum(len(p.split()) for p in candidate_propositions)
        trace = ExecutionTraceMetadata(
            capability="grounding_validator",
            provider_id=self.provider_id,
            model_id=self.model_id,
            model_version=self.model_version,
            execution_start_time=start_time,
            execution_duration_ms=20,
            cost_telemetry=CostTelemetry(
                input_tokens=total_tokens,
                estimated_cost_usd=0.0,
            ),
        )

        return ValidationReport(
            verdict=verdict,
            propositions=evaluations,
            unsupported_claim_rate=round(unsupported_rate, 4),
            is_grounded=is_grounded,
            rejection_reason=rejection_reason,
            trace=trace,
        )


__all__ = ["MockGroundingValidatorAdapter"]
