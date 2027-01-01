"""Grounded QA and Modality Entailment Service (Stage 22).

Fulfills Phase 6 Grounded Generation Firewall Architecture:
- Consumes ONLY pre-authorized, candidate-bounded RetrievedEvidenceBundle (from Stage 21).
- ZERO direct database connections, SQL queries, or storage vault access (strict evidence isolation).
- Provider-agnostic capability integration via GroundedGenerationProvider and GroundingValidatorProvider.
- Modality-aware entailment validation distinguishing direct demonstration, plausible inference,
  modality limitations, and contradictions.
- First-class domain abstention on empty, insufficient, conflicting, or ungrounded evidence.
- Multi-proposition partitioning for partial grounding with explicit transparent abstention on unevidenced aspects.
- Strict non-leakage invariant: only opaque evidence_ref tokens exposed downstream.
- Bounded retry and regeneration mechanism preventing infinite loops.
"""

import logging
import re
import time
import uuid
from typing import Any

try:
    from evaluation.runners.metrics import (
        compute_citation_precision,
        compute_faithfulness_ratio,
        compute_unsupported_claim_rate,
    )
except ImportError:
    # Deterministic standalone fallbacks for production runtime when offline evaluation package is absent
    def compute_faithfulness_ratio(entailed_count: int, total_count: int) -> float:
        if total_count <= 0:
            return 1.0
        return float(max(0, min(total_count, entailed_count)) / total_count)

    def compute_unsupported_claim_rate(unsupported_count: int, total_count: int) -> float:
        if total_count <= 0:
            return 0.0
        return float(max(0, min(total_count, unsupported_count)) / total_count)

    def compute_citation_precision(
        cited_anchor_ids: list[Any], gold_anchor_ids: list[Any]
    ) -> float:
        if not cited_anchor_ids:
            return 1.0 if not gold_anchor_ids else 0.0
        gold_set = set(gold_anchor_ids)
        hits = sum(1 for a in cited_anchor_ids if a in gold_set)
        return float(hits / len(cited_anchor_ids))


from app.adapters.interfaces import (
    GenerationDraft,
    GroundedGenerationProvider,
    GroundingValidatorProvider,
    RetrievedEvidenceBundle,
)
from app.domain.base import utc_now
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
    GroundingValidationReport,
    ModalityEntailmentEvaluation,
    ModalityEntailmentStatus,
    ModalityType,
    PropositionEntailmentStatus,
    ValidationVerdict,
)
from app.domain.identity import SecurityContext
from app.services.policy_service import PolicyService

logger = logging.getLogger("kaivinai.services.grounded_qa")


class ModalityEntailmentValidator:
    """Modality-aware entailment evaluator enforcing craft knowledge modality constraints."""

    # Keywords indicating assertions of physical visual movement, posture, spatial geometry
    VISUAL_ACTION_PATTERNS = [
        re.compile(
            r"\b(hand movement|grip|holding angle|stroke angle|brush stroke|posture|spatial coordinate|visual layout|visually demonstrated|45 degree|90 degree)\b",
            re.I,
        ),
        re.compile(r"\b(finger placement|hand position|tool angle|spatial arrangement)\b", re.I),
    ]

    # Keywords indicating assertions of unstated spiritual intent, cultural belief, lineage antiquity
    SUBJECTIVE_INTENT_PATTERNS = [
        re.compile(
            r"\b(spiritual intent|sacred motivation|inner belief|unspoken prayer|spiritual significance|spiritual devotion|secretly intended)\b",
            re.I,
        ),
        re.compile(
            r"\b(centuries-old lineage|chola dynasty ancestry|ancient origin dating to)\b", re.I
        ),
    ]

    # Keywords indicating assertions of whole multi-hour/multi-day procedures
    COMPREHENSIVE_PROCEDURE_PATTERNS = [
        re.compile(
            r"\b(entire (\d+[- ])?(hour|day|week) (process|procedure|fermentation|curing|firing|cycle))\b",
            re.I,
        ),
        re.compile(r"\b(complete multi-day (soaking|drying|dyeing))\b", re.I),
    ]

    def evaluate_proposition(
        self,
        prop_text: str,
        cited_claims: list[dict[str, Any]],
        cited_anchors: list[dict[str, Any]],
    ) -> ModalityEntailmentEvaluation:
        """Evaluate whether proposition assertions are fully compatible with cited modalities."""
        prop_id = f"prop-eval-{uuid.uuid4().hex[:8]}"
        reasons: list[str] = []
        evaluated_modalities: list[str] = []

        if not cited_anchors:
            return ModalityEntailmentEvaluation(
                proposition_id=prop_id,
                status=ModalityEntailmentStatus.UNSUPPORTED_BY_MODALITY,
                evaluated_modalities=[],
                reasons=["No supporting evidence anchors cited for proposition."],
                is_valid=False,
            )

        for anchor in cited_anchors:
            media_type = str(anchor.get("media_type") or "UNKNOWN").upper()
            evaluated_modalities.append(media_type)

        has_visual_modality = any(
            m in (ModalityType.VIDEO.value, ModalityType.IMAGE.value) for m in evaluated_modalities
        )
        has_spoken_modality = any(
            anchor.get("transcript_excerpt")
            or str(anchor.get("media_type") or "").upper() == ModalityType.AUDIO.value
            for anchor in cited_anchors
        )

        # Check for direct contradictions with cited assertions
        contradiction_terms = ("synthetic", "chemical", "acrylic", "machine-made", "artificial")
        claim_texts = " ".join(
            str(
                c.get("assertion")
                or c.get("assertion_original")
                or c.get("assertion_normalized_en")
                or c.get("text")
                or c.get("claim_text")
                or ""
            )
            for c in cited_claims
        ).lower()
        prop_lower = prop_text.lower()

        # Check for indeterminate or ambiguous claims
        ambiguous_terms = ("might be", "perhaps", "possibly", "unverified rumor", "speculative")
        if any(term in prop_lower for term in ambiguous_terms):
            return ModalityEntailmentEvaluation(
                proposition_id=prop_id,
                status=ModalityEntailmentStatus.INDETERMINATE,
                evaluated_modalities=evaluated_modalities,
                reasons=["Proposition statement is speculative or ambiguous."],
                is_valid=False,
            )

        if any(term in prop_lower for term in contradiction_terms) and "natural" in claim_texts:
            return ModalityEntailmentEvaluation(
                proposition_id=prop_id,
                status=ModalityEntailmentStatus.MODALITY_CONTRADICTED,
                evaluated_modalities=evaluated_modalities,
                reasons=[
                    "Proposition asserts synthetic/artificial materials directly contradicting natural craft assertion."
                ],
                is_valid=False,
            )

        # Check 1: Physical visual technique claims without visual modality
        is_visual_claim = any(pat.search(prop_text) for pat in self.VISUAL_ACTION_PATTERNS)
        if is_visual_claim and not has_visual_modality:
            reasons.append(
                "Proposition asserts visual physical movement or geometry, but cited evidence contains only audio/transcript without visual corroboration."
            )
            return ModalityEntailmentEvaluation(
                proposition_id=prop_id,
                status=ModalityEntailmentStatus.UNSUPPORTED_BY_MODALITY,
                evaluated_modalities=evaluated_modalities,
                reasons=reasons,
                is_valid=False,
            )

        # Check 2: Spiritual intent, cultural belief, or unstated history without verbal testimony
        is_subjective_claim = any(pat.search(prop_text) for pat in self.SUBJECTIVE_INTENT_PATTERNS)
        if is_subjective_claim and not has_spoken_modality:
            # Check if claim assertion itself explicitly states it
            claim_has_intent = any(
                pat.search(claim_texts) for pat in self.SUBJECTIVE_INTENT_PATTERNS
            )
            if not claim_has_intent:
                reasons.append(
                    "Proposition asserts unstated spiritual intent or historical antiquity, but cited evidence is silent visual media lacking artisan verbal explanation."
                )
                return ModalityEntailmentEvaluation(
                    proposition_id=prop_id,
                    status=ModalityEntailmentStatus.UNSUPPORTED_BY_MODALITY,
                    evaluated_modalities=evaluated_modalities,
                    reasons=reasons,
                    is_valid=False,
                )

        # Check 3: Brief temporal clip claiming entire multi-hour procedure
        is_comprehensive_claim = any(
            pat.search(prop_text) for pat in self.COMPREHENSIVE_PROCEDURE_PATTERNS
        )
        if is_comprehensive_claim:
            clip_durations: list[int] = []
            for a in cited_anchors:
                tb = a.get("temporal_bounds")
                if isinstance(tb, dict) and "start_ms" in tb and "end_ms" in tb:
                    duration = int(tb["end_ms"]) - int(tb["start_ms"])
                    clip_durations.append(duration)
            if not clip_durations or all(d < 120_000 for d in clip_durations):
                reasons.append(
                    "Temporal clip interval (<2 minutes or non-temporal asset) cannot establish the entire multi-hour/multi-day procedure."
                )
                return ModalityEntailmentEvaluation(
                    proposition_id=prop_id,
                    status=ModalityEntailmentStatus.UNSUPPORTED_BY_MODALITY,
                    evaluated_modalities=evaluated_modalities,
                    reasons=reasons,
                    is_valid=False,
                )

        # Direct demonstration
        return ModalityEntailmentEvaluation(
            proposition_id=prop_id,
            status=ModalityEntailmentStatus.DIRECTLY_DEMONSTRATED,
            evaluated_modalities=evaluated_modalities,
            reasons=[
                "Proposition statements are directly supported and demonstrated by cited modalities."
            ],
            is_valid=True,
        )


class GroundedQAService:
    """Authoritative service executing Grounded Generation Firewall and Entailment Validation."""

    DEFAULT_ABSTENTION_TEXT = (
        "The archives currently possess no verified, artisan-approved evidence "
        "answering this inquiry. Kaivinai abstains from generating speculative assertions."
    )

    def __init__(
        self,
        generation_provider: GroundedGenerationProvider,
        validation_provider: GroundingValidatorProvider,
        policy_service: PolicyService | None = None,
        default_config: GroundedGenerationConfig | None = None,
    ) -> None:
        self._generator = generation_provider
        self._validator = validation_provider
        self._policy_service = policy_service
        self._default_config = default_config or GroundedGenerationConfig()
        self._modality_validator = ModalityEntailmentValidator()

    async def synthesize_and_validate(
        self,
        evidence_bundle: RetrievedEvidenceBundle,
        query: str | None = None,
        target_language: str = "tam",
        security_context: SecurityContext | None = None,
        config: GroundedGenerationConfig | None = None,
    ) -> GroundedAnswer:
        """Synthesize a grounded answer strictly conditioned on the supplied evidence bundle.

        Executes the Phase 6 Grounded Generation Firewall:
        1. Pre-flight verification (empty evidence, usage rights, contextual authorization).
        2. Conditioned generation via GroundedGenerationProvider.
        3. Citation and reference integrity verification.
        4. Independent proposition-level entailment validation via GroundingValidatorProvider.
        5. Modality-aware entailment validation.
        6. Metric computation and terminal firewall adjudication.
        """
        start_time_ns = time.perf_counter_ns()
        cfg = config or self._default_config
        effective_query = (query or evidence_bundle.query).strip()

        # ======================================================================
        # Step 1: Pre-flight Verification & Authorization Gating
        # ======================================================================

        # 1.1 Empty Evidence Bundle -> Immediate Domain Abstention
        if not evidence_bundle.claims:
            return self._build_abstention_answer(
                bundle=evidence_bundle,
                query=effective_query,
                target_language=target_language,
                category=AbstentionCategory.NO_EVIDENCE,
                reason="No authoritative claims present in retrieved evidence bundle.",
                start_time_ns=start_time_ns,
            )

        # 1.2 Usage Rights & AI Processing Verification
        claims_with_rights: list[dict[str, Any]] = []
        for claim in evidence_bundle.claims:
            cid = str(claim.get("id") or claim.get("claim_id"))
            # Authoritative check: unapproved or revoked claims must fail pre-flight
            status = str(claim.get("status", "")).upper()
            if status and status not in ("ARTISAN_APPROVED", "APPROVED"):
                logger.warning("Claim %s excluded: status '%s' is not approved", cid, status)
                continue
            if claim.get("is_revoked") or claim.get("consent_revoked"):
                logger.warning("Claim %s excluded: consent explicitly revoked", cid)
                continue

            # Match against bundle.usage_rights
            rights = next(
                (u for u in evidence_bundle.usage_rights if str(u.get("claim_id")) == cid),
                None,
            )
            # If usage rights explicitly forbid AI processing, claim is ineligible
            if rights and not rights.get("allows_ai_processing", True):
                logger.warning(
                    "Claim %s excluded: usage rights explicitly forbid AI processing",
                    cid,
                )
                continue
            claims_with_rights.append(claim)

        if not claims_with_rights:
            return self._build_abstention_answer(
                bundle=evidence_bundle,
                query=effective_query,
                target_language=target_language,
                category=AbstentionCategory.INSUFFICIENT_EVIDENCE,
                reason="All retrieved claims lack authorized consent or usage rights explicitly forbid AI processing.",
                start_time_ns=start_time_ns,
            )

        # ======================================================================
        # Step 2: Bounded Generation and Entailment Validation Loop
        # ======================================================================

        eligible_claim_ids = {str(c.get("id") or c.get("claim_id")) for c in claims_with_rights}
        bundle_claim_map: dict[str, dict[str, Any]] = {
            cid: c for c in claims_with_rights if (cid := str(c.get("id") or c.get("claim_id")))
        }

        bundle_anchor_map: dict[str, dict[str, Any]] = {}
        bundle_evidence_refs: set[str] = set()
        for a in evidence_bundle.evidence_anchors:
            anc_claim_id = str(a.get("claim_id", ""))
            if anc_claim_id and anc_claim_id not in eligible_claim_ids:
                # Exclude anchors of claims whose consent or AI processing was denied
                continue
            ref = str(a.get("evidence_ref", ""))
            if ref:
                bundle_evidence_refs.add(ref)
                bundle_anchor_map[ref] = a

        last_report: GroundingValidationReport | None = None
        last_draft: GenerationDraft | None = None
        last_citations: list[AnswerCitation] = []
        last_propositions: list[AnswerProposition] = []

        for attempt in range(1, cfg.max_regeneration_attempts + 1):
            logger.info(
                "Executing grounded generation attempt %d/%d for query '%s'",
                attempt,
                cfg.max_regeneration_attempts,
                effective_query,
            )

            try:
                draft = await self._generator.generate_grounded_answer(
                    prompt=effective_query,
                    evidence_bundle=evidence_bundle,
                )
            except Exception as e:
                logger.error("Generator failed on attempt %d: %s", attempt, e)
                if attempt == cfg.max_regeneration_attempts:
                    return self._build_abstention_answer(
                        bundle=evidence_bundle,
                        query=effective_query,
                        target_language=target_language,
                        category=AbstentionCategory.GENERATION_VALIDATION_FAILURE,
                        reason=f"Generation provider raised an unexpected error: {e}",
                        start_time_ns=start_time_ns,
                        attempts=attempt,
                    )
                continue

            last_draft = draft

            # If generator itself determined abstention, honor domain abstention
            if draft.is_abstained:
                abstention_cat = draft.abstention_category
                raw_cat = (
                    str(getattr(abstention_cat, "value", abstention_cat))
                    if abstention_cat is not None
                    else ""
                )
                try:
                    cat = (
                        AbstentionCategory(raw_cat)
                        if raw_cat
                        else AbstentionCategory.INSUFFICIENT_EVIDENCE
                    )
                except ValueError:
                    cat = AbstentionCategory.INSUFFICIENT_EVIDENCE
                return self._build_abstention_answer(
                    bundle=evidence_bundle,
                    query=effective_query,
                    target_language=target_language,
                    category=cat,
                    reason=draft.abstention_reason
                    or "Generator determined evidence is insufficient.",
                    start_time_ns=start_time_ns,
                    attempts=attempt,
                )

            # Check for empty generator response
            if not draft.answer_text.strip():
                if attempt < cfg.max_regeneration_attempts:
                    continue
                return self._build_abstention_answer(
                    bundle=evidence_bundle,
                    query=effective_query,
                    target_language=target_language,
                    category=AbstentionCategory.GENERATION_VALIDATION_FAILURE,
                    reason="Generation engine produced empty response across attempts.",
                    start_time_ns=start_time_ns,
                    attempts=attempt,
                )

            # 2.1 Citation Integrity Verification
            citations: list[AnswerCitation] = []
            citation_violations: list[str] = []
            gold_anchor_refs: list[str] = list(bundle_evidence_refs)
            cited_anchor_refs: list[str] = []

            for cit in draft.citations:
                cid = str(cit.claim_id)
                ref = str(cit.evidence_ref) if cit.evidence_ref else ""

                if cid not in bundle_claim_map:
                    citation_violations.append(
                        f"Citation {cit.citation_index} references fabricated/out-of-bundle claim '{cid}'."
                    )
                    continue

                if ref and ref not in bundle_evidence_refs:
                    citation_violations.append(
                        f"Citation {cit.citation_index} references fabricated/out-of-bundle evidence_ref '{ref}'."
                    )
                    continue

                if ref:
                    anchor_meta_check = bundle_anchor_map.get(ref, {})
                    anc_claim = str(anchor_meta_check.get("claim_id") or "")
                    if anc_claim and anc_claim != cid:
                        citation_violations.append(
                            f"Citation {cit.citation_index} references evidence_ref '{ref}' which belongs to "
                            f"claim '{anc_claim}', not cited claim '{cid}'."
                        )
                        continue

                anchor_meta = bundle_anchor_map.get(ref, {})
                claim_meta = bundle_claim_map[cid]

                tb_raw = anchor_meta.get("temporal_bounds")
                tb_clean: dict[str, int] | None = None
                if isinstance(tb_raw, dict):
                    tb_clean = {
                        str(k): int(v) for k, v in tb_raw.items() if isinstance(v, (int, float))
                    }

                sb_raw = anchor_meta.get("spatial_bounds")
                sb_clean: dict[str, float] | None = None
                if isinstance(sb_raw, dict):
                    sb_clean = {
                        str(k): float(v) for k, v in sb_raw.items() if isinstance(v, (int, float))
                    }

                try:
                    c_model = AnswerCitation(
                        citation_index=cit.citation_index,
                        claim_id=cid,
                        evidence_ref=ref or f"ev-claim-{cid[:8]}",
                        artisan_id=str(claim_meta.get("artisan_id", "artisan-unknown")),
                        tradition_id=str(claim_meta.get("tradition_id"))
                        if claim_meta.get("tradition_id")
                        else None,
                        media_type=str(anchor_meta.get("media_type") or ModalityType.VIDEO.value),
                        temporal_bounds=tb_clean,
                        spatial_bounds=sb_clean,
                        transcript_excerpt=str(anchor_meta.get("transcript_excerpt"))
                        if anchor_meta.get("transcript_excerpt")
                        else None,
                    )
                    citations.append(c_model)
                    if ref:
                        cited_anchor_refs.append(ref)
                except (ValueError, CitationIntegrityError) as e:
                    citation_violations.append(
                        f"Citation {cit.citation_index} failed schema validation: {e}"
                    )

            # 2.2 Independent Entailment Validation
            candidate_props = draft.propositions or [draft.answer_text]
            try:
                val_report = await self._validator.validate_entailment(
                    candidate_propositions=candidate_props,
                    evidence_bundle=evidence_bundle,
                )
            except Exception as e:
                logger.error("Validator failed on attempt %d: %s", attempt, e)
                if attempt == cfg.max_regeneration_attempts:
                    return self._build_abstention_answer(
                        bundle=evidence_bundle,
                        query=effective_query,
                        target_language=target_language,
                        category=AbstentionCategory.GENERATION_VALIDATION_FAILURE,
                        reason=f"Validation provider raised an unexpected error: {e}",
                        start_time_ns=start_time_ns,
                        attempts=attempt,
                    )
                continue

            # 2.3 Modality Entailment Validation & Cross-Referencing
            evaluated_propositions: list[AnswerProposition] = []
            modality_evaluations: list[ModalityEntailmentEvaluation] = []
            contradicted_count = 0
            unsupported_count = 0
            entailed_count = 0
            indeterminate_count = 0
            modality_violations_count = 0

            # Map citations by index
            citations_by_index = {c.citation_index: c for c in citations}

            for idx, p_eval in enumerate(val_report.propositions):
                p_text = p_eval.text
                p_id = f"prop-{idx + 1}"

                # Match citations bound to this proposition (by text marker or validator claim link)
                prop_citation_indices: list[int] = []
                for cit_obj in citations:
                    has_text_marker = f"[{cit_obj.citation_index}]" in p_text
                    is_supporting_claim = (
                        bool(p_eval.supporting_claim_ids)
                        and cit_obj.claim_id in p_eval.supporting_claim_ids
                    )
                    if has_text_marker:
                        # If validator identified supporting claims, ensure cit_obj.claim_id matches
                        if not p_eval.supporting_claim_ids or is_supporting_claim:
                            if cit_obj.citation_index not in prop_citation_indices:
                                prop_citation_indices.append(cit_obj.citation_index)
                    elif is_supporting_claim and not cfg.strict_citation_resolution:
                        if cit_obj.citation_index not in prop_citation_indices:
                            prop_citation_indices.append(cit_obj.citation_index)
                    elif is_supporting_claim and not re.search(r"\[\d+\]", p_text):
                        # Proposition lacks any inline citation marker; bind the validator-corroborated claim
                        if cit_obj.citation_index not in prop_citation_indices:
                            prop_citation_indices.append(cit_obj.citation_index)

                # Collect supporting claims and anchors for this proposition
                prop_claims = [
                    bundle_claim_map[citations_by_index[c_idx].claim_id]
                    for c_idx in prop_citation_indices
                    if c_idx in citations_by_index
                    and citations_by_index[c_idx].claim_id in bundle_claim_map
                ]
                prop_anchors = [
                    bundle_anchor_map[citations_by_index[c_idx].evidence_ref]
                    for c_idx in prop_citation_indices
                    if c_idx in citations_by_index
                    and citations_by_index[c_idx].evidence_ref in bundle_anchor_map
                ]

                # Modality validation
                mod_eval = self._modality_validator.evaluate_proposition(
                    prop_text=p_text,
                    cited_claims=prop_claims,
                    cited_anchors=prop_anchors,
                )
                modality_evaluations.append(mod_eval)

                # Determine final proposition entailment status
                final_entailment: PropositionEntailmentStatus
                final_modality = mod_eval.status

                if mod_eval.status == ModalityEntailmentStatus.MODALITY_CONTRADICTED:
                    final_entailment = PropositionEntailmentStatus.CONTRADICTED
                    contradicted_count += 1
                elif mod_eval.status == ModalityEntailmentStatus.UNSUPPORTED_BY_MODALITY:
                    final_entailment = PropositionEntailmentStatus.UNSUPPORTED
                    unsupported_count += 1
                    modality_violations_count += 1
                elif (
                    mod_eval.status == ModalityEntailmentStatus.INDETERMINATE
                    or getattr(p_eval, "entailment_status", None) == "INDETERMINATE"
                ):
                    final_entailment = PropositionEntailmentStatus.INDETERMINATE
                    indeterminate_count += 1
                elif p_eval.entailment_status == "CONTRADICTED":
                    final_entailment = PropositionEntailmentStatus.CONTRADICTED
                    contradicted_count += 1
                elif p_eval.entailment_status == "ENTAILED":
                    # If citation was out of bundle or missing, it cannot be ENTAILED
                    if citation_violations or not prop_citation_indices:
                        final_entailment = PropositionEntailmentStatus.UNSUPPORTED
                        unsupported_count += 1
                    else:
                        final_entailment = PropositionEntailmentStatus.ENTAILED
                        entailed_count += 1
                else:
                    final_entailment = PropositionEntailmentStatus.UNSUPPORTED
                    unsupported_count += 1

                evaluated_propositions.append(
                    AnswerProposition(
                        proposition_id=p_id,
                        text=p_text,
                        citation_indices=prop_citation_indices,
                        entailment_status=final_entailment,
                        modality_status=final_modality,
                        supporting_claim_ids=[
                            str(claim_id_val)
                            for c in prop_claims
                            if (claim_id_val := c.get("claim_id") or c.get("id"))
                        ],
                        supporting_evidence_refs=[
                            c.evidence_ref
                            for c_idx in prop_citation_indices
                            if c_idx in citations_by_index
                            for c in [citations_by_index[c_idx]]
                        ],
                        source_modalities=mod_eval.evaluated_modalities,
                        confidence=p_eval.confidence,
                        rationale="; ".join(mod_eval.reasons),
                    )
                )

            total_props = len(evaluated_propositions)
            faithfulness = compute_faithfulness_ratio(entailed_count, total_props)
            unsupported_rate = compute_unsupported_claim_rate(
                unsupported_count + contradicted_count, total_props
            )
            cit_precision = compute_citation_precision(cited_anchor_refs, gold_anchor_refs)

            is_grounded = (
                unsupported_count == 0
                and contradicted_count == 0
                and indeterminate_count == 0
                and modality_violations_count == 0
                and len(citation_violations) == 0
                and total_props > 0
                and val_report.is_grounded is True
                and str(getattr(val_report.verdict, "value", val_report.verdict)).upper()
                == "PASSED"
                and faithfulness >= cfg.minimum_faithfulness_ratio
            )

            report = GroundingValidationReport(
                verdict=ValidationVerdict.PASSED if is_grounded else ValidationVerdict.REJECTED,
                is_grounded=is_grounded,
                faithfulness_ratio=round(faithfulness, 4),
                unsupported_claim_rate=round(unsupported_rate, 4),
                citation_precision=round(cit_precision, 4),
                total_propositions=total_props,
                entailed_propositions=entailed_count,
                unsupported_propositions=unsupported_count,
                contradicted_propositions=contradicted_count,
                indeterminate_propositions=indeterminate_count,
                modality_violations_count=modality_violations_count,
                propositions=evaluated_propositions,
                modality_evaluations=modality_evaluations,
                rejection_reason=None
                if is_grounded
                else f"Grounding check failed: {unsupported_count} unsupported, {contradicted_count} contradicted, {modality_violations_count} modality violation(s).",
                diagnostics=citation_violations,
            )

            last_report = report
            last_citations = citations
            last_propositions = evaluated_propositions

            if is_grounded:
                # Fully grounded answer achieved!
                duration_ms = int((time.perf_counter_ns() - start_time_ns) / 1_000_000)
                provenance = GenerationProvenance(
                    bundle_id=evidence_bundle.bundle_id,
                    retrieval_trace_id=getattr(evidence_bundle, "retrieval_trace_id", None),
                    generator_model=getattr(draft.trace, "model_id", "mock-generator"),
                    validator_model=getattr(val_report.trace, "model_id", "mock-validator"),
                    generation_attempts=attempt,
                    execution_duration_ms=duration_ms,
                    generated_at=utc_now(),
                )
                return GroundedAnswer(
                    query=effective_query,
                    target_language=target_language,
                    answer_text=draft.answer_text,
                    status=GroundedAnswerStatus.FULLY_GROUNDED,
                    propositions=evaluated_propositions,
                    citations=citations,
                    variation_summary=draft.variation_summary,
                    validation_report=report,
                    abstention=None,
                    provenance=provenance,
                    created_at=utc_now(),
                )

        # ======================================================================
        # Step 3: Terminal Firewall Adjudication (Attempts Exhausted / Failed)
        # ======================================================================
        if last_report is None or last_draft is None:
            return self._build_abstention_answer(
                bundle=evidence_bundle,
                query=effective_query,
                target_language=target_language,
                category=AbstentionCategory.GENERATION_VALIDATION_FAILURE,
                reason="Generation or validation loop terminated without producing a valid evaluation report.",
                start_time_ns=start_time_ns,
                attempts=cfg.max_regeneration_attempts,
            )

        duration_ms = int((time.perf_counter_ns() - start_time_ns) / 1_000_000)

        # 3.1 Contradicted Propositions -> Explicit Domain Abstention / Rejection
        if last_report.contradicted_propositions > 0:
            return self._build_abstention_answer(
                bundle=evidence_bundle,
                query=effective_query,
                target_language=target_language,
                category=AbstentionCategory.CONFLICTING_EVIDENCE,
                reason="Generated response contained assertions directly contradicting authoritative evidence.",
                start_time_ns=start_time_ns,
                attempts=cfg.max_regeneration_attempts,
                existing_report=last_report,
                generator_model=getattr(last_draft.trace, "model_id", "mock-generator")
                if last_draft
                else None,
                validator_model=getattr(last_report, "validator_model", "mock-validator")
                if last_report
                else None,
            )

        entailed_propositions = [
            p
            for p in last_propositions
            if p.entailment_status == PropositionEntailmentStatus.ENTAILED
        ]

        # Check for material contradictions in bundle relationships involving cited claims
        contradicted_claim_ids: set[str] = set()
        for r in evidence_bundle.relationships:
            if str(r.get("relationship_type", "")).upper() in ("CONTRADICTS", "CONFLICTS"):
                contradicted_claim_ids.add(str(r.get("source_claim_id")))
                contradicted_claim_ids.add(str(r.get("target_claim_id")))

        if any(
            cid in contradicted_claim_ids
            for p in entailed_propositions
            for cid in p.supporting_claim_ids
        ):
            logger.warning(
                "Partial grounding blocked: cited claim is involved in a bundle contradiction."
            )
            return self._build_abstention_answer(
                bundle=evidence_bundle,
                query=effective_query,
                target_language=target_language,
                category=AbstentionCategory.CONFLICTING_EVIDENCE,
                reason="Retrieved evidence contains unresolved conflicting assertions regarding the cited craft technique.",
                start_time_ns=start_time_ns,
                attempts=cfg.max_regeneration_attempts,
                existing_report=last_report,
            )

        # 3.2 Partitioning & Partial Grounding (if supported propositions exist)
        if cfg.allow_partial_grounding and entailed_propositions:
            logger.info(
                "Partitioning partially grounded answer (%d/%d propositions entailed)",
                len(entailed_propositions),
                len(last_propositions),
            )
            citations_by_index = {c.citation_index: c for c in last_citations}
            partial_answer = self._reconstruct_partially_grounded_answer(
                entailed_propositions=entailed_propositions,
                all_propositions=last_propositions,
                citations_by_index=citations_by_index,
                bundle=evidence_bundle,
                query=effective_query,
                target_language=target_language,
                duration_ms=duration_ms,
                attempts=cfg.max_regeneration_attempts,
                report=last_report,
                last_draft=last_draft,
            )
            if partial_answer is not None:
                return partial_answer

        # 3.3 Zero Entailed Propositions -> Total Domain Abstention
        return self._build_abstention_answer(
            bundle=evidence_bundle,
            query=effective_query,
            target_language=target_language,
            category=AbstentionCategory.INSUFFICIENT_EVIDENCE,
            reason="Validation firewall rejected candidate response: zero propositions could be verified.",
            start_time_ns=start_time_ns,
            attempts=cfg.max_regeneration_attempts,
            existing_report=last_report,
            generator_model=getattr(last_draft.trace, "model_id", "mock-generator")
            if last_draft
            else None,
            validator_model=getattr(last_report, "validator_model", "mock-validator")
            if last_report
            else None,
        )

    def _reconstruct_partially_grounded_answer(
        self,
        entailed_propositions: list[AnswerProposition],
        all_propositions: list[AnswerProposition],
        citations_by_index: dict[int, AnswerCitation],
        bundle: RetrievedEvidenceBundle,
        query: str,
        target_language: str,
        duration_ms: int,
        attempts: int,
        report: GroundingValidationReport,
        last_draft: GenerationDraft,
    ) -> GroundedAnswer | None:
        """Safely reconstruct a partially grounded answer from strictly entailed propositions.

        Invariants enforced:
        - Reconstructed exclusively from entailed propositions.
        - Unsupported, contradicted, and indeterminate propositions are completely partitioned out.
        - Citations correspond strictly to retained propositions and valid bundle evidence.
        - Re-indexes citations sequentially 1..K so markers and citations match 1:1.
        - variation_summary is cleared to prevent ungrounded fragments from leaking.
        - Explanatory notice accurately states what was verified and what was partitioned out.
        - Returns None if safe reconstruction cannot be guaranteed (triggers domain abstention).
        """
        if not entailed_propositions:
            return None

        # 1. Identify valid citations supporting the retained propositions
        used_old_indices: list[int] = []
        for p in entailed_propositions:
            for c_idx in p.citation_indices:
                if c_idx in citations_by_index and c_idx not in used_old_indices:
                    used_old_indices.append(c_idx)
            for m in re.findall(r"\[(\d+)\]", p.text):
                idx = int(m)
                if idx in citations_by_index and idx not in used_old_indices:
                    used_old_indices.append(idx)

        if not used_old_indices:
            # Cannot safely reconstruct without valid citations
            return None

        # 2. Build index remapping old_idx -> new_idx (1..K)
        old_to_new = {old: new for new, old in enumerate(used_old_indices, start=1)}

        reindexed_citations: list[AnswerCitation] = []
        for old_idx in used_old_indices:
            old_c = citations_by_index[old_idx]
            reindexed_citations.append(
                AnswerCitation(
                    citation_index=old_to_new[old_idx],
                    claim_id=old_c.claim_id,
                    evidence_ref=old_c.evidence_ref,
                    artisan_id=old_c.artisan_id,
                    tradition_id=old_c.tradition_id,
                    media_type=old_c.media_type,
                    temporal_bounds=old_c.temporal_bounds,
                    spatial_bounds=old_c.spatial_bounds,
                    transcript_excerpt=old_c.transcript_excerpt,
                )
            )

        # 3. Re-index propositions and proposition texts
        reindexed_props: list[AnswerProposition] = []
        reconstructed_prop_texts: list[str] = []

        for p in entailed_propositions:
            p_text = p.text
            new_indices: list[int] = []
            for old_idx in p.citation_indices:
                if old_idx in old_to_new:
                    new_indices.append(old_to_new[old_idx])

            # Replace [old] markers with [new]
            has_marker = False
            for old_idx, new_idx in old_to_new.items():
                if f"[{old_idx}]" in p_text:
                    p_text = re.sub(rf"\[{old_idx}\]", f"[{new_idx}]", p_text)
                    has_marker = True

            # If text had no marker but proposition was bound to citation, append marker
            if not has_marker and new_indices:
                p_text = f"{p_text.rstrip('.')} [{new_indices[0]}]."

            reconstructed_prop_texts.append(p_text.strip())
            reindexed_props.append(
                p.model_copy(
                    update={
                        "text": p_text.strip(),
                        "citation_indices": new_indices,
                    }
                )
            )

        supported_body = " ".join(reconstructed_prop_texts).strip()
        if not supported_body:
            return None

        unsupported_count = len(all_propositions) - len(entailed_propositions)
        partial_notice = (
            f"[Note: Kaivinai archives confirm the verified craft practice(s) cited above "
            f"({len(entailed_propositions)} proposition(s)), but lack authoritative evidence "
            f"to verify the remaining aspects of your inquiry ({unsupported_count} unverified assertion(s) were partitioned out).]"
        )
        final_answer_text = f"{supported_body} {partial_notice}"

        provenance = GenerationProvenance(
            bundle_id=bundle.bundle_id,
            retrieval_trace_id=getattr(bundle, "retrieval_trace_id", None),
            generator_model=getattr(last_draft.trace, "model_id", "mock-generator"),
            validator_model=getattr(report, "validator_model", "mock-validator"),
            generation_attempts=attempts,
            execution_duration_ms=duration_ms,
            generated_at=utc_now(),
        )

        return GroundedAnswer(
            query=query,
            target_language=target_language,
            answer_text=final_answer_text,
            status=GroundedAnswerStatus.PARTIALLY_GROUNDED,
            propositions=reindexed_props,
            citations=reindexed_citations,
            variation_summary=None,  # Do not leak full-draft unvetted summaries
            validation_report=report,
            abstention=AbstentionPayload(
                is_abstained=False,
                category=AbstentionCategory.INSUFFICIENT_EVIDENCE,
                reason=f"Partial grounding: {unsupported_count} unverified claim(s) partitioned out.",
                abstention_message="Partial archival coverage: unsupported assertions were partitioned.",
                candidate_claims_evaluated=len(bundle.claims),
            ),
            provenance=provenance,
            created_at=utc_now(),
        )

    def _build_abstention_answer(
        self,
        bundle: RetrievedEvidenceBundle,
        query: str,
        target_language: str,
        category: AbstentionCategory,
        reason: str,
        start_time_ns: int,
        attempts: int = 1,
        existing_report: GroundingValidationReport | None = None,
        generator_model: str | None = None,
        validator_model: str | None = None,
    ) -> GroundedAnswer:
        """Construct a standardized, polite domain abstention grounded answer."""
        duration_ms = int((time.perf_counter_ns() - start_time_ns) / 1_000_000)
        provenance = GenerationProvenance(
            bundle_id=bundle.bundle_id,
            retrieval_trace_id=getattr(bundle, "retrieval_trace_id", None),
            generator_model=generator_model,
            validator_model=validator_model,
            generation_attempts=attempts,
            execution_duration_ms=duration_ms,
            generated_at=utc_now(),
        )
        if category == AbstentionCategory.GENERATION_VALIDATION_FAILURE:
            abstention_message = (
                "The craft synthesis service encountered a temporary provider error. "
                "Please try again shortly."
            )
            explanation_vernacular = (
                "பதில் தொகுப்பின் போது தற்காலிக சேவைப் பிழை ஏற்பட்டது. "
                "சிறிது நேரம் கழித்து மீண்டும் முயற்சிக்கவும்."
            )
            answer_text = abstention_message
        elif category == AbstentionCategory.CONFLICTING_EVIDENCE:
            abstention_message = (
                "The archives contain conflicting verified artisan evidence "
                "regarding this craft technique."
            )
            explanation_vernacular = "காப்பகத்தில் உள்ள சான்றுகளில் முரண்பாடுகள் காணப்படுகின்றன."
            answer_text = abstention_message
        else:
            abstention_message = self.DEFAULT_ABSTENTION_TEXT
            explanation_vernacular = "காப்பகத்தில் சரிபார்க்கப்பட்ட சான்றுகள் போதிய அளவில் இல்லை."
            answer_text = self.DEFAULT_ABSTENTION_TEXT

        abstention_payload = AbstentionPayload(
            is_abstained=True,
            category=category,
            reason=reason,
            abstention_message=abstention_message,
            explanation_vernacular=explanation_vernacular,
            candidate_claims_evaluated=len(bundle.claims),
        )
        if existing_report is not None:
            report = existing_report.model_copy(
                update={
                    "verdict": ValidationVerdict.ABSTAINED,
                    "is_grounded": False,
                    "rejection_reason": reason,
                }
            )
        else:
            report = GroundingValidationReport(
                verdict=ValidationVerdict.ABSTAINED,
                is_grounded=False,
                faithfulness_ratio=0.0,
                unsupported_claim_rate=0.0,
                citation_precision=0.0,
                total_propositions=0,
                entailed_propositions=0,
                unsupported_propositions=0,
                contradicted_propositions=0,
                indeterminate_propositions=0,
                modality_violations_count=0,
                propositions=[],
                modality_evaluations=[],
                rejection_reason=reason,
                diagnostics=[f"Abstention triggered: {category.value} - {reason}"],
            )
        return GroundedAnswer(
            query=query,
            target_language=target_language,
            answer_text=answer_text,
            status=GroundedAnswerStatus.ABSTAINED,
            propositions=[],
            citations=[],
            variation_summary=None,
            validation_report=report,
            abstention=abstention_payload,
            provenance=provenance,
            created_at=utc_now(),
        )


__all__ = [
    "GroundedQAService",
    "ModalityEntailmentValidator",
]
