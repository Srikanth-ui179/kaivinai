/**
 * Google OAuth Authentication & Studio Access Verification Tests.
 *
 * Verifies:
 * 1. Public Learner Mode: Unauthenticated guest access remains default, open, and unrestricted for public exploration.
 * 2. Google OAuth Integration: getGoogleUrl and googleLogin API methods.
 * 3. Session Lifecycle & Token Injection: Presentation token lifecycle, session persistence, automatic header injection, and logout.
 * 4. Studio Authorization:
 *    - Unauthenticated users cannot upload recordings and see "Continue with Google" sign-in prompt.
 *    - Any authenticated user can upload craft recordings without requiring artisan verification.
 *    - Review queue preserves role boundary for curatorial governance.
 * 5. Dedicated Artisan Portal (/artisan): Renders Google sign-in button and public browsing explainer.
 * 6. Navigation: Contextual presentation of Artisan Portal vs Studio.
 */

import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { KaivinaiClient, KaivinaiAPIError } from "../src/lib/api";
import { sessionManager } from "../src/lib/auth";
import { Navbar } from "../src/components/ui/Navbar";
import StudioPage from "../src/app/studio/page";
import ArtisanPortalPage from "../src/app/artisan/page";
import { ArtisanLessonManager } from "../src/components/studio/ArtisanLessonManager";
import {
  TokenResponse,
  UserProfile,
} from "../src/lib/types";

// Helper to create mock response
function mockJsonResponse<T>(data: T, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

// =============================================================================
// 1. Public Learner Mode (Default, Unauthenticated Browsing)
// =============================================================================

test("Learner Mode: default session state is unauthenticated without credentials", () => {
  sessionManager.clearSession();
  const session = sessionManager.getSession();

  assert.equal(session.isAuthenticated, false);
  assert.equal(session.token, null);
  assert.equal(session.user, null);
  assert.equal(sessionManager.isArtisan(), false);
  assert.equal(sessionManager.isLearner(), false);
});

test("Learner Mode: public craft queries do not require authentication headers", async () => {
  const client = new KaivinaiClient("http://mock-api");
  let capturedHeaders: HeadersInit | undefined;

  globalThis.fetch = async (_input: RequestInfo | URL, init?: RequestInit) => {
    capturedHeaders = init?.headers;
    return mockJsonResponse({
      claims: [
        {
          claim_id: "claim-001",
          version: "1.0",
          assertion_native: "Natural Mordant Preparation",
          language: "tam",
          tradition_id: "tradition-01",
          artisan_id: "artisan-01",
          claim_type: "TECHNIQUE",
          lifecycle_status: "VERIFIED",
          is_current_approved_version: true,
          evidence_anchors: [],
          created_at: new Date().toISOString(),
        },
      ],
      total: 1,
      limit: 20,
      offset: 0,
    });
  };

  const res = await client.claims.list({ craft_scope: "sikalnayakanpet_kalamkari" });
  assert.equal(res.claims.length, 1);
  assert.equal(res.claims[0].claim_id, "claim-001");

  // Verify no Authorization header was injected for unauthenticated learner
  const headers = capturedHeaders as Record<string, string>;
  assert.equal(headers["Authorization"], undefined);
});

// =============================================================================
// 2. Google OAuth API Methods
// =============================================================================

test("Google OAuth: getGoogleUrl retrieves authorization endpoint with redirect_uri", async () => {
  const client = new KaivinaiClient("http://mock-api");
  let requestedUrl: string | undefined;

  globalThis.fetch = async (input: RequestInfo | URL) => {
    requestedUrl = input.toString();
    return mockJsonResponse({
      url: "https://accounts.google.com/o/oauth2/v2/auth?client_id=mock-client-id&redirect_uri=http%3A%2F%2Flocalhost%3A3000%2Fauth%2Fcallback",
    });
  };

  const res = await client.auth.getGoogleUrl("http://localhost:3000/auth/callback");
  assert.match(requestedUrl || "", /\/v1\/auth\/google\/url/);
  assert.match(res.url, /accounts\.google\.com/);
});

test("Google OAuth: googleLogin exchanges code for token pair", async () => {
  const client = new KaivinaiClient("http://mock-api");
  let capturedBody: string | undefined;

  globalThis.fetch = async (_input: RequestInfo | URL, init?: RequestInit) => {
    capturedBody = init?.body as string;
    return mockJsonResponse<TokenResponse>({
      access_token: "mock_google_jwt_access",
      refresh_token: "mock_google_jwt_refresh",
      token_type: "bearer",
      expires_in: 3600,
      expires_at: Math.floor(Date.now() / 1000) + 3600,
      scopes: ["artisan"],
    });
  };

  const res = await client.auth.googleLogin({
    code: "4/0AeanS0_mock_google_code",
    redirect_uri: "http://localhost:3000/auth/callback",
  });

  assert.equal(res.access_token, "mock_google_jwt_access");
  assert.match(capturedBody || "", /4\/0AeanS0_mock_google_code/);
});

// =============================================================================
// 3. Session Lifecycle & Token Injection
// =============================================================================

test("Session Lifecycle: establishing Google session and token injection in protected calls", async () => {
  const client = new KaivinaiClient("http://mock-api");
  client.setTokenProvider(() => sessionManager.getAccessToken());
  sessionManager.clearSession();

  const mockTokens: TokenResponse = {
    access_token: "mock_jwt_access_token_xyz",
    refresh_token: "mock_jwt_refresh_token_abc",
    token_type: "bearer",
    expires_in: 3600,
    expires_at: Math.floor(Date.now() / 1000) + 3600,
    scopes: ["artisan", "ingest"],
  };

  const mockUser: UserProfile = {
    id: "user-artisan-99",
    email: "contributor@gmail.com",
    username: "contributor_user",
    role: "ARTISAN",
    is_active: true,
    created_at: new Date().toISOString(),
  };

  // 1. Establish session in sessionManager
  sessionManager.setSession(mockTokens, mockUser);
  assert.equal(sessionManager.isAuthenticated(), true);
  assert.equal(sessionManager.getAccessToken(), "mock_jwt_access_token_xyz");

  // 2. Verify that protected API request automatically attaches Authorization header
  let capturedAuthHeader: string | undefined;
  globalThis.fetch = async (_input: RequestInfo | URL, init?: RequestInit) => {
    const headers = init?.headers as Record<string, string>;
    capturedAuthHeader = headers["Authorization"];
    return mockJsonResponse({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
    });
  };

  await client.review.listCandidates();
  assert.equal(capturedAuthHeader, "Bearer mock_jwt_access_token_xyz");

  // 3. Logout clears session and removes token
  sessionManager.clearSession();
  assert.equal(sessionManager.isAuthenticated(), false);
  assert.equal(sessionManager.getAccessToken(), null);
});

// =============================================================================
// 4. Studio Authorization: Any Authenticated User Can Upload
// =============================================================================

test("Studio Authorization: unauthenticated user sees authentication required prompt and no file input", () => {
  sessionManager.clearSession();

  const markup = renderToStaticMarkup(React.createElement(StudioPage));

  // Should display Guest Mode and Authentication Required
  assert.match(markup, /Guest Mode/);
  assert.match(markup, /Authentication Required/);
  assert.match(markup, /Sign In to Upload Recordings/);
  assert.match(markup, /Continue with Google/);

  // Must NOT render file upload input to unauthenticated user
  assert.doesNotMatch(markup, /type="file"/);
});

test("Studio Authorization: any authenticated user immediately receives upload console without manual verification", () => {
  sessionManager.setSession(
    {
      access_token: "contributor_jwt_token",
      refresh_token: "contributor_refresh_token",
      token_type: "bearer",
      expires_in: 3600,
      expires_at: Math.floor(Date.now() / 1000) + 3600,
      scopes: ["artisan", "ingest"],
    },
    {
      id: "contributor-user-456",
      email: "contributor@kaivinai.org",
      username: "heritage_contributor",
      role: "ARTISAN",
      is_active: true,
      created_at: new Date().toISOString(),
    }
  );

  const markup = renderToStaticMarkup(React.createElement(StudioPage));

  // Should display active contributor identity and upload interface
  assert.match(markup, /heritage_contributor/);
  assert.match(markup, /Active Contributor/);
  assert.match(markup, /Workshop Demonstration Intake Vault/);
  assert.match(markup, /Master Workshop Recording/);
  assert.match(markup, /type="file"/);

  // Reset session
  sessionManager.clearSession();
});

// =============================================================================
// 5. Dedicated Artisan Portal (/artisan) Page Structure & Elements
// =============================================================================

test("Artisan Portal: renders Google sign-in button and public archive exploration", () => {
  sessionManager.clearSession();
  const markup = renderToStaticMarkup(React.createElement(ArtisanPortalPage));

  // Verify header and branding
  assert.match(markup, /Sign In to Contribute &amp; Govern|Sign In to Contribute & Govern/);
  assert.match(markup, /Authenticate with Google/);
  assert.match(markup, /Continue with Google/);

  // Verify public access explanation is clearly highlighted
  assert.match(markup, /Looking to Explore Without Logging In\?/);
  assert.match(markup, /Browse Craft Traditions/);
});

// =============================================================================
// 6. Navigation: Contextual presentation of Artisan Portal vs Studio
// =============================================================================

test("Navbar: renders Learner Space badge and Artisan Portal link for guests", () => {
  sessionManager.clearSession();
  const markup = renderToStaticMarkup(React.createElement(Navbar));

  // Guest view: Learner Space badge and link to Artisan Portal
  assert.match(markup, /Learner Space/);
  assert.match(markup, /href="\/artisan"/);
  assert.match(markup, /Artisan Portal/);
});

test("Navbar: renders Contributor identity and Studio link for authenticated users", () => {
  sessionManager.setSession(
    {
      access_token: "auth_token",
      refresh_token: "auth_refresh",
      token_type: "bearer",
      expires_in: 3600,
      expires_at: Math.floor(Date.now() / 1000) + 3600,
      scopes: ["artisan"],
    },
    {
      id: "artisan-id",
      email: "contributor@google.com",
      username: "google_contributor",
      role: "ARTISAN",
      is_active: true,
      created_at: new Date().toISOString(),
    }
  );

  const markup = renderToStaticMarkup(React.createElement(Navbar));

  assert.match(markup, /google_contributor/);
  assert.match(markup, /href="\/studio"/);
  assert.match(markup, /Artisan Studio/);

  sessionManager.clearSession();
});

// =============================================================================
// 7. Source Code Invariant: No hardcoded demo credentials in components
// =============================================================================

test("Source Integrity: no hardcoded demo credentials in studio or artisan pages", () => {
  const studioFile = path.resolve(__dirname, "../src/app/studio/page.tsx");
  const artisanFile = path.resolve(__dirname, "../src/app/artisan/page.tsx");

  const studioSrc = fs.readFileSync(studioFile, "utf-8");
  const artisanSrc = fs.readFileSync(artisanFile, "utf-8");

  // Verify demo credentials are NOT hardcoded as input defaults
  assert.doesNotMatch(studioSrc, /useState\("master_raja"\)/);
  assert.doesNotMatch(studioSrc, /useState\("artisan_secret_123"\)/);
  assert.doesNotMatch(artisanSrc, /useState\("master_raja"\)/);
  assert.doesNotMatch(artisanSrc, /useState\("artisan_secret_123"\)/);
});

// =============================================================================
// 8. Task 6: Artisan Lesson Portal & Studio Workspace Tests
// =============================================================================

test("StudioPage: renders Craft Lessons & Manuals workspace tab", () => {
  sessionManager.clearSession();
  const markup = renderToStaticMarkup(React.createElement(StudioPage));

  assert.match(markup, /Craft Lessons &amp; Manuals|Craft Lessons & Manuals/);
  assert.match(markup, /Upload Workshop Recording/);
  assert.match(markup, /Review Extracted Techniques/);
  assert.match(markup, /Consent &amp; Rights Framework|Consent & Rights Framework/);
});

test("ArtisanLessonManager: renders lesson management workspace", () => {
  const markup = renderToStaticMarkup(
    React.createElement(ArtisanLessonManager, {
      currentArtisanId: "0192a000-0000-7000-8000-000000000099",
    })
  );

  assert.match(markup, /Artisan Lesson Workspace/);
  assert.match(markup, /Author structured visual craft lessons/);
  assert.match(markup, /Create New Lesson/);
});

test("KaivinaiClient.lessons.create: invokes POST /v1/lessons and parses lesson detail", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  let requestedUrl = "";
  let requestedMethod = "";
  let requestBody: any = null;

  globalThis.fetch = async (input, init) => {
    requestedUrl = String(input);
    requestedMethod = init?.method || "GET";
    requestBody = init?.body ? JSON.parse(String(init.body)) : null;
    return mockJsonResponse(
      {
        id: "0192a000-0000-7000-8000-000000000010",
        title: "Lost Wax Core Shaping",
        slug: "lost-wax-core-shaping-a1b2c3",
        description: "Foundational core sculpting techniques.",
        difficulty_level: "BEGINNER",
        status: "DRAFT",
        artisan_id: "0192a000-0000-7000-8000-000000000099",
        tradition_id: "0192a000-0000-7000-8000-000000000002",
        artisan_name: "Master Devasenapathy",
        tradition_name: "Swamimalai Bronze Casting",
        video_external_url: "https://www.youtube.com/watch?v=mock_video",
        video_media_id: null,
        active_manual: null,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
      201
    );
  };

  try {
    const created = await client.lessons.create({
      title: "Lost Wax Core Shaping",
      description: "Foundational core sculpting techniques.",
      tradition_id: "0192a000-0000-7000-8000-000000000002",
      difficulty_level: "BEGINNER",
      video_external_url: "https://www.youtube.com/watch?v=mock_video",
    });

    assert.equal(requestedMethod, "POST");
    assert.ok(requestedUrl.endsWith("/v1/lessons"));
    assert.equal(requestBody.title, "Lost Wax Core Shaping");
    assert.equal(requestBody.difficulty_level, "BEGINNER");
    assert.equal(created.id, "0192a000-0000-7000-8000-000000000010");
    assert.equal(created.status, "DRAFT");
    assert.equal(created.slug, "lost-wax-core-shaping-a1b2c3");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("KaivinaiClient.lessons.listMine: invokes GET /v1/lessons/mine", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  let requestedUrl = "";

  globalThis.fetch = async (input) => {
    requestedUrl = String(input);
    return mockJsonResponse([
      {
        id: "lesson_1",
        title: "Bronze Casting",
        slug: "bronze-casting",
        difficulty_level: "INTERMEDIATE",
        status: "DRAFT",
        artisan_id: "artisan_1",
        tradition_id: "swamimalai_bronze",
        has_active_manual: true,
      },
      {
        id: "lesson_2",
        title: "Lost Wax Detail",
        slug: "lost-wax-detail",
        difficulty_level: "ADVANCED",
        status: "PUBLISHED",
        artisan_id: "artisan_1",
        tradition_id: "swamimalai_bronze",
        has_active_manual: false,
      },
    ]);
  };

  try {
    const lessons = await client.lessons.listMine({ limit: 50 });
    assert.ok(requestedUrl.includes("/v1/lessons/mine?limit=50"));
    assert.equal(lessons.length, 2);
    assert.equal(lessons[0].status, "DRAFT");
    assert.equal(lessons[1].status, "PUBLISHED");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("KaivinaiClient.lessons.publish: invokes POST /v1/lessons/{id}/publish", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  let requestedUrl = "";
  let requestedMethod = "";

  globalThis.fetch = async (input, init) => {
    requestedUrl = String(input);
    requestedMethod = init?.method || "GET";
    return mockJsonResponse({
      id: "lesson_1",
      title: "Bronze Casting",
      slug: "bronze-casting",
      difficulty_level: "BEGINNER",
      status: "PUBLISHED",
      artisan_id: "artisan_1",
      tradition_id: "tradition_1",
      video_external_url: "https://www.youtube.com/watch?v=valid_video",
    });
  };

  try {
    const published = await client.lessons.publish("lesson_1");
    assert.equal(requestedMethod, "POST");
    assert.ok(requestedUrl.endsWith("/v1/lessons/lesson_1/publish"));
    assert.equal(published.status, "PUBLISHED");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("KaivinaiClient.lessons.publish: throws KaivinaiAPIError when missing video source", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  globalThis.fetch = async () => {
    return mockJsonResponse(
      {
        error: {
          code: "MISSING_VIDEO_SOURCE",
          message: "A lesson must provide a video_external_url or video_media_id before it can be published.",
          correlation_id: "corr_publish_fail",
        },
      },
      422
    );
  };

  try {
    await assert.rejects(
      async () => {
        await client.lessons.publish("lesson_without_video");
      },
      (err: any) => {
        assert.ok(err instanceof KaivinaiAPIError);
        assert.equal(err.status, 422);
        assert.match(err.message, /video_external_url or video_media_id/);
        return true;
      }
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("KaivinaiClient.lessons.listManuals: invokes GET /v1/lessons/{id}/manuals", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  let requestedUrl = "";

  globalThis.fetch = async (input) => {
    requestedUrl = String(input);
    return mockJsonResponse([
      {
        id: "man_v2",
        lesson_id: "lesson_1",
        media_asset_id: "asset_2",
        version_number: 2,
        status: "PUBLISHED",
        is_active: true,
        total_pages: 8,
        pages_with_text: 8,
        total_chunks: 14,
        total_characters: 5400,
        is_scanned_only: false,
      },
      {
        id: "man_v1",
        lesson_id: "lesson_1",
        media_asset_id: "asset_1",
        version_number: 1,
        status: "SUPERSEDED",
        is_active: false,
        total_pages: 5,
        pages_with_text: 5,
        total_chunks: 9,
        total_characters: 3200,
        is_scanned_only: false,
      },
    ]);
  };

  try {
    const manuals = await client.lessons.listManuals("lesson_1");
    assert.ok(requestedUrl.endsWith("/v1/lessons/lesson_1/manuals"));
    assert.equal(manuals.length, 2);
    assert.equal(manuals[0].version_number, 2);
    assert.equal(manuals[0].is_active, true);
    assert.equal(manuals[1].version_number, 1);
    assert.equal(manuals[1].status, "SUPERSEDED");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("KaivinaiClient.lessons.ingestManual: invokes POST /v1/lessons/{id}/manuals", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  let requestedUrl = "";
  let requestedMethod = "";
  let requestBody: any = null;

  globalThis.fetch = async (input, init) => {
    requestedUrl = String(input);
    requestedMethod = init?.method || "GET";
    requestBody = init?.body ? JSON.parse(String(init.body)) : null;
    return mockJsonResponse(
      {
        manual_id: "manual_uuid_123",
        lesson_id: "lesson_uuid_456",
        media_asset_id: "asset_uuid_789",
        version_number: 1,
        status: "PUBLISHED",
        is_active: true,
        total_pages: 12,
        pages_with_text: 12,
        total_chunks: 25,
        total_characters: 11500,
        is_scanned_only: false,
        error: null,
        error_code: null,
      },
      201
    );
  };

  try {
    const res = await client.lessons.ingestManual("lesson_uuid_456", {
      media_asset_id: "asset_uuid_789",
    });

    assert.equal(requestedMethod, "POST");
    assert.ok(requestedUrl.endsWith("/v1/lessons/lesson_uuid_456/manuals"));
    assert.equal(requestBody.media_asset_id, "asset_uuid_789");
    assert.equal(res.status, "PUBLISHED");
    assert.equal(res.version_number, 1);
    assert.equal(res.total_chunks, 25);
    assert.equal(res.is_active, true);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

// =============================================================================
// 9. LEARNER Role Gating & Navigation (MVP Revival)
// =============================================================================

test("Studio Authorization: signed-in LEARNER sees role requirement notice and no upload form", () => {
  sessionManager.setSession(
    {
      access_token: "learner_jwt_token",
      refresh_token: "learner_refresh_token",
      token_type: "bearer",
      expires_in: 3600,
      expires_at: Math.floor(Date.now() / 1000) + 3600,
      scopes: ["claims:read"],
    },
    {
      id: "learner-user-123",
      email: "learner@example.com",
      username: "curious_learner",
      role: "LEARNER",
      is_active: true,
      created_at: new Date().toISOString(),
    }
  );

  try {
    const markup = renderToStaticMarkup(React.createElement(StudioPage));
    assert.match(markup, /curious_learner/);
    assert.match(markup, /Learner Account/);
    assert.match(markup, /Contributor Access Required to Upload Recordings/);
    assert.match(markup, /LEARNER/);
    assert.doesNotMatch(markup, /type="file"/);
  } finally {
    sessionManager.clearSession();
  }
});

test("Navbar & Artisan Portal: render Learner role accurately for signed-in LEARNER", () => {
  sessionManager.setSession(
    {
      access_token: "learner_jwt_token",
      refresh_token: "learner_refresh_token",
      token_type: "bearer",
      expires_in: 3600,
      expires_at: Math.floor(Date.now() / 1000) + 3600,
      scopes: ["claims:read"],
    },
    {
      id: "learner-user-123",
      email: "learner@example.com",
      username: "curious_learner",
      role: "LEARNER",
      is_active: true,
      created_at: new Date().toISOString(),
    }
  );

  try {
    const navMarkup = renderToStaticMarkup(React.createElement(Navbar));
    assert.match(navMarkup, />Learner</);
    assert.doesNotMatch(navMarkup, />Contributor</);

    const portalMarkup = renderToStaticMarkup(React.createElement(ArtisanPortalPage));
    assert.match(portalMarkup, /Learner Account/);
    assert.match(portalMarkup, /Signed in as Learner/);
  } finally {
    sessionManager.clearSession();
  }
});

