"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { sessionManager, SessionState } from "../../lib/auth";
import { apiClient, KaivinaiAPIError } from "../../lib/api";
import { Alert, Badge, Button, Card, CardContent, CardHeader, CardTitle, Input } from "../../components/ui";
import { MediaUploader } from "../../components/studio/MediaUploader";
import { CandidateReviewQueue } from "../../components/studio/CandidateReviewQueue";

export default function StudioPage() {
  const [session, setSession] = useState<SessionState>(sessionManager.getSession());
  const [activeTab, setActiveTab] = useState<"upload" | "review" | "consent">("upload");

  // Authentication form state for unauthenticated users
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [authError, setAuthError] = useState<string | null>(null);
  const [isLoggingIn, setIsLoggingIn] = useState(false);

  useEffect(() => {
    const unsubscribe = sessionManager.subscribe((newSession) => {
      setSession(newSession);
    });
    return () => {
      unsubscribe();
    };
  }, []);

  const isAuthorizedArtisan =
    session.isAuthenticated &&
    (session.user?.role === "ARTISAN" || session.user?.role === "CURATOR" || session.user?.role === "ADMIN");

  const isLearner = session.isAuthenticated && session.user?.role === "LEARNER";

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmedUsername = username.trim();
    if (!trimmedUsername || !password) {
      setAuthError("Please provide both your registered username and password.");
      return;
    }

    setIsLoggingIn(true);
    setAuthError(null);
    try {
      const tokenRes = await apiClient.auth.login({
        username_or_email: trimmedUsername,
        password,
      });

      // Update session with token and fetch profile
      const userProfile = await apiClient.auth.getMe({
        token: tokenRes.access_token,
      });

      sessionManager.setSession(tokenRes, userProfile);
      setUsername("");
      setPassword("");
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        if (err.status === 401 || err.status === 403) {
          setAuthError(err.message || "Invalid username or password. Please verify your artisan credentials.");
        } else if (err.code === "NETWORK_ERROR") {
          setAuthError("Archive authentication gateway is currently offline or unreachable. Please try again later.");
        } else {
          setAuthError(err.message);
        }
      } else if (err instanceof Error) {
        setAuthError(err.message);
      } else {
        setAuthError("Sign-in failed. Please verify your credentials.");
      }
    } finally {
      setIsLoggingIn(false);
    }
  };

  return (
    <div className="app-container" style={{ padding: "3.5rem 1.5rem 4rem 1.5rem" }}>
      {/* Studio Header */}
      <div style={{ marginBottom: "2.5rem" }}>
        <div style={{ display: "inline-flex", gap: "0.5rem", marginBottom: "0.75rem", flexWrap: "wrap" }}>
          <Badge variant="terracotta">Artisan Authority</Badge>
          <Badge variant="forest">Heritage Governance</Badge>
        </div>
        <h1
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: "clamp(2rem, 3.8vw, 2.75rem)",
            fontWeight: 500,
            marginBottom: "0.75rem",
            color: "var(--text-primary)",
          }}
        >
          Artisan Studio
        </h1>
        <p style={{ color: "var(--text-secondary)", fontSize: "1.05rem", maxWidth: "780px", lineHeight: 1.65 }}>
          Preserve your workshop&apos;s living lineage, upload master craft recordings, establish your consent deeds,
          and govern how your knowledge is shared with learners.
        </p>
      </div>

      {/* Session State Banner (Professional Workspace Console) */}
      <Card style={{ marginBottom: "2.5rem", backgroundColor: "var(--bg-parchment)", border: "1px solid var(--border-subtle)" }}>
        <CardContent style={{ padding: "1.75rem", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1.25rem" }}>
          <div style={{ display: "flex", gap: "1.25rem", alignItems: "center" }}>
            <div
              style={{
                width: "52px",
                height: "52px",
                borderRadius: "var(--radius-sm)",
                backgroundColor: isAuthorizedArtisan ? "var(--color-forest-light)" : "var(--bg-canvas)",
                color: isAuthorizedArtisan ? "var(--color-forest)" : "var(--text-muted)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: "1.6rem",
                border: "1px solid var(--border-subtle)",
              }}
            >
              {session.isAuthenticated ? (isAuthorizedArtisan ? "🧑‍🎨" : "👤") : "🔒"}
            </div>

            <div>
              {session.isAuthenticated && session.user ? (
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", flexWrap: "wrap" }}>
                    <strong style={{ fontSize: "1.15rem", color: "var(--text-primary)" }}>{session.user.username}</strong>
                    <Badge variant={isAuthorizedArtisan ? "forest" : "terracotta"} size="sm">
                      {session.user.role === "ARTISAN" ? "Master Artisan" : session.user.role === "CURATOR" ? "Heritage Curator" : session.user.role}
                    </Badge>
                  </div>
                  <span style={{ fontSize: "0.825rem", color: "var(--text-muted)", marginTop: "0.2rem", display: "block" }}>
                    Account ID: <code>{session.user.id}</code> • Status: {isAuthorizedArtisan ? "Active Contributor" : "Learner (Restricted from Uploads)"}
                  </span>
                </div>
              ) : (
                <div>
                  <strong style={{ fontSize: "1.1rem", color: "var(--text-primary)" }}>Guest Mode (Artisan Authentication Required)</strong>
                  <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", margin: "0.2rem 0 0 0" }}>
                    Sign in with your registered artisan credentials below or visit the Artisan Portal to register.
                  </p>
                </div>
              )}
            </div>
          </div>

          <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap" }}>
            {!session.isAuthenticated && (
              <Link href="/artisan" style={{ textDecoration: "none" }}>
                <Button variant="secondary" size="sm">
                  Artisan Portal →
                </Button>
              </Link>
            )}
            {session.isAuthenticated && (
              <Button variant="outline" size="sm" onClick={() => sessionManager.clearSession()}>
                Sign Out
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Unauthenticated Login Card */}
      {!session.isAuthenticated && (
        <Card style={{ marginBottom: "2.5rem", border: "1px solid var(--border-strong)", backgroundColor: "var(--bg-surface)" }}>
          <CardHeader>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
              <div>
                <CardTitle style={{ fontSize: "1.25rem", fontFamily: "var(--font-serif)" }}>
                  Artisan Studio Sign-In
                </CardTitle>
                <p style={{ fontSize: "0.85rem", color: "var(--text-muted)", margin: "0.25rem 0 0 0" }}>
                  Authenticate with your registered workshop credentials to unlock direct intake and candidate review.
                </p>
              </div>
              <Link href="/artisan" style={{ fontSize: "0.875rem", color: "var(--color-terracotta)", textDecoration: "none", fontWeight: 500 }}>
                Need to register? Visit Artisan Portal →
              </Link>
            </div>
          </CardHeader>
          <CardContent>
            {authError && (
              <Alert variant="error" title="Sign-In Error" style={{ marginBottom: "1.25rem" }}>
                {authError}
              </Alert>
            )}
            <form onSubmit={handleLogin} style={{ display: "flex", gap: "1.25rem", flexWrap: "wrap", alignItems: "flex-end" }}>
              <div style={{ flex: 1, minWidth: "220px" }}>
                <Input
                  label="Username or Email"
                  id="studio-login-username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="Enter your username or email"
                  required
                />
              </div>
              <div style={{ flex: 1, minWidth: "220px" }}>
                <Input
                  label="Password"
                  id="studio-login-password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  required
                />
              </div>
              <Button type="submit" variant="primary" disabled={isLoggingIn} style={{ height: "42px", minWidth: "160px" }}>
                {isLoggingIn ? "Signing in..." : "Sign In to Studio"}
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      {/* Workspace Tabs Navigation */}
      <div
        style={{
          display: "flex",
          gap: "1.5rem",
          borderBottom: "1px solid var(--border-subtle)",
          marginBottom: "2rem",
        }}
        role="tablist"
      >
        <button
          onClick={() => setActiveTab("upload")}
          className={`editorial-tab-btn ${activeTab === "upload" ? "active" : ""}`}
          aria-selected={activeTab === "upload"}
          role="tab"
        >
          1. Upload Workshop Recording
        </button>

        <button
          onClick={() => setActiveTab("review")}
          className={`editorial-tab-btn ${activeTab === "review" ? "active" : ""}`}
          aria-selected={activeTab === "review"}
          role="tab"
        >
          2. Review Extracted Techniques
        </button>

        <button
          onClick={() => setActiveTab("consent")}
          className={`editorial-tab-btn ${activeTab === "consent" ? "active" : ""}`}
          aria-selected={activeTab === "consent"}
          role="tab"
        >
          3. Consent & Rights Framework
        </button>
      </div>

      {/* Tab 1: Upload Media */}
      {activeTab === "upload" && (
        isAuthorizedArtisan ? (
          <MediaUploader currentArtisanId={session.user?.id} />
        ) : isLearner ? (
          <Card style={{ backgroundColor: "var(--bg-parchment)", border: "1px solid var(--border-strong)", padding: "2.5rem 2rem", textAlign: "center" }}>
            <div style={{ maxWidth: "580px", margin: "0 auto" }}>
              <Badge variant="terracotta" style={{ marginBottom: "1rem" }}>Role Boundary: Artisan Access Required</Badge>
              <h3 style={{ fontFamily: "var(--font-serif)", fontSize: "1.5rem", marginBottom: "0.75rem", color: "var(--text-primary)" }}>
                Workshop Uploads Reserved for Artisans
              </h3>
              <p style={{ color: "var(--text-secondary)", fontSize: "0.95rem", lineHeight: 1.6, marginBottom: "1.5rem" }}>
                You are currently signed in as <strong>{session.user?.username}</strong> with a <strong>Learner</strong> profile.
                In Kaivinai, primary video uploads and technique contributions are strictly restricted to verified Master Artisans and Heritage Curators to preserve authenticity.
              </p>
              <div style={{ display: "flex", gap: "1rem", justifyContent: "center", flexWrap: "wrap" }}>
                <Link href="/explore" style={{ textDecoration: "none" }}>
                  <Button variant="primary">Browse Crafts in Learner Mode</Button>
                </Link>
                <Link href="/artisan" style={{ textDecoration: "none" }}>
                  <Button variant="secondary">Artisan Portal / Switch Account</Button>
                </Link>
              </div>
            </div>
          </Card>
        ) : (
          <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)", padding: "2.5rem 2rem", textAlign: "center" }}>
            <div style={{ maxWidth: "560px", margin: "0 auto" }}>
              <Badge variant="terracotta" style={{ marginBottom: "1rem" }}>Authentication Required</Badge>
              <h3 style={{ fontFamily: "var(--font-serif)", fontSize: "1.5rem", marginBottom: "0.75rem", color: "var(--text-primary)" }}>
                Sign In to Upload Recordings
              </h3>
              <p style={{ color: "var(--text-secondary)", fontSize: "0.95rem", lineHeight: 1.6, marginBottom: "1.75rem" }}>
                Direct intake of primary craft recordings requires an authenticated Master Artisan or Heritage Curator account.
                Please sign in above or visit the Artisan Portal to register.
              </p>
              <div style={{ display: "flex", gap: "1rem", justifyContent: "center", flexWrap: "wrap" }}>
                <Link href="/artisan" style={{ textDecoration: "none" }}>
                  <Button variant="primary">Visit Artisan Portal (Sign In or Register) →</Button>
                </Link>
                <Link href="/explore" style={{ textDecoration: "none" }}>
                  <Button variant="outline">Explore Crafts (Learner Mode)</Button>
                </Link>
              </div>
            </div>
          </Card>
        )
      )}

      {/* Tab 2: Candidate Review */}
      {activeTab === "review" && (
        isAuthorizedArtisan ? (
          <CandidateReviewQueue />
        ) : isLearner ? (
          <Card style={{ backgroundColor: "var(--bg-parchment)", border: "1px solid var(--border-strong)", padding: "2.5rem 2rem", textAlign: "center" }}>
            <div style={{ maxWidth: "580px", margin: "0 auto" }}>
              <Badge variant="terracotta" style={{ marginBottom: "1rem" }}>Role Boundary: Artisan Access Required</Badge>
              <h3 style={{ fontFamily: "var(--font-serif)", fontSize: "1.5rem", marginBottom: "0.75rem", color: "var(--text-primary)" }}>
                Technique Review Queue Restricted
              </h3>
              <p style={{ color: "var(--text-secondary)", fontSize: "0.95rem", lineHeight: 1.6, marginBottom: "1.5rem" }}>
                You are currently signed in as <strong>{session.user?.username}</strong> with a <strong>Learner</strong> profile.
                Reviewing, approving, or correcting extracted knowledge claims requires an authoritative Master Artisan or Curator role.
              </p>
              <div style={{ display: "flex", gap: "1rem", justifyContent: "center", flexWrap: "wrap" }}>
                <Link href="/explore" style={{ textDecoration: "none" }}>
                  <Button variant="primary">Browse Verified Crafts</Button>
                </Link>
                <Link href="/artisan" style={{ textDecoration: "none" }}>
                  <Button variant="secondary">Artisan Portal / Switch Account</Button>
                </Link>
              </div>
            </div>
          </Card>
        ) : (
          <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)", padding: "2.5rem 2rem", textAlign: "center" }}>
            <div style={{ maxWidth: "560px", margin: "0 auto" }}>
              <Badge variant="terracotta" style={{ marginBottom: "1rem" }}>Authentication Required</Badge>
              <h3 style={{ fontFamily: "var(--font-serif)", fontSize: "1.5rem", marginBottom: "0.75rem", color: "var(--text-primary)" }}>
                Sign In to Review Candidate Techniques
              </h3>
              <p style={{ color: "var(--text-secondary)", fontSize: "0.95rem", lineHeight: 1.6, marginBottom: "1.75rem" }}>
                Reviewing and approving extracted craft techniques requires an authenticated Master Artisan or Heritage Curator account.
              </p>
              <div style={{ display: "flex", gap: "1rem", justifyContent: "center", flexWrap: "wrap" }}>
                <Link href="/artisan" style={{ textDecoration: "none" }}>
                  <Button variant="primary">Visit Artisan Portal (Sign In or Register) →</Button>
                </Link>
                <Link href="/explore" style={{ textDecoration: "none" }}>
                  <Button variant="outline">Explore Crafts (Learner Mode)</Button>
                </Link>
              </div>
            </div>
          </Card>
        )
      )}

      {/* Tab 3: Consent & Rights Framework */}
      {activeTab === "consent" && (
        <div style={{ display: "grid", gridTemplateColumns: "1fr", gap: "1.75rem" }}>
          <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)" }}>
            <CardHeader>
              <CardTitle style={{ fontFamily: "var(--font-serif)", fontSize: "1.5rem" }}>
                Artisan Consent & Governance Framework
              </CardTitle>
            </CardHeader>
            <CardContent style={{ fontSize: "0.95rem", lineHeight: 1.65, color: "var(--text-secondary)" }}>
              <p style={{ marginBottom: "1.25rem" }}>
                In Kaivinai, artisan consent is granular, explicit, and revocable.
                Contributing craft recordings does not surrender your intellectual authority or give away unrestricted rights.
                You decide exactly how your recordings and techniques may be used.
              </p>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "1.5rem", marginTop: "1.75rem" }}>
                <div style={{ padding: "1.5rem", backgroundColor: "var(--bg-parchment)", borderRadius: "var(--radius-sm)", border: "1px solid var(--border-subtle)" }}>
                  <Badge variant="forest" size="sm" style={{ marginBottom: "0.6rem" }}>Scope A: Educational Sharing</Badge>
                  <h4 style={{ fontSize: "1.1rem", marginBottom: "0.4rem", color: "var(--text-primary)" }}>Pedagogical Demonstration</h4>
                  <p style={{ fontSize: "0.875rem", color: "var(--text-secondary)", margin: 0, lineHeight: 1.55 }}>
                    Permits streaming timestamped excerpts to verified learners with full artisan attribution.
                  </p>
                </div>

                <div style={{ padding: "1.5rem", backgroundColor: "var(--bg-parchment)", borderRadius: "var(--radius-sm)", border: "1px solid var(--border-subtle)" }}>
                  <Badge variant="ochre" size="sm" style={{ marginBottom: "0.6rem" }}>Scope B: Technique Assistance</Badge>
                  <h4 style={{ fontSize: "1.1rem", marginBottom: "0.4rem", color: "var(--text-primary)" }}>Draft Technique Documentation</h4>
                  <p style={{ fontSize: "0.875rem", color: "var(--text-secondary)", margin: 0, lineHeight: 1.55 }}>
                    Authorizes draft descriptions to be prepared for your personal review queue only.
                  </p>
                </div>

                <div style={{ padding: "1.5rem", backgroundColor: "var(--bg-parchment)", borderRadius: "var(--radius-sm)", border: "1px solid var(--border-subtle)" }}>
                  <Badge variant="crimson" size="sm" style={{ marginBottom: "0.6rem" }}>Scope C: Sacred & Restricted</Badge>
                  <h4 style={{ fontSize: "1.1rem", marginBottom: "0.4rem", color: "var(--text-primary)" }}>Workshop Confidentiality</h4>
                  <p style={{ fontSize: "0.875rem", color: "var(--text-secondary)", margin: 0, lineHeight: 1.55 }}>
                    Strictly isolates proprietary formulations or sacred methods from public searches.
                  </p>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
