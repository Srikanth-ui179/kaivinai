/**
 * Knowledge claim and retrieval contracts mirroring Phase 10 Sections 26.4 & 26.5.
 */

export type ClaimStatus =
  | "CANDIDATE"
  | "CURATOR_VERIFIED"
  | "ARTISAN_APPROVED"
  | "SUPERSEDED"
  | "REJECTED";

export interface EvidenceAnchorResponse {
  evidence_ref: string;
  media_type: "VIDEO" | "AUDIO" | "IMAGE" | "TRANSCRIPT";
  temporal_bounds?: [number, number] | null;
  spatial_bounds?: number[] | null;
  transcript_excerpt?: string | null;
}

export interface KnowledgeClaimResponse {
  claim_id: string;
  version: string;
  assertion_native: string;
  assertion_normalized_en?: string | null;
  language: string;
  tradition_id: string;
  artisan_id: string;
  claim_type: string;
  lifecycle_status: string;
  is_current_approved_version: boolean;
  evidence_anchors: EvidenceAnchorResponse[];
  created_at: string;
}

export interface ClaimsListResponse {
  claims: KnowledgeClaimResponse[];
  total: number;
  limit: number;
  offset: number;
}

export interface ClaimRelationshipResponse {
  relationship_id: string;
  source_claim_id: string;
  target_claim_id: string;
  relationship_type: string;
  description?: string | null;
}

export interface ClaimRelationshipsResponse {
  claim_id: string;
  relationships: ClaimRelationshipResponse[];
}

export interface RetrievalRequest {
  query_text: string;
  query_language?: "tam" | "eng" | "tanglish";
  craft_scope?: string | null;
  max_candidates?: number;
  include_variations?: boolean;
}

export interface RetrievalResponse {
  retrieval_trace_id: string;
  claims: KnowledgeClaimResponse[];
  evidence_bundle_ref: string;
  candidate_count: number;
}

