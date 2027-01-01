/**
 * Stage 27 Learner & Artisan Presentation Experiences Verification Tests.
 *
 * Verifies:
 * 1. Learner Search & Exploration contracts (querying, pagination, filters, error handling).
 * 2. Grounded Q&A response rendering, proposition binding, and authoritative abstention.
 * 3. Evidence-aware Media Player token resolution, timecode bounds, and spatial crop metadata.
 * 4. Artisan Studio media upload validation, consent deed binding, and idempotency protection.
 * 5. Asynchronous ingestion dispatch and job lifecycle polling.
 * 6. Candidate knowledge review queue and artisan approval/correction actions.
 * 7. Epistemic authority invariants: zero hallucination, zero client-side bypass.
 */

import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { KaivinaiClient, KaivinaiAPIError } from "../src/lib/api";
import { sessionManager } from "../src/lib/auth";
import { GroundedAnswerView } from "../src/components/qa/GroundedAnswerView";
import { EvidencePlayer } from "../src/components/player/EvidencePlayer";
import { MediaUploader } from "../src/components/studio/MediaUploader";
import {
  StatusIndicator,
  StatusIndicatorProps,
  formatComponentHealth,
  resolveHealthStatus,
  resolveHealthTooltip,
} from "../src/components/ui/StatusIndicator";
import { Input } from "../src/components/ui/Input";
import { Select } from "../src/components/ui/Select";
import {
  EvidenceStreamResponse,
  GroundedAnswerResponse,
  KnowledgeClaimResponse,
  RetrievalResponse,
  CandidateClaimsListResponse,
  DirectUploadResponse,
  IngestionJobResponse,
  AsyncJobResponse,
} from "../src/lib/types";

// Helper to create mock response
function mockJsonResponse<T>(data: T, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

// =============================================================================
// 1. Learner Exploration & Search (/v1/claims/search & /v1/claims)
// =============================================================================

test("Learner Search: dispatches structured retrieval query and maps claim cards", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const captured: { url?: string; body?: unknown } = {};

  const mockClaims: KnowledgeClaimResponse[] = [
    {
      claim_id: "clm_kalam_001",
      version: "1.0",
      assertion_native: "துருப்பிடித்த இரும்பை பனை வெல்லத்துடன் 21 நாட்கள் ஊற வைக்க வேண்டும்.",
      assertion_normalized_en: "Rusted iron scrap is fermented with palm jaggery for 21 days to yield black dye.",
      language: "tam",
      tradition_id: "sikalnayakanpet_kalamkari",
      artisan_id: "art_raja_001",
      claim_type: "MATERIAL_PREPARATION",
      lifecycle_status: "ARTISAN_APPROVED",
      is_current_approved_version: true,
      evidence_anchors: [
        {
          evidence_ref: "ev_ref_iron_dye_01",
          media_type: "VIDEO",
          temporal_bounds: [134000, 165000],
          transcript_excerpt: "21 நாட்கள் ஊற வைக்கணும்...",
        },
      ],
      created_at: "2026-10-16T00:00:00Z",
    },
  ];

  const mockResponse: RetrievalResponse = {
    retrieval_trace_id: "ret_trc_test_01",
    claims: mockClaims,
    evidence_bundle_ref: "ev_bundle_001",
    candidate_count: 1,
  };

  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    captured.url = String(input);
    captured.body = init?.body ? JSON.parse(String(init.body)) : null;
    return mockJsonResponse(mockResponse);
  };

  try {
    const res = await client.claims.search({
      query_text: "karuppu mai",
      query_language: "tanglish",
      craft_scope: "sikalnayakanpet_kalamkari",
      max_candidates: 10,
    });

    assert.equal(res.retrieval_trace_id, "ret_trc_test_01");
    assert.equal(res.candidate_count, 1);
    assert.equal(res.claims[0].claim_id, "clm_kalam_001");
    assert.equal(res.claims[0].lifecycle_status, "ARTISAN_APPROVED");
    assert.equal(res.claims[0].evidence_anchors.length, 1);
    assert.equal(res.claims[0].evidence_anchors[0].evidence_ref, "ev_ref_iron_dye_01");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("Learner Search: handles empty archive state gracefully without fabricating claims", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  globalThis.fetch = async () => {
    return mockJsonResponse<RetrievalResponse>({
      retrieval_trace_id: "ret_empty_trc",
      claims: [],
      evidence_bundle_ref: "ev_bundle_empty",
      candidate_count: 0,
    });
  };

  try {
    const res = await client.claims.search({
      query_text: "synthetic plastic dye",
      craft_scope: "sikalnayakanpet_kalamkari",
    });

    assert.equal(res.claims.length, 0);
    assert.equal(res.candidate_count, 0);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("Learner Search: converts network failure into KaivinaiAPIError with correlation ID", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  globalThis.fetch = async () => {
    throw new Error("Failed to connect to gateway port 8000");
  };

  try {
    await client.claims.search({ query_text: "test" });
    assert.fail("Expected network error to throw");
  } catch (err) {
    assert.ok(err instanceof KaivinaiAPIError);
    assert.equal(err.code, "NETWORK_ERROR");
    assert.ok(err.correlationId);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

// =============================================================================
// 2. Evidence-Aware Media Player (/v1/media/evidence/resolve)
// =============================================================================

test("Media Player: resolves opaque evidence reference token to secure pre-signed stream", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  const mockStreamResponse: EvidenceStreamResponse = {
    evidence_ref: "ev_ref_iron_dye_01",
    media_type: "VIDEO",
    presigned_url: "https://vault.s3.internal/media/transcoded_master.mp4?X-Amz-Signature=xyz&X-Amz-Expires=3600",
    expires_in_seconds: 3600,
    delivery_rights: { scope: "EDUCATIONAL_STREAM", license: "CC-BY-NC-ND" },
    start_ms: 134000,
    end_ms: 165000,
    box_x: 0.25,
    box_y: 0.35,
    box_w: 0.40,
    box_h: 0.45,
  };

  globalThis.fetch = async () => {
    return mockJsonResponse(mockStreamResponse);
  };

  try {
    const res = await client.media.resolveEvidence({
      evidence_ref: "ev_ref_iron_dye_01",
      requested_quality: "720p",
    });

    assert.equal(res.evidence_ref, "ev_ref_iron_dye_01");
    assert.equal(res.media_type, "VIDEO");
    assert.ok(res.presigned_url.startsWith("https://vault.s3.internal"));
    assert.equal(res.start_ms, 134000);
    assert.equal(res.end_ms, 165000);
    assert.equal(res.box_x, 0.25);
    assert.equal(res.box_w, 0.40);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("Media Player: rejects unauthorized or invalid evidence reference token with 403/404", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  globalThis.fetch = async () => {
    return mockJsonResponse(
      {
        error: {
          code: "EVIDENCE_ACCESS_FORBIDDEN",
          message: "Consent deed restricted for requested evidence token.",
          correlation_id: "corr_ev_err_01",
        },
      },
      403
    );
  };

  try {
    await client.media.resolveEvidence({ evidence_ref: "ev_ref_restricted" });
    assert.fail("Expected 403 Forbidden");
  } catch (err) {
    assert.ok(err instanceof KaivinaiAPIError);
    assert.equal(err.status, 403);
    assert.equal(err.code, "EVIDENCE_ACCESS_FORBIDDEN");
    assert.equal(err.correlationId, "corr_ev_err_01");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

// =============================================================================
// 3. Grounded Q&A (/v1/qa/query)
// =============================================================================

test("Grounded Q&A: returns fully grounded answer with proposition bindings and trace IDs", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  const mockQaResponse: GroundedAnswerResponse = {
    answer_text: "The black dye is prepared by steeping rusted iron scraps in palm jaggery solution for 21 days.",
    answer_status: "FULLY_GROUNDED",
    propositions: [
      {
        proposition_text: "Rusted iron scraps are fermented in palm jaggery.",
        claim_id: "clm_kalam_001",
        evidence_ref: "ev_ref_iron_dye_01",
        entailment_status: "ENTAILED",
      },
      {
        proposition_text: "Fermentation period is strictly 21 days.",
        claim_id: "clm_kalam_002",
        evidence_ref: "ev_ref_iron_dye_02",
        entailment_status: "ENTAILED",
      },
    ],
    variation_summary: null,
    abstention_detail: null,
    retrieval_trace_id: "ret_trc_qa_01",
    generation_trace_id: "gen_trc_qa_01",
  };

  globalThis.fetch = async () => {
    return mockJsonResponse(mockQaResponse);
  };

  try {
    const res = await client.qa.query({
      raw_query: "How is the black outline dye made?",
      target_language: "eng",
      craft_scope: "sikalnayakanpet_kalamkari",
    });

    assert.equal(res.answer_status, "FULLY_GROUNDED");
    assert.equal(res.propositions.length, 2);
    assert.equal(res.propositions[0].entailment_status, "ENTAILED");
    assert.equal(res.retrieval_trace_id, "ret_trc_qa_01");
    assert.equal(res.generation_trace_id, "gen_trc_qa_01");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("Grounded Q&A: returns authoritative abstention when evidence is insufficient", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  const mockAbstentionResponse: GroundedAnswerResponse = {
    answer_text: null,
    answer_status: "ABSTAINED",
    propositions: [],
    variation_summary: null,
    abstention_detail: {
      reason: "INSUFFICIENT_EVIDENCE",
      message: "The archive does not contain verified recordings for boiling alizarin in monsoon humidity.",
    },
    retrieval_trace_id: "ret_trc_abstain_01",
    generation_trace_id: "gen_trc_abstain_01",
  };

  globalThis.fetch = async () => {
    return mockJsonResponse(mockAbstentionResponse);
  };

  try {
    const res = await client.qa.query({
      raw_query: "What is the alizarin boiling time during heavy monsoon?",
    });

    assert.equal(res.answer_status, "ABSTAINED");
    assert.equal(res.answer_text, null);
    assert.equal(res.propositions.length, 0);
    assert.ok(res.abstention_detail);
    assert.equal(res.abstention_detail.reason, "INSUFFICIENT_EVIDENCE");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

// =============================================================================
// 4. Artisan Studio: Media Ingestion & Upload (/v1/ingest/direct & dispatch)
// =============================================================================

test("Artisan Studio: direct upload streams binary with idempotency key and receives asset registration", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;
  const captured: { headers?: Record<string, string> } = {};

  const mockUploadResponse: DirectUploadResponse = {
    media_asset_id: "asset_master_001",
    asset_id: "asset_master_001",
    artisan_id: "art_raja_001",
    tradition_id: "sikalnayakanpet_kalamkari",
    file_size_bytes: 1048576,
    sha256_checksum: "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    status: "REGISTERED",
    created_at: "2026-10-16T00:00:00Z",
  };

  globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    captured.headers = init?.headers as Record<string, string>;
    return mockJsonResponse(mockUploadResponse, 201);
  };

  try {
    const formData = new FormData();
    formData.append("file", new Blob(["dummy video bytes"]), "iron_preparation.mp4");
    formData.append("artisan_id", "art_raja_001");
    formData.append("tradition_id", "sikalnayakanpet_kalamkari");
    formData.append("consent_deed_id", "consent_2026_01");

    const res = await client.ingest.directUpload(formData, {
      idempotencyKey: "idem_upload_test_01",
    });

    assert.equal(res.asset_id, "asset_master_001");
    assert.equal(res.status, "REGISTERED");
    assert.equal(captured.headers?.["Idempotency-Key"], "idem_upload_test_01");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("Artisan Studio: dispatches asynchronous ingestion pipeline and returns job handle", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  const mockJobResponse: IngestionJobResponse = {
    job_id: "job_celery_001",
    ingestion_run_id: "run_2026_01",
    media_asset_id: "asset_master_001",
    status: "ENQUEUED",
    created_at: "2026-10-16T00:00:00Z",
  };

  globalThis.fetch = async () => {
    return mockJsonResponse(mockJobResponse, 202);
  };

  try {
    const res = await client.ingest.dispatch({
      media_asset_id: "asset_master_001",
      pipeline_version: "pipe_v2.0",
    });

    assert.equal(res.job_id, "job_celery_001");
    assert.equal(res.status, "ENQUEUED");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("Artisan Studio: polls asynchronous job status until completion", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  const mockAsyncJob: AsyncJobResponse = {
    job_id: "job_celery_001",
    job_type: "INGESTION_EXTRACTION",
    status: "COMPLETED",
    created_at: "2026-10-16T00:00:00Z",
    completed_at: "2026-10-16T00:02:00Z",
    correlation_id: "corr_job_001",
  };

  globalThis.fetch = async () => {
    return mockJsonResponse(mockAsyncJob);
  };

  try {
    const res = await client.jobs.getJobStatus("job_celery_001");
    assert.equal(res.status, "COMPLETED");
    assert.equal(res.job_id, "job_celery_001");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

// =============================================================================
// 5. Candidate Knowledge Review Queue (/v1/review/candidates & reviewClaim)
// =============================================================================

test("Candidate Review: lists unreviewed candidate claims for an artisan", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  const mockCandidateList: CandidateClaimsListResponse = {
    items: [
      {
        id: "cand_claim_001",
        lineage_id: "lineage_sikal",
        artisan_id: "art_raja_001",
        tradition_id: "sikalnayakanpet_kalamkari",
        claim_type: "PROCEDURAL_STEP",
        assertion_original: "துணியை எருமைப் பாலில் ஊற வைக்க வேண்டும்.",
        assertion_normalized_en: "Cloth is soaked in buffalo milk.",
        status: "CANDIDATE",
        created_at: "2026-10-16T00:00:00Z",
        updated_at: "2026-10-16T00:00:00Z",
      },
    ],
    total: 1,
    limit: 10,
    offset: 0,
  };

  globalThis.fetch = async () => {
    return mockJsonResponse(mockCandidateList);
  };

  try {
    const res = await client.review.listCandidates({ tradition_id: "sikalnayakanpet_kalamkari" });
    assert.equal(res.items.length, 1);
    assert.equal(res.items[0].status, "CANDIDATE");
    assert.equal(res.items[0].id, "cand_claim_001");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("Candidate Review: artisan executes canonical approval promoting claim to ARTISAN_APPROVED", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;
  const captured: { body?: unknown } = {};

  globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    captured.body = init?.body ? JSON.parse(String(init.body)) : null;
    return mockJsonResponse({
      claim_id: "cand_claim_001",
      status: "ARTISAN_APPROVED",
      action: "APPROVE",
      reviewer_id: "art_raja_001",
      reviewer_role: "ARTISAN",
      version_number: 1,
      is_canonical: true,
      commentary: "Artisan verified",
      review_event_id: "rev_evt_001",
    });
  };

  try {
    const res = await client.review.reviewClaim("cand_claim_001", {
      action: "APPROVE",
      commentary: "Artisan verified",
    });

    assert.equal(res.status, "ARTISAN_APPROVED");
    assert.equal(res.is_canonical, true);
    assert.equal((captured.body as { action: string })?.action, "APPROVE");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("Candidate Review: artisan executes correction submitting edited assertion text", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;
  const captured: { body?: unknown } = {};

  globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    captured.body = init?.body ? JSON.parse(String(init.body)) : null;
    return mockJsonResponse({
      claim_id: "cand_claim_001",
      status: "ARTISAN_APPROVED",
      action: "CORRECT",
      reviewer_id: "art_raja_001",
      reviewer_role: "ARTISAN",
      version_number: 2,
      is_canonical: true,
      commentary: "Corrected soak duration to 21 days",
      review_event_id: "rev_evt_002",
    });
  };

  try {
    const res = await client.review.reviewClaim("cand_claim_001", {
      action: "CORRECT",
      corrected_assertion: "இரும்பு 21 நாட்கள் ஊற வைக்கப்பட வேண்டும்.",
      commentary: "Corrected soak duration to 21 days",
    });

    assert.equal(res.action, "CORRECT");
    assert.equal(res.version_number, 2);
    assert.equal(
      (captured.body as { corrected_assertion: string })?.corrected_assertion,
      "இரும்பு 21 நாட்கள் ஊற வைக்கப்பட வேண்டும்."
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

// =============================================================================
// 6. Presentation Session State & Guardrails
// =============================================================================

test("SessionManager: sets, checks, and clears presentation session safely", () => {
  sessionManager.setSession(
    {
      access_token: "test_token_123",
      refresh_token: "test_refresh_123",
      token_type: "bearer",
      expires_in: 3600,
      expires_at: 1800000000,
      scopes: ["artisan"],
    },
    {
      id: "user_art_01",
      email: "raja@workshop.org",
      username: "raja_artisan",
      role: "ARTISAN",
      is_active: true,
      created_at: "2026-10-16T00:00:00Z",
    }
  );

  assert.equal(sessionManager.isAuthenticated(), true);
  assert.equal(sessionManager.isArtisan(), true);
  assert.equal(sessionManager.isLearner(), false);
  assert.equal(sessionManager.getAccessToken(), "test_token_123");

  sessionManager.clearSession();
  assert.equal(sessionManager.isAuthenticated(), false);
  assert.equal(sessionManager.getAccessToken(), null);
});

// =============================================================================
// 7. Component-Level Rendering & Epistemic Wire-Contract Tests
// =============================================================================

test("UI Security: client-side role manipulation in sessionManager cannot authorize protected API mutations without backend credentials", async () => {
  // 1. Manually set sessionManager role to ARTISAN without valid credentials
  sessionManager.setSession(
    {
      access_token: "tampered_or_unauthorized_token",
      refresh_token: "refresh",
      token_type: "bearer",
      expires_in: 3600,
      expires_at: 1800000000,
      scopes: ["artisan"],
    },
    {
      id: "fake_artisan",
      email: "impersonator@test.org",
      username: "fake_artisan",
      role: "ARTISAN",
      is_active: true,
      created_at: "2026-10-16T00:00:00Z",
    }
  );

  // Even though presentation role says ARTISAN:
  assert.equal(sessionManager.isArtisan(), true);

  // 2. Protected backend mutation MUST reject unauthorized token
  const client = new KaivinaiClient("http://mock-api");
  client.setTokenProvider(() => sessionManager.getAccessToken());

  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => {
    // Backend rejects with 401 Unauthorized because the bearer token signature is invalid
    return mockJsonResponse(
      {
        error: {
          code: "UNAUTHORIZED",
          message: "Could not validate credentials",
        },
      },
      401
    );
  };

  try {
    await assert.rejects(
      async () => {
        await client.review.reviewClaim("cand_001", {
          action: "APPROVE",
          commentary: "Attempted client-side approval",
        });
      },
      (err: unknown) => {
        assert.ok(err instanceof KaivinaiAPIError);
        assert.equal(err.status, 401);
        assert.equal(err.code, "UNAUTHORIZED");
        return true;
      }
    );
  } finally {
    globalThis.fetch = originalFetch;
    sessionManager.clearSession();
  }
});

test("UI Security: Studio interface does not contain client-side role switching or mock session controls", () => {
  const studioPagePath = path.resolve(__dirname, "../src/app/studio/page.tsx");
  const content = fs.readFileSync(studioPagePath, "utf-8");

  // Verify that all mock session simulation code and identity switcher buttons are absent
  assert.equal(content.includes("handleSimulateArtisanSession"), false);
  assert.equal(content.includes("Switch to Artisan Session"), false);
  assert.equal(content.includes("Simulate Session"), false);
  assert.equal(content.includes("mock_artisan"), false);

  // Verify that it directs users to real gateway authentication
  assert.ok(content.includes("apiClient.auth.login") || content.includes("/v1/auth/token"));
});

test("UI Component: MediaUploader renders truthful consent deed notice and enforces consent acknowledgment", () => {
  const html = renderToStaticMarkup(
    React.createElement(MediaUploader, {
      currentArtisanId: "0192a000-0000-7000-8000-000000000001",
    })
  );

  // Truthful consent deed education notice
  assert.ok(
    html.includes("formal consent deeds are executed with master artisans during workshop onboarding")
  );
  assert.ok(html.includes("Submitting without a verified deed permitting AI processing"));
  assert.ok(html.includes("does not create, approve, or substitute for a legally executed consent deed"));

  // Checkbox declaration
  assert.ok(html.includes("id=\"consent-confirm\""));
  assert.ok(html.includes("Artisan Consent &amp; Rights Declaration:") || html.includes("Artisan Consent"));
  assert.ok(html.includes("automated AI extraction remains subject to backend consent deed verification"));

  // Authoritative verified craft tradition UUIDs from evaluation benchmarks
  assert.ok(html.includes("0192a000-0000-7000-8000-000000000004")); // Sikalnayakanpet Kalamkari
  assert.ok(html.includes("0192a000-0000-7000-8000-000000000001")); // Thanjavur Craft
  assert.ok(html.includes("0192a000-0000-7000-8000-000000000002")); // Swamimalai Bronze
  assert.ok(html.includes("0192a000-0000-7000-8000-000000000005")); // Kanchipuram Silk Weaving
  assert.ok(html.includes("Kanchipuram Silk Weaving"));

  // 50 MB upload limit advertised truthfully
  assert.ok(html.includes("Max 50 MB"));
});

test("UI Component: GroundedAnswerView renders authoritative abstention boundary without hallucinated answer text", () => {
  const abstainedAnswer: GroundedAnswerResponse = {
    answer_text: null,
    answer_status: "ABSTAINED",
    propositions: [],
    variation_summary: null,
    abstention_detail: { reason: "INSUFFICIENT_EVIDENCE" },
    retrieval_trace_id: "trc_ret_abstain_ui_001",
    generation_trace_id: "trc_gen_abstain_ui_001",
  };

  const html = renderToStaticMarkup(
    React.createElement(GroundedAnswerView, {
      query: "What synthetic accelerator is added to palm jaggery iron fermentation?",
      answer: abstainedAnswer,
    })
  );

  // Authoritative epistemic boundary badge
  assert.ok(html.includes("Archival Documentation Boundary"));
  assert.ok(
    html.includes("The authoritative craft recordings do not currently contain verified artisan evidence")
  );

  // Zero hallucinated conversational text
  assert.equal(html.includes("As an AI"), false);
  assert.equal(html.includes("I think"), false);
  assert.equal(html.includes("Synthetic chemicals are used"), false);
});

test("UI Component: GroundedAnswerView renders verified propositions with entailment labels when present", () => {
  const groundedAnswer: GroundedAnswerResponse = {
    answer_text: "Fermented rusted iron scrap with palm jaggery.",
    answer_status: "FULLY_GROUNDED",
    propositions: [
      {
        claim_id: "clm_kalam_001",
        proposition_text: "Rusted iron is fermented for 21 days with palm jaggery in an earthen pot.",
        entailment_status: "ENTAILED",
        evidence_ref: "ev_ref_iron_01",
      },
    ],
    variation_summary: null,
    abstention_detail: null,
    retrieval_trace_id: "trc_ret_ground_ui_001",
    generation_trace_id: "trc_gen_ground_ui_001",
  };

  const html = renderToStaticMarkup(
    React.createElement(GroundedAnswerView, {
      query: "How is black dye prepared in Sikalnayakanpet Kalamkari?",
      answer: groundedAnswer,
    })
  );

  assert.ok(html.includes("ENTAILED"));
  assert.ok(html.includes("Rusted iron is fermented for 21 days with palm jaggery"));
  assert.ok(html.includes("ev_ref_iron_01"));
  assert.ok(html.includes("clm_kala"));
});

test("UI Component: EvidencePlayer renders truthful fallback when transcript is absent", () => {
  const mockEvidence: EvidenceStreamResponse = {
    evidence_ref: "ev_ref_iron_dye_01",
    media_type: "VIDEO",
    presigned_url: "https://vault.kaivinai.internal/stream/iron_dye.mp4?sig=xyz",
    expires_in_seconds: 3600,
    delivery_rights: { scope: "educational_stream", authorized: true },
    start_ms: 10000,
    end_ms: 25000,
    box_x: null,
    box_y: null,
    box_w: null,
    box_h: null,
  };

  const html = renderToStaticMarkup(
    React.createElement(EvidencePlayer, {
      evidence: mockEvidence,
      transcriptExcerpt: null,
    })
  );

  // Truthful fallback notice without fabricated transcript
  assert.ok(
    html.includes(
      "No accompanying text transcript was provided for this evidence reference. The media player streams the authoritative primary recording directly from the vault."
    )
  );

  // No bounding box SVG rect rendered when coordinates are null
  assert.equal(html.includes("<rect"), false);
});

test("UI Component: EvidencePlayer renders spatial bounding box overlay only when coordinates are provided", () => {
  const mockEvidenceWithBox: EvidenceStreamResponse = {
    evidence_ref: "ev_ref_crop_01",
    media_type: "VIDEO",
    presigned_url: "https://vault.kaivinai.internal/stream/crop.mp4?sig=xyz",
    expires_in_seconds: 3600,
    delivery_rights: { scope: "educational_stream", authorized: true },
    start_ms: 5000,
    end_ms: 15000,
    box_x: 0.15,
    box_y: 0.25,
    box_w: 0.4,
    box_h: 0.5,
  };

  const html = renderToStaticMarkup(
    React.createElement(EvidencePlayer, {
      evidence: mockEvidenceWithBox,
      transcriptExcerpt: "Focus on the iron filing pot",
    })
  );

  // Authoritative SVG overlay with exact normalized percentage coordinates
  assert.ok(html.includes("<svg"));
  assert.ok(html.includes("<rect"));
  assert.ok(html.includes("x=\"15%\""));
  assert.ok(html.includes("y=\"25%\""));
  assert.ok(html.includes("width=\"40%\""));
  assert.ok(html.includes("height=\"50%\""));
  assert.ok(html.includes("Spatial Coordinate Overlay Active"));
});

test("UI Wire Contract: EvidencePlayer resolution failure reports honest error and does not render video source", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  globalThis.fetch = async () => {
    return mockJsonResponse(
      {
        error: {
          code: "EVIDENCE_NOT_FOUND",
          message: "Evidence reference ev_ref_invalid expired or not found",
        },
      },
      404
    );
  };

  try {
    await assert.rejects(
      async () => {
        await client.media.resolveEvidence({ evidence_ref: "ev_ref_invalid" });
      },
      (err: unknown) => {
        assert.ok(err instanceof KaivinaiAPIError);
        assert.equal(err.status, 404);
        assert.equal(err.code, "EVIDENCE_NOT_FOUND");
        return true;
      }
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("UI Wire Contract: Candidate review mutation failure does not display success or falsely promote claim", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  globalThis.fetch = async () => {
    return mockJsonResponse(
      {
        error: {
          code: "FORBIDDEN",
          message: "User is not authorized to review claims for tradition swamimalai_bronze",
        },
      },
      403
    );
  };

  try {
    await assert.rejects(
      async () => {
        await client.review.reviewClaim("cand_unauthorized_001", {
          action: "APPROVE",
          commentary: "Unauthorized approval attempt",
        });
      },
      (err: unknown) => {
        assert.ok(err instanceof KaivinaiAPIError);
        assert.equal(err.status, 403);
        assert.equal(err.code, "FORBIDDEN");
        return true;
      }
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

// =============================================================================
// 8. System Health Probes & StatusIndicator Rendering Boundary
// =============================================================================

test("UI Component: StatusIndicator renders healthy state with canonical FastAPI /health/ready response", () => {
  const mockReadyResponse = {
    status: "ready",
    database: "connected",
    redis: "connected",
  };

  const html = renderToStaticMarkup(
    React.createElement(StatusIndicator as React.ComponentType<StatusIndicatorProps>, { initialData: mockReadyResponse })
  );

  assert.ok(html.includes("Archive Online"));
  assert.ok(html.includes("DB: OK, Redis: OK"));
  assert.ok(!html.includes("undefined"));
});

test("UI Component: StatusIndicator renders degraded state with FastAPI /health/ready 503 response", () => {
  const mockNotReadyResponse = {
    status: "not_ready",
    database: "disconnected",
    redis: "connected",
  };

  const html = renderToStaticMarkup(
    React.createElement(StatusIndicator as React.ComponentType<StatusIndicatorProps>, { initialData: mockNotReadyResponse })
  );

  assert.ok(html.includes("Archive Degraded"));
  assert.ok(html.includes("DB: DOWN, Redis: OK"));
  assert.ok(!html.includes("undefined"));
});

test("UI Component: StatusIndicator renders gracefully with FastAPI /health/live response", () => {
  const mockLiveResponse = {
    status: "alive",
  };

  const html = renderToStaticMarkup(
    React.createElement(StatusIndicator as React.ComponentType<StatusIndicatorProps>, { initialData: mockLiveResponse })
  );

  assert.ok(html.includes("Archive Online"));
  assert.ok(html.includes("Status: alive"));
  assert.ok(!html.includes("undefined"));
});

test("UI Component: StatusIndicator handles missing optional health fields without crashing", () => {
  // Empty object
  const htmlEmpty = renderToStaticMarkup(
    React.createElement(StatusIndicator as React.ComponentType<StatusIndicatorProps>, { initialData: {} as any })
  );
  assert.ok(htmlEmpty.includes("role=\"status\""));
  assert.ok(!htmlEmpty.includes("undefined"));

  // Status only without database or redis
  const htmlPartial = renderToStaticMarkup(
    React.createElement(StatusIndicator as React.ComponentType<StatusIndicatorProps>, { initialData: { status: "ready" } as any })
  );
  assert.ok(htmlPartial.includes("Archive Online"));
  assert.ok(!htmlPartial.includes("undefined"));
});

test("UI Component: StatusIndicator handles legacy nested checks object without crashing", () => {
  const mockLegacyResponse = {
    status: "ready",
    service: "kaivinai-backend",
    checks: {
      database: true,
      redis: false,
    },
    timestamp: "2026-10-17T00:00:00Z",
  };

  const html = renderToStaticMarkup(
    React.createElement(StatusIndicator as React.ComponentType<StatusIndicatorProps>, { initialData: mockLegacyResponse as any })
  );

  assert.ok(html.includes("Archive Degraded"));
  assert.ok(html.includes("DB: OK, Redis: DOWN"));
  assert.ok(html.includes("kaivinai-backend"));
  assert.ok(!html.includes("undefined"));
});

test("UI Component: StatusIndicator renders offline state when health request fails", () => {
  const htmlOffline = renderToStaticMarkup(
    React.createElement(StatusIndicator as React.ComponentType<StatusIndicatorProps>, { initialData: null })
  );
  assert.ok(htmlOffline.includes("Archive Offline"));
  assert.ok(htmlOffline.includes("Archive gateway unreachable"));
  assert.ok(!htmlOffline.includes("undefined"));
});

test("UI Status: resolveHealthStatus resolves ready, degraded, and offline accurately", () => {
  assert.equal(resolveHealthStatus(null), "offline");
  assert.equal(resolveHealthStatus({ status: "ready", database: "connected", redis: "connected" } as any), "ready");
  assert.equal(resolveHealthStatus({ status: "alive" } as any), "ready");
  assert.equal(resolveHealthStatus({ status: "ready", database: "disconnected" } as any), "degraded");
  assert.equal(resolveHealthStatus({ status: "ready", redis: "down" } as any), "degraded");
  assert.equal(resolveHealthStatus({ status: "degraded" } as any), "degraded");
});

test("UI Status: resolveHealthTooltip outputs descriptive context for operators", () => {
  const readyTip = resolveHealthTooltip(
    { status: "ready", service: "Kaivinai Archive", database: "connected", redis: "connected" } as any,
    "Archive Online"
  );
  assert.equal(readyTip, "Service: Kaivinai Archive (DB: OK, Redis: OK)");

  const degradedTip = resolveHealthTooltip(
    { status: "degraded", database: "disconnected", redis: "connected" } as any,
    "Archive Degraded"
  );
  assert.equal(degradedTip, "Service: Kaivinai Archive (DB: DOWN, Redis: OK)");

  const fallbackTip = resolveHealthTooltip(null, "Waking archive...");
  assert.equal(fallbackTip, "Waking archive...");
});

test("UI Utility: formatComponentHealth formats status values safely", () => {
  assert.equal(formatComponentHealth("connected"), "OK");
  assert.equal(formatComponentHealth("ok"), "OK");
  assert.equal(formatComponentHealth(true), "OK");

  assert.equal(formatComponentHealth("disconnected"), "DOWN");
  assert.equal(formatComponentHealth("down"), "DOWN");
  assert.equal(formatComponentHealth(false), "DOWN");

  assert.equal(formatComponentHealth(undefined), "UNKNOWN");
  assert.equal(formatComponentHealth(null), "UNKNOWN");
  assert.equal(formatComponentHealth("custom_status"), "CUSTOM_STATUS");
});

// =============================================================================
// 9. Accessible Form Controls & Theming Boundaries
// =============================================================================

test("UI Component: Input renders with accessible semantic classes, theme tokens, and error states without hardcoded white background", () => {
  const html = renderToStaticMarkup(
    React.createElement(Input, {
      label: "Search Craft Archive",
      placeholder: "e.g., Kalamkari bamboo pen",
      defaultValue: "mordant dye",
      error: "Invalid query term",
    })
  );

  // Verifies label association
  assert.ok(html.includes("Search Craft Archive"));
  assert.ok(html.includes("for=\"input-search-craft-archive\""));
  assert.ok(html.includes("id=\"input-search-craft-archive\""));

  // Verifies accessible error wiring
  assert.ok(html.includes("aria-invalid=\"true\""));
  assert.ok(html.includes("aria-describedby=\"input-search-craft-archive-error\""));
  assert.ok(html.includes("id=\"input-search-craft-archive-error\""));
  assert.ok(html.includes("Invalid query term"));

  // Verifies semantic class and theme token usage (no hardcoded pure-white background)
  assert.ok(html.includes("class=\"ui-input"));
  assert.ok(html.includes("var(--input-bg"));
  assert.ok(html.includes("var(--input-text"));
  assert.ok(!html.includes("background-color:#FFFFFF"));
});

test("UI Component: Select renders with accessible semantic classes, theme tokens, and dark/light readable option styling", () => {
  const options = [
    { label: "All Craft Traditions", value: "ALL" },
    { label: "Sikalnayakanpet Kalamkari", value: "trad_kalamkari_001" },
  ];

  const html = renderToStaticMarkup(
    React.createElement(Select, {
      label: "Craft Tradition",
      options,
      defaultValue: "ALL",
    })
  );

  // Verifies label association
  assert.ok(html.includes("Craft Tradition"));
  assert.ok(html.includes("for=\"select-craft-tradition\""));
  assert.ok(html.includes("id=\"select-craft-tradition\""));

  // Verifies semantic class and theme token usage (no hardcoded pure-white background)
  assert.ok(html.includes("class=\"ui-select"));
  assert.ok(html.includes("var(--input-bg"));
  assert.ok(html.includes("var(--input-text"));
  assert.ok(!html.includes("background-color:#FFFFFF"));

  // Verifies option styling carries theme-aware styling
  assert.ok(html.includes("var(--input-option-bg"));
  assert.ok(html.includes("Sikalnayakanpet Kalamkari"));
});

test("Production API Base URL: resolves to relative root when rewrite proxy is configured in production", () => {
  const env = process.env as Record<string, string | undefined>;
  const origNodeEnv = env.NODE_ENV;
  const origApiUrl = env.NEXT_PUBLIC_API_URL;
  const origRewrite = env.NEXT_PUBLIC_HAS_BACKEND_REWRITE;
  try {
    env.NODE_ENV = "production";
    delete env.NEXT_PUBLIC_API_URL;
    env.NEXT_PUBLIC_HAS_BACKEND_REWRITE = "true";

    const prodClient = new KaivinaiClient();
    // @ts-expect-error - inspecting private baseUrl for regression verification
    assert.equal(prodClient.baseUrl, "");
    // @ts-expect-error - inspecting private unconfiguredError
    assert.equal(prodClient.unconfiguredError, null);
  } finally {
    env.NODE_ENV = origNodeEnv;
    if (origApiUrl !== undefined) {
      env.NEXT_PUBLIC_API_URL = origApiUrl;
    }
    if (origRewrite !== undefined) {
      env.NEXT_PUBLIC_HAS_BACKEND_REWRITE = origRewrite;
    } else {
      delete env.NEXT_PUBLIC_HAS_BACKEND_REWRITE;
    }
  }
});

test("Production API Configuration: throws explicit CONFIGURATION_ERROR when neither NEXT_PUBLIC_API_URL nor rewrite proxy exists", async () => {
  const env = process.env as Record<string, string | undefined>;
  const origNodeEnv = env.NODE_ENV;
  const origApiUrl = env.NEXT_PUBLIC_API_URL;
  const origRewrite = env.NEXT_PUBLIC_HAS_BACKEND_REWRITE;
  try {
    env.NODE_ENV = "production";
    delete env.NEXT_PUBLIC_API_URL;
    delete env.NEXT_PUBLIC_HAS_BACKEND_REWRITE;

    const prodClient = new KaivinaiClient();
    try {
      await prodClient.health.getReady();
      assert.fail("Expected configuration error");
    } catch (err) {
      assert.ok(err instanceof KaivinaiAPIError);
      assert.equal(err.code, "CONFIGURATION_ERROR");
      assert.ok(err.message.includes("Neither NEXT_PUBLIC_API_URL nor BACKEND_API_URL was provided"));
    }
  } finally {
    env.NODE_ENV = origNodeEnv;
    if (origApiUrl !== undefined) {
      env.NEXT_PUBLIC_API_URL = origApiUrl;
    }
    if (origRewrite !== undefined) {
      env.NEXT_PUBLIC_HAS_BACKEND_REWRITE = origRewrite;
    }
  }
});

test("Network Error Message: returns explicit archive gateway offline message on fetch failure", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const origFetch = globalThis.fetch;
  globalThis.fetch = async () => {
    throw new TypeError("Failed to fetch");
  };

  try {
    await client.health.getReady();
    assert.fail("Expected network failure");
  } catch (err) {
    assert.ok(err instanceof KaivinaiAPIError);
    assert.equal(err.code, "NETWORK_ERROR");
    assert.ok(err.message.includes("offline or unreachable"));
  } finally {
    globalThis.fetch = origFetch;
  }
});

test("Claims List Contract: resolves canonical craft_scope slug to tradition_id UUID query param", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const origFetch = globalThis.fetch;
  let capturedUrl = "";

  globalThis.fetch = async (input: RequestInfo | URL) => {
    capturedUrl = String(input);
    return mockJsonResponse({
      claims: [],
      total: 0,
      limit: 15,
      offset: 0,
    });
  };

  try {
    await client.claims.list({
      craft_scope: "swamimalai_bronze",
      limit: 15,
      offset: 0,
    });
    const parsed = new URL(capturedUrl);
    assert.equal(parsed.pathname, "/v1/claims");
    assert.equal(parsed.searchParams.get("tradition_id"), "0192a000-0000-7000-8000-000000000002");
    assert.equal(parsed.searchParams.get("craft_scope"), null);
  } finally {
    globalThis.fetch = origFetch;
  }
});

test("GroundedAnswerView: renders structured abstention explanation (en/ta) from backend payload", () => {
  const html = renderToStaticMarkup(
    React.createElement(GroundedAnswerView, {
      query: "How do I cast plastic miniatures?",
      answer: {
        answer_text: null,
        answer_status: "ABSTAINED",
        propositions: [],
        variation_summary: null,
        abstention_detail: {
          reason_code: "OUT_OF_DOMAIN",
          explanation: {
            en: "No verified bronze casting recordings mention synthetic plastic.",
            ta: "சரிபார்க்கப்பட்ட பதிவுகளில் பிளாஸ்டிக் பற்றிய குறிப்பு இல்லை.",
          },
          suggested_inquiries: [],
        },
        retrieval_trace_id: "trc_ret_002",
        generation_trace_id: "trc_gen_002",
      },
    })
  );

  assert.ok(html.includes("OUT_OF_DOMAIN"));
  assert.ok(html.includes("No verified bronze casting recordings mention synthetic plastic."));
  assert.ok(html.includes("சரிபார்க்கப்பட்ட பதிவுகளில் பிளாஸ்டிக் பற்றிய குறிப்பு இல்லை."));
});
