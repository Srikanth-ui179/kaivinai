/**
 * Epistemic review and curation contracts mirroring Phase 10 Section 14.
 */

import { ClaimStatus } from "./claims";

export type ReviewAction =
  | "APPROVE"
  | "REJECT"
  | "REQUEST_CHANGES"
  | "COMMENT"
  | "CORRECT"
  | "FLAG_FOR_ATTENTION"
  | "VERIFY"
  | "REVISE_AND_APPROVE"; // Canonical alias for CORRECT

export interface ClaimReviewRequest {
  action: ReviewAction;
  commentary?: string | null;
  corrected_assertion?: string | null;
  corrected_normalized_en?: string | null;
}

export interface ClaimReviewResponse {
  claim_id: string;
  status: ClaimStatus;
  action: string;
  reviewer_id: string;
  reviewer_role: string;
  version_number?: number | null;
  is_canonical: boolean;
  commentary?: string | null;
  review_event_id: string;
}

export interface ReviewCandidate {
  id: string;
  lineage_id: string;
  artisan_id: string;
  tradition_id: string;
  claim_type: string;
  assertion_original: string;
  assertion_normalized_en?: string | null;
  status: ClaimStatus;
  created_at: string;
  updated_at: string;
}

export interface CandidateClaimsListResponse {
  items: ReviewCandidate[];
  candidates?: ReviewCandidate[];
  total: number;
  limit: number;
  offset: number;
}

export interface ClaimVersionDetail {
  id: string;
  version_number: number;
  assertion_snapshot: string;
  change_summary?: string | null;
  is_latest_version: boolean;
  is_current_approved_version: boolean;
  assertion_original?: string;
  assertion_normalized_en?: string | null;
  status?: string;
  created_at: string;
}

export interface EvidenceAnchorDetail {
  id: string;
  master_media_id: string;
  media_segment_id?: string | null;
  keyframe_id?: string | null;
  anchor_type?: string;
  transcript_id?: string | null;
  confidence_score?: number | null;
  created_at?: string;
}

export interface ReviewEventDetail {
  id: string;
  action: string;
  reviewer_id: string;
  reviewer_role: string;
  previous_status?: string;
  new_status?: string;
  commentary?: string | null;
  created_at: string;
}

export type ReviewEventResponse = ReviewEventDetail;

export interface ClaimDetailResponse {
  claim: ReviewCandidate;
  versions: ClaimVersionDetail[];
  evidence_anchors: EvidenceAnchorDetail[];
  review_events: ReviewEventDetail[];
}

export interface ClaimReviewHistoryResponse {
  claim_id: string;
  review_events: ReviewEventDetail[];
}

