/**
 * Frontend Typed API Client & Presentation Session Verification Tests.
 *
 * Verifies:
 * 1. Base URL resolution and header injection.
 * 2. Correlation ID tracking (X-Request-ID, X-Correlation-ID).
 * 3. Dynamic Bearer token injection from SessionManager.
 * 4. Idempotency Key header propagation.
 * 5. Safe error handling (KaivinaiAPIError deserialization).
 * 6. Method coverage for all canonical endpoints across all subsystems.
 * 7. Presentation session state management & RBAC helper methods.
 */

import test from "node:test";
import assert from "node:assert/strict";
import { KaivinaiClient, KaivinaiAPIError } from "../src/lib/api";
import { sessionManager } from "../src/lib/auth";

test("KaivinaiClient initializes with default or custom base URL", () => {
  const clientDefault = new KaivinaiClient();
  assert.ok(clientDefault);

  const clientCustom = new KaivinaiClient("https://api.kaivinai.org/v1///");
  assert.ok(clientCustom);
});

test("KaivinaiClient sets and invokes token provider", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const captured: { authHeader: string | null } = { authHeader: null };

  // Intercept global fetch
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const headers = init?.headers as Record<string, string>;
    captured.authHeader = headers?.["Authorization"] || null;
    return new Response(JSON.stringify({ status: "live", service: "kaivinai-backend", timestamp: "2026-10-16T00:00:00Z" }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  };

  try {
    client.setTokenProvider(() => "test_bearer_token_xyz");
    await client.health.getLive();
    assert.equal(captured.authHeader, "Bearer test_bearer_token_xyz");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("KaivinaiClient generates and injects correlation IDs", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const captured: { requestId: string | null; correlationId: string | null } = {
    requestId: null,
    correlationId: null,
  };

  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const headers = init?.headers as Record<string, string>;
    captured.requestId = headers?.["X-Request-ID"] || null;
    captured.correlationId = headers?.["X-Correlation-ID"] || null;
    return new Response(JSON.stringify({ status: "live" }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  };

  try {
    await client.health.getLive();
    assert.ok(captured.requestId !== null && captured.requestId.startsWith("req_"));
    assert.equal(captured.requestId, captured.correlationId);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("KaivinaiClient propagates custom Idempotency-Key header", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const captured: { idempotencyKey: string | null } = { idempotencyKey: null };

  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const headers = init?.headers as Record<string, string>;
    captured.idempotencyKey = headers?.["Idempotency-Key"] || null;
    return new Response(JSON.stringify({ status: "live" }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  };

  try {
    await client.ingest.init(
      {
        artisan_id: "art_1",
        tradition_id: "trad_1",
        filename: "test.mp4",
        mime_type: "video/mp4",
        file_size_bytes: 1024,
        sha256_checksum: "a".repeat(64),
        consent_deed_id: "deed_1",
      },
      { idempotencyKey: "idem_abc_123" }
    );
    assert.equal(captured.idempotencyKey, "idem_abc_123");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("KaivinaiClient transforms backend APIErrorResponse into KaivinaiAPIError", async () => {
  const client = new KaivinaiClient("http://mock-api");

  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => {
    return new Response(
      JSON.stringify({
        error: {
          code: "AUTHENTICATION_REQUIRED",
          message: "Bearer session token missing or expired.",
          details: { realm: "Kaivinai" },
          correlation_id: "corr_err_999",
        },
      }),
      {
        status: 401,
        headers: { "Content-Type": "application/json" },
      }
    );
  };

  try {
    await assert.rejects(
      async () => {
        await client.auth.getMe();
      },
      (err: unknown) => {
        assert.ok(err instanceof KaivinaiAPIError);
        assert.equal(err.status, 401);
        assert.equal(err.code, "AUTHENTICATION_REQUIRED");
        assert.equal(err.message, "Bearer session token missing or expired.");
        assert.equal(err.correlationId, "corr_err_999");
        return true;
      }
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("KaivinaiClient handles network disconnection gracefully", async () => {
  const client = new KaivinaiClient("http://mock-api");

  const originalFetch = globalThis.fetch;
  globalThis.fetch = async () => {
    throw new Error("Failed to fetch");
  };

  try {
    await assert.rejects(
      async () => {
        await client.health.getReady();
      },
      (err: unknown) => {
        assert.ok(err instanceof KaivinaiAPIError);
        assert.equal(err.status, 0);
        assert.equal(err.code, "NETWORK_ERROR");
        return true;
      }
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("KaivinaiClient covers all canonical API route namespaces", () => {
  const client = new KaivinaiClient();

  // Health
  assert.equal(typeof client.health.getLive, "function");
  assert.equal(typeof client.health.getReady, "function");

  // Auth
  assert.equal(typeof client.auth.register, "function");
  assert.equal(typeof client.auth.login, "function");
  assert.equal(typeof client.auth.refresh, "function");
  assert.equal(typeof client.auth.logout, "function");
  assert.equal(typeof client.auth.getMe, "function");

  // Claims
  assert.equal(typeof client.claims.list, "function");
  assert.equal(typeof client.claims.get, "function");
  assert.equal(typeof client.claims.history, "function");
  assert.equal(typeof client.claims.relationships, "function");
  assert.equal(typeof client.claims.search, "function");

  // QA
  assert.equal(typeof client.qa.query, "function");

  // Terms
  assert.equal(typeof client.terms.list, "function");
  assert.equal(typeof client.terms.get, "function");
  assert.equal(typeof client.terms.create, "function");
  assert.equal(typeof client.terms.update, "function");
  assert.equal(typeof client.terms.validate, "function");
  assert.equal(typeof client.terms.analyzeTanglish, "function");

  // Review
  assert.equal(typeof client.review.listCandidates, "function");
  assert.equal(typeof client.review.getClaim, "function");
  assert.equal(typeof client.review.getHistory, "function");
  assert.equal(typeof client.review.reviewClaim, "function");

  // Ingest
  assert.equal(typeof client.ingest.init, "function");
  assert.equal(typeof client.ingest.verify, "function");
  assert.equal(typeof client.ingest.directUpload, "function");
  assert.equal(typeof client.ingest.getAsset, "function");
  assert.equal(typeof client.ingest.dispatch, "function");

  // Media
  assert.equal(typeof client.media.resolveEvidence, "function");

  // Jobs
  assert.equal(typeof client.jobs.getJobStatus, "function");
});

test("SessionManager manages presentation session and role predicates", () => {
  sessionManager.clearSession();
  assert.equal(sessionManager.isAuthenticated(), false);
  assert.equal(sessionManager.getAccessToken(), null);
  assert.equal(sessionManager.getUser(), null);

  sessionManager.setSession(
    {
      access_token: "acc_token_123",
      refresh_token: "ref_token_123",
      token_type: "bearer",
      expires_in: 3600,
      expires_at: Math.floor(Date.now() / 1000) + 3600,
      scopes: ["claims:read"],
    },
    {
      id: "u_artisan_1",
      email: "artisan@kaivinai.org",
      username: "master_raja",
      role: "ARTISAN",
      is_active: true,
      created_at: "2026-10-16T00:00:00Z",
    }
  );

  assert.equal(sessionManager.isAuthenticated(), true);
  assert.equal(sessionManager.getAccessToken(), "acc_token_123");
  assert.equal(sessionManager.hasRole("ARTISAN"), true);
  assert.equal(sessionManager.isArtisan(), true);
  assert.equal(sessionManager.isLearner(), false);
  assert.equal(sessionManager.isCurator(), false);
  assert.equal(sessionManager.isAdmin(), false);

  sessionManager.clearSession();
  assert.equal(sessionManager.isAuthenticated(), false);
});

test("KaivinaiClient dispatches correct HTTP methods and paths for all endpoints", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const calls: { method: string; path: string }[] = [];

  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(typeof input === "string" ? input : input.toString());
    calls.push({
      method: init?.method || "GET",
      path: url.pathname,
    });
    return new Response(JSON.stringify({ status: "ok", items: [], claims: [], versions: [], relationships: [] }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  };

  try {
    // Health
    await client.health.getLive();
    assert.deepEqual(calls.pop(), { method: "GET", path: "/health/live" });
    await client.health.getReady();
    assert.deepEqual(calls.pop(), { method: "GET", path: "/health/ready" });

    // Auth
    await client.auth.register({ email: "t@k.org", username: "test_user", password: "pw", role: "LEARNER" });
    assert.deepEqual(calls.pop(), { method: "POST", path: "/v1/auth/register" });
    await client.auth.login({ username_or_email: "t@k.org", password: "pw" });
    assert.deepEqual(calls.pop(), { method: "POST", path: "/v1/auth/login" });
    await client.auth.refresh({ refresh_token: "ref_1" });
    assert.deepEqual(calls.pop(), { method: "POST", path: "/v1/auth/refresh" });
    await client.auth.logout();
    assert.deepEqual(calls.pop(), { method: "POST", path: "/v1/auth/logout" });
    await client.auth.getMe();
    assert.deepEqual(calls.pop(), { method: "GET", path: "/v1/auth/me" });

    // Claims
    await client.claims.list();
    assert.deepEqual(calls.pop(), { method: "GET", path: "/v1/claims" });
    await client.claims.get("c-1");
    assert.deepEqual(calls.pop(), { method: "GET", path: "/v1/claims/c-1" });
    await client.claims.history("c-1");
    assert.deepEqual(calls.pop(), { method: "GET", path: "/v1/claims/c-1/history" });
    await client.claims.relationships("c-1");
    assert.deepEqual(calls.pop(), { method: "GET", path: "/v1/claims/c-1/relationships" });
    await client.claims.search({ query_text: "test" });
    assert.deepEqual(calls.pop(), { method: "POST", path: "/v1/claims/search" });

    // QA
    await client.qa.query({ raw_query: "test query" });
    assert.deepEqual(calls.pop(), { method: "POST", path: "/v1/qa/query" });

    // Terms
    await client.terms.list();
    assert.deepEqual(calls.pop(), { method: "GET", path: "/v1/terms" });
    await client.terms.get("t-1");
    assert.deepEqual(calls.pop(), { method: "GET", path: "/v1/terms/t-1" });
    await client.terms.create({
      term_original: "சொல்",
      language_code: "tam",
      tradition_id: "00000000-0000-0000-0000-000000000000",
      context_description: "விளக்கம்",
      category: "GENERAL",
    });
    assert.deepEqual(calls.pop(), { method: "POST", path: "/v1/terms" });
    await client.terms.update("t-1", { expected_version: 1, gloss_english: "Definition" });
    assert.deepEqual(calls.pop(), { method: "PUT", path: "/v1/terms/t-1" });
    await client.terms.validate({
      source_text: "text",
      target_text: "en",
    });
    assert.deepEqual(calls.pop(), { method: "POST", path: "/v1/terms/validate" });
    await client.terms.analyzeTanglish({ query: "tanglish text" });
    assert.deepEqual(calls.pop(), { method: "POST", path: "/v1/terms/tanglish" });

    // Review
    await client.review.listCandidates();
    assert.deepEqual(calls.pop(), { method: "GET", path: "/v1/review/candidates" });
    await client.review.getClaim("c-1");
    assert.deepEqual(calls.pop(), { method: "GET", path: "/v1/review/claims/c-1" });
    await client.review.getHistory("c-1");
    assert.deepEqual(calls.pop(), { method: "GET", path: "/v1/review/claims/c-1/history" });
    await client.review.reviewClaim("c-1", { action: "APPROVE" });
    assert.deepEqual(calls.pop(), { method: "POST", path: "/v1/review/claims/c-1" });

    // Ingest
    await client.ingest.init({
      artisan_id: "a-1",
      tradition_id: "t-1",
      filename: "f.mp4",
      mime_type: "video/mp4",
      file_size_bytes: 100,
      sha256_checksum: "a".repeat(64),
      consent_deed_id: "c-1",
    });
    assert.deepEqual(calls.pop(), { method: "POST", path: "/v1/ingest/init" });
    await client.ingest.verify({
      upload_id: "u-1",
      sha256_checksum: "a".repeat(64),
      artisan_id: "a-1",
      tradition_id: "t-1",
    });
    assert.deepEqual(calls.pop(), { method: "POST", path: "/v1/ingest/verify" });
    await client.ingest.getAsset("a-1");
    assert.deepEqual(calls.pop(), { method: "GET", path: "/v1/ingest/assets/a-1" });
    await client.ingest.dispatch({ media_asset_id: "m-1" });
    assert.deepEqual(calls.pop(), { method: "POST", path: "/v1/ingest/dispatch" });

    // Media
    await client.media.resolveEvidence({ evidence_ref: "tok_123" });
    assert.deepEqual(calls.pop(), { method: "POST", path: "/v1/media/evidence/resolve" });

    // Jobs
    await client.jobs.getJobStatus("j-1");
    assert.deepEqual(calls.pop(), { method: "GET", path: "/v1/jobs/j-1" });
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("KaivinaiClient does not expose uncontracted routes", () => {
  const client = new KaivinaiClient();

  // Unsupported auth routes (canonical is register, login, refresh, logout, me)
  assert.equal((client.auth as Record<string, unknown>)["session"], undefined);
  assert.equal((client.auth as Record<string, unknown>)["token"], undefined);

  // Unsupported review routes (canonical is candidates, claims/{id}, claims/{id}/history, POST claims/{id})
  assert.equal((client.review as Record<string, unknown>)["queue"], undefined);
  assert.equal((client.review as Record<string, unknown>)["decide"], undefined);
  assert.equal((client.review as Record<string, unknown>)["verify"], undefined);

  // Unsupported QA routes (canonical is query)
  assert.equal((client.qa as Record<string, unknown>)["groundedAnswer"], undefined);
  assert.equal((client.qa as Record<string, unknown>)["answer"], undefined);
});

test("KaivinaiClient falls back to same-origin proxy if direct fetch fails in browser", async () => {
  const originalWindow = (globalThis as any).window;
  const originalFetch = globalThis.fetch;

  try {
    (globalThis as any).window = {
      location: {
        origin: "https://kaivinai.vercel.app",
        protocol: "https:",
      },
    };

    const client = new KaivinaiClient("https://kaivinai-api.onrender.com");
    let fetchCount = 0;
    globalThis.fetch = async (input: RequestInfo | URL) => {
      fetchCount++;
      const urlStr = String(input);
      if (urlStr.includes("onrender.com")) {
        throw new Error("Failed to fetch");
      }
      if (urlStr.startsWith("https://kaivinai.vercel.app/health/ready")) {
        return new Response(JSON.stringify({ status: "ready" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      throw new Error(`Unexpected url: ${urlStr}`);
    };

    const res = await client.health.getReady();
    assert.equal(fetchCount, 2);
    assert.equal(res.status, "ready");
  } finally {
    (globalThis as any).window = originalWindow;
    globalThis.fetch = originalFetch;
  }
});

