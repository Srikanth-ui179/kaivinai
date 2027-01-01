"""Mock Grounded Generation Adapter for Stage 13.

Deterministic, pure-Python grounded generation adapter synthesizing answers strictly
bounded by retrieved evidence bundles and emitting first-class domain abstentions
when evidence is absent, without external LLM dependencies.
"""

from datetime import UTC, datetime

from app.adapters.interfaces import (
    AbstentionCategory,
    CitationBinding,
    CostTelemetry,
    ExecutionTraceMetadata,
    GenerationDraft,
    RetrievedEvidenceBundle,
)


class MockGroundedGenerationAdapter:
    """Deterministic mock grounded generation adapter implementing GroundedGenerationProvider."""

    def __init__(
        self,
        model_id: str = "mock-grounded-generator-v1",
        model_version: str = "1.0.0",
        provider_id: str = "mock-internal",
    ) -> None:
        self.model_id = model_id
        self.model_version = model_version
        self.provider_id = provider_id

    async def generate_grounded_answer(
        self,
        prompt: str,
        evidence_bundle: RetrievedEvidenceBundle,
    ) -> GenerationDraft:
        """Synthesize answer bounded strictly by authorized evidence bundle."""
        start_time = datetime.now(UTC).isoformat()

        # Abstention Invariant: If no claims exist in evidence bundle, fail-safe abstention
        if not evidence_bundle.claims:
            trace = ExecutionTraceMetadata(
                capability="grounded_generation",
                provider_id=self.provider_id,
                model_id=self.model_id,
                model_version=self.model_version,
                execution_start_time=start_time,
                execution_duration_ms=10,
                cost_telemetry=CostTelemetry(
                    input_tokens=len(prompt.split()),
                    output_tokens=30,
                    estimated_cost_usd=0.0,
                ),
            )
            return GenerationDraft(
                answer_text=(
                    "The archives currently possess no verified, artisan-approved evidence "
                    "answering this inquiry. Kaivinai abstains from generating speculative assertions."
                ),
                citations=[],
                propositions=[],
                is_abstained=True,
                abstention_category=AbstentionCategory.NO_EVIDENCE,
                abstention_reason="No authoritative evidence claims found in retrieved evidence bundle.",
                trace=trace,
            )

        # Evidence is present: synthesize grounded answer with citation bindings
        citations: list[CitationBinding] = []
        propositions: list[str] = []
        answer_parts: list[str] = []

        # Find evidence refs if anchors provided
        anchors_by_claim: dict[str, str] = {}
        for anchor in evidence_bundle.evidence_anchors:
            c_id = str(anchor.get("claim_id", ""))
            ref = str(anchor.get("evidence_ref", "evidence-token-default"))
            if c_id:
                anchors_by_claim[c_id] = ref

        for idx, claim in enumerate(evidence_bundle.claims):
            claim_id = str(claim.get("id") or claim.get("claim_id") or f"claim-{idx + 1}")
            assertion = str(
                claim.get("assertion")
                or claim.get("assertion_original")
                or claim.get("assertion_normalized_en")
                or claim.get("text")
                or claim.get("claim_text")
                or "craft practice"
            )
            evidence_ref = anchors_by_claim.get(claim_id)

            citation_idx = idx + 1
            citations.append(
                CitationBinding(
                    citation_index=citation_idx,
                    claim_id=claim_id,
                    evidence_ref=evidence_ref,
                )
            )
            prop = f"According to verified craft tradition, {assertion}."
            propositions.append(prop)
            answer_parts.append(f"{prop} [{citation_idx}]")

        answer_text = " ".join(answer_parts)

        # Check for multi-artisan variations in relationships
        variation_summary = None
        has_variation = any(
            rel.get("relationship_type") in ("VARIES_FROM", "CONTRADICTS")
            for rel in evidence_bundle.relationships
        )
        if has_variation:
            variation_summary = "Note: Documented multi-artisan variations exist for these techniques across distinct workshops."

        in_tokens = len(prompt.split()) + sum(len(str(c).split()) for c in evidence_bundle.claims)
        out_tokens = len(answer_text.split())

        trace = ExecutionTraceMetadata(
            capability="grounded_generation",
            provider_id=self.provider_id,
            model_id=self.model_id,
            model_version=self.model_version,
            execution_start_time=start_time,
            execution_duration_ms=45,
            cost_telemetry=CostTelemetry(
                input_tokens=in_tokens,
                output_tokens=out_tokens,
                estimated_cost_usd=0.0,
            ),
        )

        return GenerationDraft(
            answer_text=answer_text,
            citations=citations,
            propositions=propositions,
            is_abstained=False,
            variation_summary=variation_summary,
            trace=trace,
        )


__all__ = ["MockGroundedGenerationAdapter"]
