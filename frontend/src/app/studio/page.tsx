"use client";

import React, { useEffect, useState } from "react";
import { sessionManager, SessionState } from "../../lib/auth";
import { apiClient, KaivinaiAPIError } from "../../lib/api";
import { Alert, Badge, Button, Card, CardContent, CardHeader, CardTitle, Input } from "../../components/ui";
import { MediaUploader } from "../../components/studio/MediaUploader";
import { CandidateReviewQueue } from "../../components/studio/CandidateReviewQueue";

export default function StudioPage() {
  const [session, setSession] = useState<SessionState>(sessionManager.getSession());
  const [activeTab, setActiveTab] = useState<"upload" | "review" | "consent">("upload");

  // Authentication form state for unauthenticated users
  const [username, setUsername] = useState("master_raja");
  const [password, setPassword] = useState("artisan_secret_123");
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

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoggingIn(true);
    setAuthError(null);
    try {
      const tokenRes = await apiClient.auth.login({
        username_or_email: username,
        password,
      });

      // Update session with token and fetch profile
      const userProfile = await apiClient.auth.getMe({
        token: tokenRes.access_token,
      });

      sessionManager.setSession(tokenRes, userProfile);
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setAuthError(err.message);
      } else if (err instanceof Error) {
        setAuthError(err.message);
      } else {
        setAuthError("Authentication failed. Please verify credentials.");
      }
    } finally {
      setIsLoggingIn(false);
    }
  };

  return (
    <div className="app-container" style={{ padding: "2.5rem 1.5rem 5rem 1.5rem" }}>
      {/* Studio Header */}
      <div style={{ marginBottom: "2rem" }}>
        <div style={{ display: "inline-flex", gap: "0.5rem", marginBottom: "0.5rem" }}>
          <Badge variant="terracotta">Artisan Epistemic Primacy</Badge>
          <Badge variant="ochre">Knowledge Sovereignty</Badge>
        </div>
        <h1 style={{ marginBottom: "0.5rem" }}>Artisan Contribution & Review Studio</h1>
        <p style={{ color: "var(--text-secondary)", fontSize: "1.05rem", maxWidth: "800px" }}>
          Preserve your workshop&apos;s living lineage, upload master craft recordings, establish explicit consent deeds,
          and govern canonical knowledge claims with full authority over AI candidate extractions.
        </p>
      </div>

      {/* Session State Banner */}
      <Card style={{ marginBottom: "2rem", backgroundColor: "var(--bg-surface-elevated)" }}>
        <CardContent style={{ padding: "1.25rem", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1rem" }}>
          <div style={{ display: "flex", gap: "1rem", alignItems: "center" }}>
            <div
              style={{
                width: "48px",
                height: "48px",
                borderRadius: "var(--radius-md)",
                backgroundColor: session.isAuthenticated && session.user?.role === "ARTISAN" ? "var(--color-emerald-light)" : "var(--bg-surface-subtle)",
                color: session.isAuthenticated && session.user?.role === "ARTISAN" ? "var(--color-emerald-grounded)" : "var(--text-muted)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: "1.5rem",
              }}
            >
              {session.isAuthenticated ? "🧑‍🎨" : "👤"}
            </div>

            <div>
              {session.isAuthenticated && session.user ? (
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                    <strong style={{ fontSize: "1.05rem" }}>{session.user.username}</strong>
                    <Badge variant={session.user.role === "ARTISAN" ? "emerald" : "terracotta"} size="sm">
                      {session.user.role}
                    </Badge>
                  </div>
                  <span style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
                    User ID: <code>{session.user.id}</code> • Role: {session.user.role}
                  </span>
                </div>
              ) : (
                <div>
                  <strong style={{ fontSize: "1.05rem" }}>Unauthenticated Session (Guest Mode)</strong>
                  <p style={{ fontSize: "0.85rem", color: "var(--text-muted)", margin: 0 }}>
                    Please sign in below with your artisan credentials to upload recordings or review candidate claims.
                  </p>
                </div>
              )}
            </div>
          </div>

          <div>
            {session.isAuthenticated && (
              <Button variant="outline" size="sm" onClick={() => sessionManager.clearSession()}>
                Log Out
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Unauthenticated Login Card if needed */}
      {!session.isAuthenticated && (
        <Card style={{ marginBottom: "2rem", border: "1px dashed var(--border-strong)" }}>
          <CardHeader>
            <CardTitle style={{ fontSize: "1.1rem" }}>Artisan Sign-In Gateway</CardTitle>
          </CardHeader>
          <CardContent>
            {authError && (
              <Alert variant="error" title="Sign-In Error" style={{ marginBottom: "1rem" }}>
                {authError}
              </Alert>
            )}
            <form onSubmit={handleLogin} style={{ display: "flex", gap: "1rem", flexWrap: "wrap", alignItems: "flex-end" }}>
              <div style={{ flex: 1, minWidth: "220px" }}>
                <Input
                  label="Username"
                  id="studio-login-username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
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
                  required
                />
              </div>
              <Button type="submit" variant="primary" disabled={isLoggingIn} style={{ height: "42px" }}>
                {isLoggingIn ? "Authenticating..." : "Sign In"}
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      {/* Tabs Switcher: Upload vs Review vs Consent */}
      <div
        style={{
          display: "flex",
          gap: "1rem",
          borderBottom: "1px solid var(--border-subtle)",
          marginBottom: "2rem",
        }}
      >
        <button
          onClick={() => setActiveTab("upload")}
          style={{
            background: "none",
            border: "none",
            padding: "0.6rem 0.5rem",
            fontSize: "1rem",
            fontWeight: 600,
            cursor: "pointer",
            color: activeTab === "upload" ? "var(--color-terracotta)" : "var(--text-secondary)",
            borderBottom: activeTab === "upload" ? "2px solid var(--color-terracotta)" : "2px solid transparent",
          }}
          aria-selected={activeTab === "upload"}
          role="tab"
        >
          1. Upload Master Recording
        </button>

        <button
          onClick={() => setActiveTab("review")}
          style={{
            background: "none",
            border: "none",
            padding: "0.6rem 0.5rem",
            fontSize: "1rem",
            fontWeight: 600,
            cursor: "pointer",
            color: activeTab === "review" ? "var(--color-terracotta)" : "var(--text-secondary)",
            borderBottom: activeTab === "review" ? "2px solid var(--color-terracotta)" : "2px solid transparent",
          }}
          aria-selected={activeTab === "review"}
          role="tab"
        >
          2. Candidate Review Queue
        </button>

        <button
          onClick={() => setActiveTab("consent")}
          style={{
            background: "none",
            border: "none",
            padding: "0.6rem 0.5rem",
            fontSize: "1rem",
            fontWeight: 600,
            cursor: "pointer",
            color: activeTab === "consent" ? "var(--color-terracotta)" : "var(--text-secondary)",
            borderBottom: activeTab === "consent" ? "2px solid var(--color-terracotta)" : "2px solid transparent",
          }}
          aria-selected={activeTab === "consent"}
          role="tab"
        >
          3. Consent & Rights Governance
        </button>
      </div>

      {/* Tab 1: Upload Media */}
      {activeTab === "upload" && (
        <MediaUploader currentArtisanId={session.user?.id} />
      )}

      {/* Tab 2: Candidate Review */}
      {activeTab === "review" && (
        <CandidateReviewQueue />
      )}

      {/* Tab 3: Consent & Rights Framework */}
      {activeTab === "consent" && (
        <div style={{ display: "grid", gridTemplateColumns: "1fr", gap: "1.5rem" }}>
          <Card>
            <CardHeader>
              <CardTitle>Artisan Consent Deed Architecture (Phase 12 Invariant)</CardTitle>
            </CardHeader>
            <CardContent style={{ fontSize: "0.95rem", lineHeight: 1.6, color: "var(--text-secondary)" }}>
              <p style={{ marginBottom: "1rem" }}>
                In Kaivinai, consent is granular, explicit, and revocable. Under Phase 12 Security & Governance,
                contributing craft material does not surrender intellectual sovereignty or grant indiscriminate machine learning rights.
              </p>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "1rem", marginTop: "1.5rem" }}>
                <div style={{ padding: "1rem", backgroundColor: "var(--bg-surface-subtle)", borderRadius: "var(--radius-sm)" }}>
                  <Badge variant="emerald" size="sm" style={{ marginBottom: "0.5rem" }}>Scope A: Educational Stream</Badge>
                  <h4 style={{ fontSize: "1rem", marginBottom: "0.25rem" }}>Pedagogical Demonstration</h4>
                  <p style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
                    Permits streaming timestamped excerpts to verified learners with full artisan attribution.
                  </p>
                </div>

                <div style={{ padding: "1rem", backgroundColor: "var(--bg-surface-subtle)", borderRadius: "var(--radius-sm)" }}>
                  <Badge variant="ochre" size="sm" style={{ marginBottom: "0.5rem" }}>Scope B: AI Candidate Mining</Badge>
                  <h4 style={{ fontSize: "1rem", marginBottom: "0.25rem" }}>Tacit Claim Extraction</h4>
                  <p style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
                    Authorizes Celery background workers to generate draft propositions for the artisan&apos;s personal review queue only.
                  </p>
                </div>

                <div style={{ padding: "1rem", backgroundColor: "var(--bg-surface-subtle)", borderRadius: "var(--radius-sm)" }}>
                  <Badge variant="crimson" size="sm" style={{ marginBottom: "0.5rem" }}>Scope C: Sacred / Restricted</Badge>
                  <h4 style={{ fontSize: "1rem", marginBottom: "0.25rem" }}>Workshop Confidentiality</h4>
                  <p style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
                    Strictly isolates proprietary formulations or ritual techniques from all public search and model indexing.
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
