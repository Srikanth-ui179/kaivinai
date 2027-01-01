/**
 * Explicit artisan consent deed types matching /v1/consent/* contracts.
 */

export type AccessScope = "PUBLIC" | "RESEARCH_ONLY" | "RESTRICTED_COMMUNITY";

export type UsageRights =
  | "EDUCATIONAL_NON_COMMERCIAL"
  | "ALL_RIGHTS_RESERVED"
  | "CUSTOM_TERMS";

export interface ConsentDeedCreateRequest {
  access_scope: AccessScope;
  usage_rights: UsageRights;
  allows_ai_processing: boolean;
  allows_evaluation_use: boolean;
  affirmative_consent_confirmed: boolean;
  terms_text?: string | null;
  tradition_id?: string | null;
  artisan_id?: string | null;
  media_asset_id?: string | null;
}

export interface ConsentDeedResponse {
  id: string;
  artisan_id: string;
  media_asset_id: string | null;
  claim_id: string | null;
  access_scope: AccessScope;
  usage_rights: UsageRights;
  allows_ai_processing: boolean;
  allows_evaluation_use: boolean;
  terms_text: string | null;
  is_revoked: boolean;
  revoked_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConsentDeedListResponse {
  artisan_id: string;
  deeds: ConsentDeedResponse[];
}
