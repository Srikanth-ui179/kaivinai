"""Mock Multimodal Extraction Adapter for Stage 13.

Deterministic, pure-Python candidate claim extraction adapter processing transcripts
and keyframes to produce unverified candidate claim drafts (status=CANDIDATE) with
evidence bindings without external LLM/VLM dependencies.
"""

import re
from datetime import UTC, datetime

from app.adapters.interfaces import (
    CandidateClaimDraft,
    CostTelemetry,
    ExecutionTraceMetadata,
    KeyframeData,
)


class MockExtractionAdapter:
    """Deterministic mock extraction adapter implementing ExtractionProvider."""

    def __init__(
        self,
        model_id: str = "mock-extraction-multimodal-v1",
        model_version: str = "1.0.0",
        provider_id: str = "mock-internal",
    ) -> None:
        self.model_id = model_id
        self.model_version = model_version
        self.provider_id = provider_id

    async def extract_candidate_claims(
        self,
        transcript: str,
        keyframes: list[KeyframeData],
    ) -> list[CandidateClaimDraft]:
        """Extract candidate claims and evidence anchor bindings from multimodal media."""
        start_time = datetime.now(UTC).isoformat()
        drafts: list[CandidateClaimDraft] = []

        # Known craft keywords for mock parsing
        materials_known = [
            "mordant",
            "alum",
            "chay root",
            "iron",
            "jaggery",
            "cotton",
            "milk",
            "சாயங்கள்",
            "பருத்தி",
        ]
        tools_known = ["kalam", "bamboo pen", "pot", "vessel", "brush", "எழுதுகோல்", "சட்டி"]

        # Split transcript into sentences or clauses
        sentences = [s.strip() for s in re.split(r"[.!?\n]+", transcript) if s.strip()]
        if not sentences:
            sentences = (
                [transcript.strip()] if transcript.strip() else ["General craft demonstration"]
            )

        # Associate keyframe IDs
        kf_ids = [kf.keyframe_id for kf in keyframes]

        for idx, sentence in enumerate(sentences):
            found_materials = [m for m in materials_known if m in sentence.lower()]
            found_tools = [t for t in tools_known if t in sentence.lower()]

            # Determine claim type
            claim_type = "TECHNIQUE"
            if found_materials and not found_tools:
                claim_type = "MATERIAL_PREPARATION"
            elif found_tools and not found_materials:
                claim_type = "TOOL_USAGE"

            # Assign temporal bounds based on keyframe timestamp if available
            t_start = 0
            t_end = 5000
            if keyframes:
                kf_idx = min(idx, len(keyframes) - 1)
                t_start = keyframes[kf_idx].timestamp_ms
                t_end = t_start + 5000

            trace = ExecutionTraceMetadata(
                capability="extraction",
                provider_id=self.provider_id,
                model_id=self.model_id,
                model_version=self.model_version,
                execution_start_time=start_time,
                execution_duration_ms=25,
                cost_telemetry=CostTelemetry(
                    input_tokens=len(transcript.split()),
                    output_tokens=len(sentence.split()),
                    estimated_cost_usd=0.0,
                ),
            )

            drafts.append(
                CandidateClaimDraft(
                    claim_text=sentence,
                    claim_type=claim_type,
                    status="CANDIDATE",  # Invariant: Never automatically approved
                    materials=found_materials,
                    tools=found_tools,
                    temporal_bounds=(t_start, t_end),
                    keyframe_ids=kf_ids[:2] if kf_ids else [],
                    verbatim_quote=sentence[:100],
                    confidence=0.88,
                    trace=trace,
                )
            )

        return drafts


__all__ = ["MockExtractionAdapter"]
