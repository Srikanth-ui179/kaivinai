/**
 * Core API wire contracts, envelopes, and common parameters.
 * Strictly mirrors Phase 10 API contracts in docs/API_CONTRACTS.md.
 */

export interface APIErrorDetail {
  code: string;
  message: string;
  details?: Record<string, unknown> | null;
  correlation_id?: string | null;
}

export interface APIErrorResponse {
  error: APIErrorDetail;
}

export interface HealthLiveResponse {
  status: "alive" | "live" | string;
  service?: string;
  timestamp?: string;
}

export interface HealthReadyChecks {
  database?: boolean | "connected" | "disconnected" | string;
  redis?: boolean | "connected" | "disconnected" | string;
}

export interface HealthReadyResponse {
  status: "ready" | "not_ready" | "degraded" | string;
  database?: "connected" | "disconnected" | string;
  redis?: "connected" | "disconnected" | string;
  service?: string;
  checks?: HealthReadyChecks;
  timestamp?: string;
}

export interface PaginationParams {
  limit?: number;
  offset?: number;
}

export interface RequestOptions extends RequestInit {
  params?: Record<string, string | number | boolean | undefined | null>;
  token?: string | null;
  correlationId?: string;
  idempotencyKey?: string;
}
