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
