/**
 * Grounded Q&A and entailment contracts mirroring Phase 10 Section 26.6.
 */

export type AnswerStatus = "FULLY_GROUNDED" | "PARTIALLY_GROUNDED" | "ABSTAINED";

export type EntailmentStatus = "ENTAILED" | "NEUTRAL" | "CONTRADICTED";

export interface PropositionBinding {
  proposition_text: string;
  claim_id: string;
  evidence_ref: string;
  entailment_status: EntailmentStatus;
}

export interface GroundedGenerationRequest {
  raw_query: string;
  target_language?: "tam" | "eng";
  craft_scope?: string | null;
  retrieval_trace_id?: string | null;
}

export interface GroundedAnswerResponse {
  answer_text: string | null;
  answer_status: AnswerStatus;
  propositions: PropositionBinding[];
  variation_summary?: string | null;
  abstention_detail?: Record<string, unknown> | null;
  retrieval_trace_id: string;
  generation_trace_id: string;
}
