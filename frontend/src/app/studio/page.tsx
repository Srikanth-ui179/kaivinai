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
        setAuthError("Sign-in failed. Please verify your credentials.");
      }
    } finally {
      setIsLoggingIn(false);
    }
  };

  return (
    <div className="app-container" style={{ padding: "3rem 1.5rem 6rem 1.5rem" }}>
      {/* Studio Header */}
      <div style={{ marginBottom: "2.5rem" }}>
        <div style={{ display: "inline-flex", gap: "0.5rem", marginBottom: "0.75rem" }}>
          <Badge variant="terracotta">Artisan Authority</Badge>
          <Badge variant="ochre">Heritage Governance</Badge>
        </div>
        <h1
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: "2.5rem",
            fontWeight: 600,
            marginBottom: "0.75rem",
            color: "var(--text-primary)",
          }}
        >
          Artisan Studio
        </h1>
        <p style={{ color: "var(--text-secondary)", fontSize: "1.1rem", maxWidth: "780px", lineHeight: 1.6 }}>
          Preserve your workshop&apos;s living lineage, upload master craft recordings, establish your consent deeds,
          and govern how your knowledge is shared with learners.
        </p>
      </div>

      {/* Session State Banner */}
      <Card style={{ marginBottom: "2.5rem", backgroundColor: "var(--bg-surface)" }}>
        <CardContent style={{ padding: "1.5rem", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1rem" }}>
          <div style={{ display: "flex", gap: "1.25rem", alignItems: "center" }}>
            <div
              style={{
                width: "48px",
                height: "48px",
                borderRadius: "var(--radius-sm)",
                backgroundColor: session.isAuthenticated && session.user?.role === "ARTISAN" ? "var(--color-emerald-light)" : "var(--bg-canvas)",
                color: session.isAuthenticated && session.user?.role === "ARTISAN" ? "var(--color-emerald-grounded)" : "var(--text-muted)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: "1.5rem",
                border: "1px solid var(--border-subtle)",
              }}
            >
              {session.isAuthenticated ? "🧑‍🎨" : "👤"}
            </div>

            <div>
              {session.isAuthenticated && session.user ? (
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                    <strong style={{ fontSize: "1.1rem" }}>{session.user.username}</strong>
                    <Badge variant={session.user.role === "ARTISAN" ? "emerald" : "terracotta"} size="sm">
                      {session.user.role === "ARTISAN" ? "Master Artisan" : session.user.role}
                    </Badge>
                  </div>
                  <span style={{ fontSize: "0.825rem", color: "var(--text-muted)" }}>
                    Account ID: <code>{session.user.id}</code> • Status: Active Contributor
                  </span>
                </div>
              ) : (
                <div>
                  <strong style={{ fontSize: "1.1rem" }}>Guest Mode (Sign-in Required for Uploads)</strong>
                  <p style={{ fontSize: "0.85rem", color: "var(--text-muted)", margin: "0.2rem 0 0 0" }}>
                    Sign in with your artisan credentials to upload recordings or review craft records.
                  </p>
                </div>
              )}
            </div>
          </div>

          <div>
            {session.isAuthenticated && (
              <Button variant="outline" size="sm" onClick={() => sessionManager.clearSession()}>
                Sign Out
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Unauthenticated Login Card if needed */}
      {!session.isAuthenticated && (
        <Card style={{ marginBottom: "2.5rem", border: "1px dashed var(--border-strong)" }}>
          <CardHeader>
            <CardTitle style={{ fontSize: "1.2rem", fontFamily: "var(--font-serif)" }}>
              Artisan Sign-In
            </CardTitle>
          </CardHeader>
          <CardContent>
            {authError && (
              <Alert variant="error" title="Sign-In Error" style={{ marginBottom: "1.25rem" }}>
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
                {isLoggingIn ? "Signing in..." : "Sign In to Studio"}
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      {/* Tabs Switcher */}
      <div
        style={{
          display: "flex",
          gap: "1.5rem",
          borderBottom: "1px solid var(--border-subtle)",
          marginBottom: "2rem",
        }}
      >
        <button
          onClick={() => setActiveTab("upload")}
          style={{
            background: "none",
            border: "none",
            padding: "0.75rem 0.25rem",
            fontSize: "1rem",
            fontWeight: activeTab === "upload" ? 600 : 500,
            cursor: "pointer",
            color: activeTab === "upload" ? "var(--color-terracotta)" : "var(--text-secondary)",
            borderBottom: activeTab === "upload" ? "2px solid var(--color-terracotta)" : "2px solid transparent",
            fontFamily: "inherit",
          }}
          aria-selected={activeTab === "upload"}
          role="tab"
        >
          1. Upload Workshop Recording
        </button>

        <button
          onClick={() => setActiveTab("review")}
          style={{
            background: "none",
            border: "none",
            padding: "0.75rem 0.25rem",
            fontSize: "1rem",
            fontWeight: activeTab === "review" ? 600 : 500,
            cursor: "pointer",
            color: activeTab === "review" ? "var(--color-terracotta)" : "var(--text-secondary)",
            borderBottom: activeTab === "review" ? "2px solid var(--color-terracotta)" : "2px solid transparent",
            fontFamily: "inherit",
          }}
          aria-selected={activeTab === "review"}
          role="tab"
        >
          2. Review Extracted Techniques
        </button>

        <button
          onClick={() => setActiveTab("consent")}
          style={{
            background: "none",
            border: "none",
            padding: "0.75rem 0.25rem",
            fontSize: "1rem",
            fontWeight: activeTab === "consent" ? 600 : 500,
            cursor: "pointer",
            color: activeTab === "consent" ? "var(--color-terracotta)" : "var(--text-secondary)",
            borderBottom: activeTab === "consent" ? "2px solid var(--color-terracotta)" : "2px solid transparent",
            fontFamily: "inherit",
          }}
          aria-selected={activeTab === "consent"}
          role="tab"
        >
          3. Consent & Rights Framework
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
              <CardTitle style={{ fontFamily: "var(--font-serif)", fontSize: "1.45rem" }}>
                Artisan Consent & Governance Framework
              </CardTitle>
            </CardHeader>
            <CardContent style={{ fontSize: "0.95rem", lineHeight: 1.65, color: "var(--text-secondary)" }}>
              <p style={{ marginBottom: "1rem" }}>
                In Kaivinai, artisan consent is granular, explicit, and revocable.
                Contributing craft recordings does not surrender your intellectual authority or give away unrestricted rights.
                You decide exactly how your recordings and techniques may be used.
              </p>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "1.25rem", marginTop: "1.5rem" }}>
                <div style={{ padding: "1.25rem", backgroundColor: "var(--bg-canvas)", borderRadius: "var(--radius-sm)", border: "1px solid var(--border-subtle)" }}>
                  <Badge variant="emerald" size="sm" style={{ marginBottom: "0.5rem" }}>Scope A: Educational Sharing</Badge>
                  <h4 style={{ fontSize: "1.05rem", marginBottom: "0.35rem", color: "var(--text-primary)" }}>Pedagogical Demonstration</h4>
                  <p style={{ fontSize: "0.85rem", color: "var(--text-muted)", margin: 0 }}>
                    Permits streaming timestamped excerpts to verified learners with full artisan attribution.
                  </p>
                </div>

                <div style={{ padding: "1.25rem", backgroundColor: "var(--bg-canvas)", borderRadius: "var(--radius-sm)", border: "1px solid var(--border-subtle)" }}>
                  <Badge variant="ochre" size="sm" style={{ marginBottom: "0.5rem" }}>Scope B: Technique Assistance</Badge>
                  <h4 style={{ fontSize: "1.05rem", marginBottom: "0.35rem", color: "var(--text-primary)" }}>Draft Technique Documentation</h4>
                  <p style={{ fontSize: "0.85rem", color: "var(--text-muted)", margin: 0 }}>
                    Authorizes draft descriptions to be prepared for your personal review queue only.
                  </p>
                </div>

                <div style={{ padding: "1.25rem", backgroundColor: "var(--bg-canvas)", borderRadius: "var(--radius-sm)", border: "1px solid var(--border-subtle)" }}>
                  <Badge variant="crimson" size="sm" style={{ marginBottom: "0.5rem" }}>Scope C: Sacred & Restricted</Badge>
                  <h4 style={{ fontSize: "1.05rem", marginBottom: "0.35rem", color: "var(--text-primary)" }}>Workshop Confidentiality</h4>
                  <p style={{ fontSize: "0.85rem", color: "var(--text-muted)", margin: 0 }}>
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
