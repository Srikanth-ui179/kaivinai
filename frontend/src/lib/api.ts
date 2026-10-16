/**
 * Strongly typed authoritative backend API client boundary for Kaivinai.
 *
 * Untrusted Presentation Invariant (Phase 11 & Phase 10):
 * - Next.js presentation client possesses zero direct database or storage credentials.
 * - All backend operations flow strictly through the authoritative FastAPI gateway (/v1/* and /health/*).
 * - Implements typed methods for all 28 canonical endpoints.
 * - Automatically injects presentation session tokens and correlation IDs.
 * - Handles safe domain error serialization without leaking stack traces or storage keys.
 */

import {
  APIErrorDetail,
  APIErrorResponse,
  AsyncJobResponse,
  CandidateClaimsListResponse,
  ClaimDetailResponse,
  ClaimRelationshipsResponse,
  ClaimReviewHistoryResponse,
  ClaimReviewRequest,
  ClaimReviewResponse,
  ClaimsListResponse,
  ClaimVersionDetail,
  DirectUploadResponse,
  EvidenceResolutionRequest,
  EvidenceStreamResponse,
  FidelityValidationRequest,
  FidelityValidationResponse,
  GroundedAnswerResponse,
  GroundedGenerationRequest,
  HealthLiveResponse,
  HealthReadyResponse,
  IngestionJobResponse,
  IngestionRequest,
  KnowledgeClaimResponse,
  LoginRequest,
  LogoutRequest,
  LogoutResponse,
  MediaAssetResponse,
  MediaUploadInitiateRequest,
  MediaUploadInitiateResponse,
  MediaUploadVerifyRequest,
  PaginationParams,
  RefreshTokenRequest,
  RegisterRequest,
  RequestOptions,
  RetrievalRequest,
  RetrievalResponse,
  ReviewEventDetail,
  TanglishAnalysisRequest,
  TanglishAnalysisResponse,
  TermCreateRequest,
  TermResponse,
  TermUpdateRequest,
  TokenResponse,
  UserProfile,
} from "./types";

export class KaivinaiAPIError extends Error {
  public readonly code: string;
  public readonly status: number;
  public readonly details?: Record<string, unknown> | null;
  public readonly correlationId?: string | null;

  constructor(status: number, errorDetail: APIErrorDetail) {
    super(errorDetail.message || `API request failed with status ${status}`);
    this.name = "KaivinaiAPIError";
    this.status = status;
    this.code = errorDetail.code || "API_ERROR";
    this.details = errorDetail.details ?? null;
    this.correlationId = errorDetail.correlation_id ?? null;
  }
}

export class KaivinaiClient {
  private readonly baseUrl: string;
  private tokenProvider: (() => string | null) | null = null;

  constructor(baseUrl?: string) {
    this.baseUrl = (
      baseUrl ||
      (typeof process !== "undefined" && process.env?.NEXT_PUBLIC_API_URL) ||
      "http://localhost:8000"
    ).replace(/\/+$/, "");
  }

  /**
   * Set a dynamic token resolver for presentation-layer session management.
   */
  public setTokenProvider(provider: () => string | null): void {
    this.tokenProvider = provider;
  }

  /**
   * Core request dispatcher with correlation propagation and safe error deserialization.
   */
  private async request<T>(path: string, options: RequestOptions = {}): Promise<T> {
    const url = new URL(`${this.baseUrl}${path.startsWith("/") ? path : `/${path}`}`);

    if (options.params) {
      Object.entries(options.params).forEach(([key, val]) => {
        if (val !== undefined && val !== null) {
          url.searchParams.append(key, String(val));
        }
      });
    }

    const headers: Record<string, string> = {
      Accept: "application/json",
      ...(options.headers as Record<string, string>),
    };

    // Body handling: set Content-Type if not FormData
    if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }

    // Correlation ID tracking
    const correlationId =
      options.correlationId ||
      `req_${Date.now()}_${Math.random().toString(36).substring(2, 9)}`;
    headers["X-Request-ID"] = correlationId;
    headers["X-Correlation-ID"] = correlationId;

    // Optional Idempotency key
    if (options.idempotencyKey) {
      headers["Idempotency-Key"] = options.idempotencyKey;
    }

    // Token resolution: explicit option token > token provider
    const token = options.token ?? (this.tokenProvider ? this.tokenProvider() : null);
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }

    const fetchOptions: RequestInit = {
      ...options,
      headers,
    };

    let response: Response;
    try {
      response = await fetch(url.toString(), fetchOptions);
    } catch (networkErr) {
      throw new KaivinaiAPIError(0, {
        code: "NETWORK_ERROR",
        message:
          networkErr instanceof Error
            ? networkErr.message
            : "Network connection to authoritative backend failed",
        details: { url: url.toString() },
        correlation_id: correlationId,
      });
    }

    // Handle 204 No Content
    if (response.status === 204) {
      return {} as T;
    }

    let payload: unknown;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }

    if (!response.ok) {
      const errEnvelope = payload as APIErrorResponse | null;
      if (errEnvelope && errEnvelope.error) {
        throw new KaivinaiAPIError(response.status, errEnvelope.error);
      }
      throw new KaivinaiAPIError(response.status, {
        code: `HTTP_${response.status}`,
        message: response.statusText || "Request failed",
        details: typeof payload === "object" ? (payload as Record<string, unknown>) : null,
        correlation_id: correlationId,
      });
    }

    return payload as T;
  }

  // =========================================================================
  // 1. System Health Probes (/health/*)
  // =========================================================================
  public readonly health = {
    getLive: (): Promise<HealthLiveResponse> => {
      return this.request<HealthLiveResponse>("/health/live", { method: "GET" });
    },
    getReady: (): Promise<HealthReadyResponse> => {
      return this.request<HealthReadyResponse>("/health/ready", { method: "GET" });
    },
  };

  // =========================================================================
  // 2. Authentication & Session Management (/v1/auth/*)
  // =========================================================================
  public readonly auth = {
    register: (payload: RegisterRequest): Promise<UserProfile> => {
      return this.request<UserProfile>("/v1/auth/register", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
    login: (payload: LoginRequest): Promise<TokenResponse> => {
      return this.request<TokenResponse>("/v1/auth/login", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
    refresh: (payload: RefreshTokenRequest): Promise<TokenResponse> => {
      return this.request<TokenResponse>("/v1/auth/refresh", {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
    logout: (payload?: LogoutRequest, options?: RequestOptions): Promise<LogoutResponse> => {
      return this.request<LogoutResponse>("/v1/auth/logout", {
        method: "POST",
        body: payload ? JSON.stringify(payload) : undefined,
        ...options,
      });
    },
    getMe: (options?: RequestOptions): Promise<UserProfile> => {
      return this.request<UserProfile>("/v1/auth/me", {
        method: "GET",
        ...options,
      });
    },
  };

  // =========================================================================
  // 3. Knowledge Claims & Retrieval (/v1/claims/*)
  // =========================================================================
  public readonly claims = {
    list: (
      params?: PaginationParams & { craft_scope?: string },
      options?: RequestOptions
    ): Promise<ClaimsListResponse> => {
      return this.request<ClaimsListResponse>("/v1/claims", {
        method: "GET",
        params: params as Record<string, string | number | boolean>,
        ...options,
      });
    },
    get: (claimId: string, options?: RequestOptions): Promise<KnowledgeClaimResponse> => {
      return this.request<KnowledgeClaimResponse>(`/v1/claims/${claimId}`, {
        method: "GET",
        ...options,
      });
    },
    history: (claimId: string, options?: RequestOptions): Promise<ClaimVersionDetail[]> => {
      return this.request<ClaimVersionDetail[]>(`/v1/claims/${claimId}/history`, {
        method: "GET",
        ...options,
      });
    },
    relationships: (
      claimId: string,
      options?: RequestOptions
    ): Promise<ClaimRelationshipsResponse> => {
      return this.request<ClaimRelationshipsResponse>(`/v1/claims/${claimId}/relationships`, {
        method: "GET",
        ...options,
      });
    },
    search: (payload: RetrievalRequest, options?: RequestOptions): Promise<RetrievalResponse> => {
      return this.request<RetrievalResponse>("/v1/claims/search", {
        method: "POST",
        body: JSON.stringify(payload),
        ...options,
      });
    },
  };

  // =========================================================================
  // 4. Grounded Q&A Generation (/v1/qa/*)
  // =========================================================================
  public readonly qa = {
    query: (
      payload: GroundedGenerationRequest,
      options?: RequestOptions
    ): Promise<GroundedAnswerResponse> => {
      return this.request<GroundedAnswerResponse>("/v1/qa/query", {
        method: "POST",
        body: JSON.stringify(payload),
        ...options,
      });
    },
  };

  // =========================================================================
  // 5. Vernacular Craft Terminology Glossary (/v1/terms/*)
  // =========================================================================
  public readonly terms = {
    list: (
      params?: {
        category?: string;
        status?: string;
        tradition_id?: string;
      },
      options?: RequestOptions
    ): Promise<TermResponse[]> => {
      return this.request<TermResponse[]>("/v1/terms", {
        method: "GET",
        params: params as Record<string, string | number | boolean>,
        ...options,
      });
    },
    get: (termId: string, options?: RequestOptions): Promise<TermResponse> => {
      return this.request<TermResponse>(`/v1/terms/${termId}`, {
        method: "GET",
        ...options,
      });
    },
    create: (payload: TermCreateRequest, options?: RequestOptions): Promise<TermResponse> => {
      return this.request<TermResponse>("/v1/terms", {
        method: "POST",
        body: JSON.stringify(payload),
        ...options,
      });
    },
    update: (
      termId: string,
      payload: TermUpdateRequest,
      options?: RequestOptions
    ): Promise<TermResponse> => {
      return this.request<TermResponse>(`/v1/terms/${termId}`, {
        method: "PUT",
        body: JSON.stringify(payload),
        ...options,
      });
    },
    validate: (
      payload: FidelityValidationRequest,
      options?: RequestOptions
    ): Promise<FidelityValidationResponse> => {
      return this.request<FidelityValidationResponse>("/v1/terms/validate", {
        method: "POST",
        body: JSON.stringify(payload),
        ...options,
      });
    },
    analyzeTanglish: (
      payload: TanglishAnalysisRequest,
      options?: RequestOptions
    ): Promise<TanglishAnalysisResponse> => {
      return this.request<TanglishAnalysisResponse>("/v1/terms/tanglish", {
        method: "POST",
        body: JSON.stringify(payload),
        ...options,
      });
    },
  };

  // =========================================================================
  // 6. Epistemic Review & Curation (/v1/review/*)
  // =========================================================================
  public readonly review = {
    listCandidates: (
      params?: PaginationParams & { tradition_id?: string },
      options?: RequestOptions
    ): Promise<CandidateClaimsListResponse> => {
      return this.request<CandidateClaimsListResponse>("/v1/review/candidates", {
        method: "GET",
        params: params as Record<string, string | number | boolean>,
        ...options,
      });
    },
    getClaim: (claimId: string, options?: RequestOptions): Promise<ClaimDetailResponse> => {
      return this.request<ClaimDetailResponse>(`/v1/review/claims/${claimId}`, {
        method: "GET",
        ...options,
      });
    },
    getHistory: (
      claimId: string,
      options?: RequestOptions
    ): Promise<ReviewEventDetail[]> => {
      return this.request<ReviewEventDetail[]>(`/v1/review/claims/${claimId}/history`, {
        method: "GET",
        ...options,
      });
    },
    reviewClaim: (
      claimId: string,
      payload: ClaimReviewRequest,
      options?: RequestOptions
    ): Promise<ClaimReviewResponse> => {
      return this.request<ClaimReviewResponse>(`/v1/review/claims/${claimId}`, {
        method: "POST",
        body: JSON.stringify(payload),
        ...options,
      });
    },
  };

  // =========================================================================
  // 7. Media Ingestion & Integrity (/v1/ingest/*)
  // =========================================================================
  public readonly ingest = {
    init: (
      payload: MediaUploadInitiateRequest,
      options?: RequestOptions
    ): Promise<MediaUploadInitiateResponse> => {
      return this.request<MediaUploadInitiateResponse>("/v1/ingest/init", {
        method: "POST",
        body: JSON.stringify(payload),
        ...options,
      });
    },
    verify: (
      payload: MediaUploadVerifyRequest,
      options?: RequestOptions
    ): Promise<MediaAssetResponse> => {
      return this.request<MediaAssetResponse>("/v1/ingest/verify", {
        method: "POST",
        body: JSON.stringify(payload),
        ...options,
      });
    },
    directUpload: (
      formData: FormData,
      options?: RequestOptions
    ): Promise<DirectUploadResponse> => {
      return this.request<DirectUploadResponse>("/v1/ingest/direct", {
        method: "POST",
        body: formData,
        ...options,
      });
    },
    getAsset: (assetId: string, options?: RequestOptions): Promise<MediaAssetResponse> => {
      return this.request<MediaAssetResponse>(`/v1/ingest/assets/${assetId}`, {
        method: "GET",
        ...options,
      });
    },
    dispatch: (
      payload: IngestionRequest,
      options?: RequestOptions
    ): Promise<IngestionJobResponse> => {
      return this.request<IngestionJobResponse>("/v1/ingest/dispatch", {
        method: "POST",
        body: JSON.stringify(payload),
        ...options,
      });
    },
  };

  // =========================================================================
  // 8. Secure Media Evidence Resolution (/v1/media/*)
  // =========================================================================
  public readonly media = {
    resolveEvidence: (
      payload: EvidenceResolutionRequest,
      options?: RequestOptions
    ): Promise<EvidenceStreamResponse> => {
      return this.request<EvidenceStreamResponse>("/v1/media/evidence/resolve", {
        method: "POST",
        body: JSON.stringify(payload),
        ...options,
      });
    },
  };

  // =========================================================================
  // 9. Asynchronous Job Tracking (/v1/jobs/*)
  // =========================================================================
  public readonly jobs = {
    getJobStatus: (jobId: string, options?: RequestOptions): Promise<AsyncJobResponse> => {
      return this.request<AsyncJobResponse>(`/v1/jobs/${jobId}`, {
        method: "GET",
        ...options,
      });
    },
  };
}

/**
 * Singleton API client instance for presentation client usage.
 */
export const apiClient = new KaivinaiClient();
