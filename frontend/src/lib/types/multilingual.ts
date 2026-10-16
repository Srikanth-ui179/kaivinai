/**
 * Multilingual engine & vernacular glossary contracts mirroring Phase 10 Section 15 & Phase 7.
 */

export type TermCategory =
  | "MATERIAL"
  | "TOOL"
  | "PROCESS"
  | "TECHNIQUE"
  | "TACIT_CUE"
  | "TABOO_WARNING"
  | "GENERAL";

export type TermStatus =
  | "PROVISIONAL"
  | "CANONICAL"
  | "DEPRECATED"
  | "SUPERSEDED";

export type TermApprovalAuthority =
  | "MASTER_ARTISAN_WORKSHOP"
  | "COMMUNITY_CONSENSUS"
  | "PROVISIONAL_SUGGESTION";

export interface RegionalVariationPayload {
  region: string;
  variation_description: string;
  local_term?: string | null;
  artisan_id?: string | null;
}

export interface TermCreateRequest {
  term_original: string;
  language_code?: string;
  script_code?: string;
  transliteration_iso15919?: string | null;
  transliteration_learner?: string | null;
  gloss_english?: string | null;
  context_description?: string | null;
  tradition_id?: string | null;
  category?: TermCategory;
  status?: TermStatus;
  authority?: TermApprovalAuthority;
  validated_aliases?: string[];
  candidate_retrieval_aliases?: string[];
  regional_variations?: RegionalVariationPayload[];
  cultural_restrictions?: string[];
  evidence_anchor_ids?: string[];
  claim_ids?: string[];
}

export interface TermUpdateRequest {
  expected_version: number;
  term_original?: string | null;
  language_code?: string | null;
  script_code?: string | null;
  transliteration_iso15919?: string | null;
  transliteration_learner?: string | null;
  gloss_english?: string | null;
  context_description?: string | null;
  tradition_id?: string | null;
  category?: TermCategory | null;
  status?: TermStatus | null;
  authority?: TermApprovalAuthority | null;
  validated_aliases?: string[] | null;
  candidate_retrieval_aliases?: string[] | null;
  cultural_restrictions?: string[] | null;
  change_note?: string | null;
}

export interface TermResponse {
  id: string;
  term_original: string;
  language_code: string;
  script_code: string;
  transliteration_iso15919?: string | null;
  transliteration_learner?: string | null;
  gloss_english?: string | null;
  context_description?: string | null;
  tradition_id?: string | null;
  category: TermCategory;
  status: TermStatus;
  authority: TermApprovalAuthority;
  validated_aliases: string[];
  candidate_retrieval_aliases: string[];
  regional_variations: RegionalVariationPayload[];
  conflicting_meanings: string[];
  cultural_restrictions: string[];
  evidence_anchor_ids: string[];
  claim_ids: string[];
  version: number;
  superseded_by_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface FidelityValidationRequest {
  source_text: string;
  target_text: string;
  preserved_terms?: string[] | null;
}

export interface FidelityValidationResponse {
  fidelity_status: "FAITHFUL" | "UNFAITHFUL" | "BORDERLINE";
  score: number;
  detected_violations: Array<{
    violation_type: string;
    description: string;
    affected_term?: string | null;
  }>;
  preserved_terms_count: number;
  missing_terms: string[];
}

export interface TanglishAnalysisRequest {
  query: string;
  tradition_id?: string | null;
}

export interface TanglishAnalysisResponse {
  raw_query: string;
  normalized_tamil_query?: string | null;
  transliterated_query?: string | null;
  resolved_terms: Array<{
    original_token: string;
    resolved_canonical_term: string;
    confidence: number;
  }>;
  confidence: number;
}
