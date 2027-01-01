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
  ConsentDeedCreateRequest,
  ConsentDeedListResponse,
  ConsentDeedResponse,
  DirectUploadResponse,
  EvidenceResolutionRequest,
  EvidenceStreamResponse,
  FidelityValidationRequest,
  FidelityValidationResponse,
  GoogleAuthRequest,
  GoogleAuthUrlResponse,
  GroundedAnswerResponse,
  GroundedGenerationRequest,
  HealthLiveResponse,
  HealthReadyResponse,
  IngestionJobResponse,
  IngestionRequest,
  KnowledgeClaimResponse,
  LessonCreateRequest,
  LessonDetailResponse,
  LessonManualDocumentResponse,
  LessonManualIngestRequest,
  LessonManualIngestionResponse,
  LessonManualResponse,
  LessonQARequest,
  LessonQAResponse,
  LessonSummaryResponse,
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

const CANONICAL_TRADITION_IDS: Record<string, string> = {
  thanjavur_painting: "0192a000-0000-7000-8000-000000000001",
  swamimalai_bronze: "0192a000-0000-7000-8000-000000000002",
  wood_carving: "0192a000-0000-7000-8000-000000000003",
  sikalnayakanpet_kalamkari: "0192a000-0000-7000-8000-000000000004",
  kanchipuram_silk: "0192a000-0000-7000-8000-000000000005",
};

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function resolveCanonicalTraditionId(scope?: string | null): string | undefined {
  if (!scope) return undefined;
  const trimmed = scope.trim();
  if (!trimmed) return undefined;
  if (UUID_PATTERN.test(trimmed)) return trimmed;
  return CANONICAL_TRADITION_IDS[trimmed.toLowerCase()];
}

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
  private readonly unconfiguredError: string | null = null;
  private tokenProvider: (() => string | null) | null = null;

  constructor(baseUrl?: string) {
    const envUrl = process.env.NEXT_PUBLIC_API_URL;
    const hasRewriteProxy = process.env.NEXT_PUBLIC_HAS_BACKEND_REWRITE === "true";

    if (baseUrl) {
      // 1. Explicit baseUrl parameter (highest precedence, used in unit/contract tests)
      this.baseUrl = baseUrl.replace(/\/+$/, "");
    } else if (envUrl && (envUrl.startsWith("http://") || envUrl.startsWith("https://"))) {
      // 2. Direct external backend URL specified via NEXT_PUBLIC_API_URL
      this.baseUrl = envUrl.replace(/\/+$/, "");
    } else if (hasRewriteProxy) {
      // 3. Same-origin rewrite proxy configured via BACKEND_API_URL or NEXT_PUBLIC_API_URL at build time
      this.baseUrl = "";
    } else if (typeof window !== "undefined") {
      // 4. Running in browser:
      if (window.location.protocol === "https:" || process.env.NODE_ENV === "production") {
        // In production HTTPS (e.g. Vercel), no backend URL and no rewrite proxy were configured.
        // Do NOT silently fall back to relative paths or localhost.
        this.baseUrl = "";
        this.unconfiguredError =
          "Kaivinai production API gateway is not configured. Neither NEXT_PUBLIC_API_URL nor BACKEND_API_URL was provided at build time. No production backend is deployed or reachable.";
      } else {
        // Local HTTP development default (e.g. http://localhost:3000 -> http://localhost:8000)
        this.baseUrl = "http://localhost:8000";
      }
    } else if (process.env.NODE_ENV === "production") {
      // 5. Node SSR production environment with no backend configured
      this.baseUrl = "";
      this.unconfiguredError =
        "Kaivinai production API gateway is not configured. Neither NEXT_PUBLIC_API_URL nor BACKEND_API_URL was provided at build time. No production backend is deployed or reachable.";
    } else {
      // 6. Node local development / test default
      this.baseUrl = "http://localhost:8000";
    }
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
    const cleanPath = path.startsWith("/") ? path : `/${path}`;
    const fullTarget = `${this.baseUrl}${cleanPath}`;
    const url =
      fullTarget.startsWith("http://") || fullTarget.startsWith("https://")
        ? new URL(fullTarget)
        : new URL(
            fullTarget,
            typeof window !== "undefined" && window.location.origin
              ? window.location.origin
              : "http://localhost:3000"
          );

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

    // Fail-fast when production API gateway is not configured
    if (this.unconfiguredError) {
      throw new KaivinaiAPIError(0, {
        code: "CONFIGURATION_ERROR",
        message: this.unconfiguredError,
        details: {
          configured: false,
          missingEnvVars: ["NEXT_PUBLIC_API_URL", "BACKEND_API_URL"],
        },
        correlation_id: correlationId,
      });
    }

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
      let fallbackResponse: Response | null = null;
      if (
        typeof window !== "undefined" &&
        window.location &&
        window.location.origin &&
        this.baseUrl &&
        url.origin !== window.location.origin
      ) {
        try {
          const fallbackUrl = new URL(cleanPath, window.location.origin);
          if (options.params) {
            Object.entries(options.params).forEach(([key, val]) => {
              if (val !== undefined && val !== null) {
                fallbackUrl.searchParams.append(key, String(val));
              }
            });
          }
          fallbackResponse = await fetch(fallbackUrl.toString(), fetchOptions);
        } catch {
          fallbackResponse = null;
        }
      }

      if (fallbackResponse) {
        response = fallbackResponse;
      } else {
        const origMsg =
          networkErr instanceof Error
            ? networkErr.message
            : "Network connection to authoritative backend failed";
        const isGenericFetchFailure =
          origMsg === "Failed to fetch" ||
          origMsg.includes("NetworkError") ||
          origMsg.includes("network error") ||
          origMsg.includes("Load failed");
        const friendlyMsg = isGenericFetchFailure
          ? "Unable to connect to the Kaivinai archive gateway. The backend service is currently offline or unreachable."
          : origMsg;

        throw new KaivinaiAPIError(0, {
          code: "NETWORK_ERROR",
          message: friendlyMsg,
          details: { url: url.toString(), originalError: origMsg },
          correlation_id: correlationId,
        });
      }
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

      const isProxy404 = response.status === 404 && this.baseUrl === "";
      const defaultMessage = isProxy404
        ? "API route not found on gateway. Verify that the backend service is deployed and the rewrite destination is reachable."
        : response.statusText || "Request failed";

      throw new KaivinaiAPIError(response.status, {
        code: `HTTP_${response.status}`,
        message: defaultMessage,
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
    getGoogleUrl: (
      redirectUri?: string,
      options?: RequestOptions
    ): Promise<GoogleAuthUrlResponse> => {
      return this.request<GoogleAuthUrlResponse>("/v1/auth/google/url", {
        method: "GET",
        params: redirectUri ? { redirect_uri: redirectUri } : undefined,
        ...options,
      });
    },
    googleLogin: (
      payload: GoogleAuthRequest,
      options?: RequestOptions
    ): Promise<TokenResponse> => {
      return this.request<TokenResponse>("/v1/auth/google", {
        method: "POST",
        body: JSON.stringify(payload),
        ...options,
      });
    },
  };

  // =========================================================================
  // 3. Knowledge Claims & Retrieval (/v1/claims/*)
  // =========================================================================
  public readonly claims = {
    list: (
      params?: PaginationParams & {
        craft_scope?: string;
        tradition_id?: string;
        craft_category?: string;
      },
      options?: RequestOptions
    ): Promise<ClaimsListResponse> => {
      const resolvedTraditionId =
        params?.tradition_id ?? resolveCanonicalTraditionId(params?.craft_scope);
      const queryParams: Record<string, string | number | boolean | undefined> = {
        limit: params?.limit,
        offset: params?.offset,
        tradition_id: resolvedTraditionId,
        craft_category: params?.craft_category,
      };
      return this.request<ClaimsListResponse>("/v1/claims", {
        method: "GET",
        params: queryParams,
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

  // =========================================================================
  // 10. Lessons, Manuals & Grounded Q&A (/v1/lessons/*)
  // =========================================================================
  public readonly lessons = {
    list: (
      params?: { limit?: number; offset?: number },
      options?: RequestOptions
    ): Promise<LessonSummaryResponse[]> => {
      const q = new URLSearchParams();
      if (params?.limit != null) q.set("limit", String(params.limit));
      if (params?.offset != null) q.set("offset", String(params.offset));
      const qs = q.toString() ? `?${q.toString()}` : "";
      return this.request<LessonSummaryResponse[]>(`/v1/lessons${qs}`, {
        method: "GET",
        ...options,
      });
    },
    get: (lessonId: string, options?: RequestOptions): Promise<LessonDetailResponse> => {
      return this.request<LessonDetailResponse>(`/v1/lessons/${lessonId}`, {
        method: "GET",
        ...options,
      });
    },
    getActiveManual: (
      lessonId: string,
      options?: RequestOptions
    ): Promise<LessonManualResponse> => {
      return this.request<LessonManualResponse>(`/v1/lessons/${lessonId}/manuals/active`, {
        method: "GET",
        ...options,
      });
    },
    getActiveManualDocument: (
      lessonId: string,
      options?: RequestOptions
    ): Promise<LessonManualDocumentResponse> => {
      return this.request<LessonManualDocumentResponse>(
        `/v1/lessons/${lessonId}/manuals/active/document`,
        {
          method: "GET",
          ...options,
        }
      );
    },
    askQuestion: (
      lessonId: string,
      payload: LessonQARequest,
      options?: RequestOptions
    ): Promise<LessonQAResponse> => {
      return this.request<LessonQAResponse>(`/v1/lessons/${lessonId}/qa`, {
        method: "POST",
        body: JSON.stringify(payload),
        ...options,
      });
    },
    create: (
      payload: LessonCreateRequest,
      options?: RequestOptions
    ): Promise<LessonDetailResponse> => {
      return this.request<LessonDetailResponse>("/v1/lessons", {
        method: "POST",
        body: JSON.stringify(payload),
        ...options,
      });
    },
    listMine: (
      params?: { limit?: number; offset?: number },
      options?: RequestOptions
    ): Promise<LessonSummaryResponse[]> => {
      const q = new URLSearchParams();
      if (params?.limit != null) q.set("limit", String(params.limit));
      if (params?.offset != null) q.set("offset", String(params.offset));
      const qs = q.toString() ? `?${q.toString()}` : "";
      return this.request<LessonSummaryResponse[]>(`/v1/lessons/mine${qs}`, {
        method: "GET",
        ...options,
      });
    },
    publish: (
      lessonId: string,
      options?: RequestOptions
    ): Promise<LessonDetailResponse> => {
      return this.request<LessonDetailResponse>(`/v1/lessons/${lessonId}/publish`, {
        method: "POST",
        ...options,
      });
    },
    listManuals: (
      lessonId: string,
      options?: RequestOptions
    ): Promise<LessonManualResponse[]> => {
      return this.request<LessonManualResponse[]>(`/v1/lessons/${lessonId}/manuals`, {
        method: "GET",
        ...options,
      });
    },
    ingestManual: (
      lessonId: string,
      payload: LessonManualIngestRequest,
      options?: RequestOptions
    ): Promise<LessonManualIngestionResponse> => {
      return this.request<LessonManualIngestionResponse>(
        `/v1/lessons/${lessonId}/manuals`,
        {
          method: "POST",
          body: JSON.stringify(payload),
          ...options,
        }
      );
    },
  };

  // =========================================================================
  // 11. Sovereign Artisan Consent Deeds (/v1/consent/*)
  // =========================================================================
  public readonly consent = {
    listDeeds: (
      params?: { artisan_id?: string; include_revoked?: boolean },
      options?: RequestOptions
    ): Promise<ConsentDeedListResponse> => {
      return this.request<ConsentDeedListResponse>("/v1/consent/deeds", {
        method: "GET",
        params: params as Record<string, string | number | boolean>,
        ...options,
      });
    },
    createDeed: (
      payload: ConsentDeedCreateRequest,
      options?: RequestOptions
    ): Promise<ConsentDeedResponse> => {
      return this.request<ConsentDeedResponse>("/v1/consent/deeds", {
        method: "POST",
        body: JSON.stringify(payload),
        ...options,
      });
    },
    revokeDeed: (
      deedId: string,
      options?: RequestOptions
    ): Promise<ConsentDeedResponse> => {
      return this.request<ConsentDeedResponse>(`/v1/consent/deeds/${deedId}/revoke`, {
        method: "POST",
        ...options,
      });
    },
  };
}

/**
 * Singleton API client instance for presentation client usage.
 */
export const apiClient = new KaivinaiClient();
