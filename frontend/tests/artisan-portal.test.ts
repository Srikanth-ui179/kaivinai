/**
 * Artisan Portal & Learner Separation Verification Tests.
 *
 * Verifies:
 * 1. Public Learner Mode: Unauthenticated guest access remains default, open, and unrestricted for public exploration.
 * 2. Artisan Portal: Dedicated /artisan portal with registration and sign-in options, connected to backend APIs.
 * 3. Validation & Error Handling: Input validation, HTTP 401/403/409 handling, clear messages without credential leakage.
 * 4. Token & Session Management: Presentation token lifecycle, session persistence, automatic header injection, and logout.
 * 5. Studio Role Boundary: Upload and candidate review require authenticated artisan/curator role; learners are explicitly restricted.
 * 6. Hardcoded Credentials Removal: Neither studio nor artisan pages hardcode demo credentials like master_raja.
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
import ArtisanPortalPage, { ArtisanPortalPageProps } from "../src/app/artisan/page";
import {
  TokenResponse,
  UserProfile,
  RegisterRequest,
  LoginRequest,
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
// 2. Artisan Portal: Registration & Validation
// =============================================================================

test("Artisan Registration: registers account with backend without role and handles validation", async () => {
  const client = new KaivinaiClient("http://mock-api");
  let requestBody: RegisterRequest | undefined;

  globalThis.fetch = async (_input: RequestInfo | URL, init?: RequestInit) => {
    requestBody = JSON.parse(init?.body as string);
    return mockJsonResponse<UserProfile>({
      id: "artisan-uuid-101",
      email: "master@swamimalai.org",
      username: "master_sthapati",
      role: "LEARNER",
      is_active: true,
      created_at: new Date().toISOString(),
    }, 201);
  };

  const profile = await client.auth.register({
    email: "master@swamimalai.org",
    username: "master_sthapati",
    password: "SecureCraftPassword2026!",
  });

  assert.equal(requestBody?.username, "master_sthapati");
  assert.equal(requestBody?.email, "master@swamimalai.org");
  assert.equal(requestBody?.role, undefined);
  assert.equal(profile.id, "artisan-uuid-101");
  assert.equal(profile.role, "LEARNER");
});

test("Artisan Registration: handles duplicate email/username 409 conflict gracefully", async () => {
  const client = new KaivinaiClient("http://mock-api");

  globalThis.fetch = async () => {
    return mockJsonResponse(
      {
        error: {
          code: "USER_ALREADY_EXISTS",
          message: "A user with this username or email already exists.",
        },
      },
      409
    );
  };

  await assert.rejects(
    async () => {
      await client.auth.register({
        email: "existing@workshop.org",
        username: "existing_master",
        password: "Password123!",
      });
    },
    (err: unknown) => {
      assert(err instanceof KaivinaiAPIError);
      assert.equal(err.status, 409);
      assert.equal(err.code, "USER_ALREADY_EXISTS");
      assert.match(err.message, /already exists/);
      return true;
    }
  );
});

// =============================================================================
// 3. Artisan Sign In, Session Lifecycle & Token Injection
// =============================================================================

test("Artisan Authentication: login, profile resolution, and token injection in protected calls", async () => {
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
    email: "raja@kalamkari.org",
    username: "raja_kalamkari",
    role: "ARTISAN",
    is_active: true,
    created_at: new Date().toISOString(),
  };

  // 1. Mock login
  globalThis.fetch = async (input: RequestInfo | URL) => {
    const urlStr = input.toString();
    if (urlStr.includes("/v1/auth/login")) {
      return mockJsonResponse(mockTokens);
    }
    if (urlStr.includes("/v1/auth/me")) {
      return mockJsonResponse(mockUser);
    }
    return mockJsonResponse({});
  };

  const tokenRes = await client.auth.login({
    username_or_email: "raja_kalamkari",
    password: "CorrectArtisanPassword!",
  });

  assert.equal(tokenRes.access_token, "mock_jwt_access_token_xyz");

  const profile = await client.auth.getMe({ token: tokenRes.access_token });
  assert.equal(profile.username, "raja_kalamkari");
  assert.equal(profile.role, "ARTISAN");

  // 2. Establish session in sessionManager
  sessionManager.setSession(tokenRes, profile);
  assert.equal(sessionManager.isAuthenticated(), true);
  assert.equal(sessionManager.isArtisan(), true);
  assert.equal(sessionManager.isLearner(), false);
  assert.equal(sessionManager.getAccessToken(), "mock_jwt_access_token_xyz");

  // 3. Verify that protected API request automatically attaches Authorization header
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

  // 4. Logout clears session and removes token
  sessionManager.clearSession();
  assert.equal(sessionManager.isAuthenticated(), false);
  assert.equal(sessionManager.getAccessToken(), null);
});

test("Artisan Authentication: invalid credentials reject with clear error", async () => {
  const client = new KaivinaiClient("http://mock-api");

  globalThis.fetch = async () => {
    return mockJsonResponse(
      {
        error: {
          code: "INVALID_CREDENTIALS",
          message: "Invalid username or password.",
        },
      },
      401
    );
  };

  await assert.rejects(
    async () => {
      await client.auth.login({
        username_or_email: "wrong_user",
        password: "wrong_password",
      });
    },
    (err: unknown) => {
      assert(err instanceof KaivinaiAPIError);
      assert.equal(err.status, 401);
      assert.equal(err.code, "INVALID_CREDENTIALS");
      return true;
    }
  );
});

// =============================================================================
// 4. Studio Role Boundary: Learner vs Artisan Access Control
// =============================================================================

test("Studio Authorization: unauthenticated user sees authentication required prompt and no uploader", () => {
  sessionManager.clearSession();

  const markup = renderToStaticMarkup(React.createElement(StudioPage));

  // Should display Guest Mode and Authentication Required
  assert.match(markup, /Guest Mode/);
  assert.match(markup, /Authentication Required/);
  assert.match(markup, /Sign In to Upload Recordings/);
  assert.match(markup, /Artisan Portal/);

  // Must NOT render file upload input to unauthenticated user
  assert.doesNotMatch(markup, /type="file"/);
});

test("Studio Authorization: authenticated Learner sees role boundary notice", () => {
  sessionManager.setSession(
    {
      access_token: "learner_jwt_token",
      refresh_token: "learner_refresh_token",
      token_type: "bearer",
      expires_in: 3600,
      expires_at: Math.floor(Date.now() / 1000) + 3600,
      scopes: ["learner"],
    },
    {
      id: "learner-user-123",
      email: "learner@student.edu",
      username: "craft_learner_anand",
      role: "LEARNER",
      is_active: true,
      created_at: new Date().toISOString(),
    }
  );

  const markup = renderToStaticMarkup(React.createElement(StudioPage));

  // Should explicitly identify the user and explain role boundary
  assert.match(markup, /craft_learner_anand/);
  assert.match(markup, /Role Boundary: Artisan Access Required/);
  assert.match(markup, /Workshop Uploads Reserved for Artisans/);
  assert.match(markup, /strictly restricted to verified Master Artisans/);
  assert.match(markup, /Browse Crafts in Learner Mode/);

  // Must NOT render file upload input to learner
  assert.doesNotMatch(markup, /type="file"/);
});

test("Studio Authorization: authenticated Artisan receives active workspace console", () => {
  sessionManager.setSession(
    {
      access_token: "artisan_jwt_token",
      refresh_token: "artisan_refresh_token",
      token_type: "bearer",
      expires_in: 3600,
      expires_at: Math.floor(Date.now() / 1000) + 3600,
      scopes: ["artisan", "ingest"],
    },
    {
      id: "artisan-user-456",
      email: "master@thanjavur.in",
      username: "thanjavur_master_selvam",
      role: "ARTISAN",
      is_active: true,
      created_at: new Date().toISOString(),
    }
  );

  const markup = renderToStaticMarkup(React.createElement(StudioPage));

  // Should display active artisan identity and upload interface
  assert.match(markup, /thanjavur_master_selvam/);
  assert.match(markup, /Master Artisan/);
  assert.match(markup, /Active Contributor/);
  assert.match(markup, /Workshop Demonstration Intake Vault/);
  assert.match(markup, /Master Workshop Recording/);

  // Reset session
  sessionManager.clearSession();
});

// =============================================================================
// 5. Dedicated Artisan Portal (/artisan) Page Structure & Elements
// =============================================================================

test("Artisan Portal: renders sign-in and registration tabs with proper controls", () => {
  sessionManager.clearSession();
  const signinMarkup = renderToStaticMarkup(React.createElement<ArtisanPortalPageProps>(ArtisanPortalPage, { searchParams: { tab: "signin" } }));

  // Verify header and branding
  assert.match(signinMarkup, /Master Artisan &amp; Workshop Gateway|Master Artisan & Workshop Gateway/);
  assert.match(signinMarkup, /Sign In to Workshop/);
  assert.match(signinMarkup, /Register Account/);

  // Verify form controls for sign in
  assert.match(signinMarkup, /artisan-login-username/);
  assert.match(signinMarkup, /artisan-login-password/);

  // Verify educational and governance principles are presented
  assert.match(signinMarkup, /Artisan Authority &amp; Consent Deeds|Artisan Authority & Consent Deeds/);
  assert.match(signinMarkup, /Looking to Learn or Explore\?/);

  // Render register tab
  const registerMarkup = renderToStaticMarkup(React.createElement<ArtisanPortalPageProps>(ArtisanPortalPage, { searchParams: { tab: "register" } }));

  // Verify onboarding notice is rendered and role dropdown is removed
  assert.match(registerMarkup, /Artisan Onboarding Notice/);
  assert.match(registerMarkup, /Separate Verification Required for Studio Access/);
  assert.doesNotMatch(registerMarkup, /id="artisan-reg-role"/);
  assert.match(registerMarkup, /artisan-reg-username/);
  assert.match(registerMarkup, /artisan-reg-email/);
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

test("Navbar: renders Artisan identity and Studio link for authenticated artisans", () => {
  sessionManager.setSession(
    {
      access_token: "artisan_token",
      refresh_token: "artisan_refresh",
      token_type: "bearer",
      expires_in: 3600,
      expires_at: Math.floor(Date.now() / 1000) + 3600,
      scopes: ["artisan"],
    },
    {
      id: "artisan-id",
      email: "master@artisan.org",
      username: "master_craftsman",
      role: "ARTISAN",
      is_active: true,
      created_at: new Date().toISOString(),
    }
  );

  const markup = renderToStaticMarkup(React.createElement(Navbar));

  assert.match(markup, /master_craftsman/);
  assert.match(markup, /Artisan/);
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
