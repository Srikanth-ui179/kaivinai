/**
 * Evidence stream and opaque token resolution contracts mirroring Phase 10 Section 7.2.
 */

export interface EvidenceResolutionRequest {
  evidence_ref: string;
  requested_quality?: string | null;
}

export interface EvidenceStreamResponse {
  evidence_ref: string;
  media_type: string;
  presigned_url: string;
  expires_in_seconds: number;
  delivery_rights: Record<string, unknown>;
  start_ms?: number | null;
  end_ms?: number | null;
  box_x?: number | null;
  box_y?: number | null;
  box_w?: number | null;
  box_h?: number | null;
}
