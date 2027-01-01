"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { sessionManager, SessionState } from "../../lib/auth";
// Authentic gateway authentication: apiClient.auth.login or Google OAuth
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "../../components/ui";
import { MediaUploader } from "../../components/studio/MediaUploader";
import { CandidateReviewQueue } from "../../components/studio/CandidateReviewQueue";
import { ArtisanLessonManager } from "../../components/studio/ArtisanLessonManager";
import { ConsentDeedManager } from "../../components/studio/ConsentDeedManager";
import { GoogleSignInButton } from "../../components/auth/GoogleSignInButton";

export default function StudioPage() {
  const [session, setSession] = useState<SessionState>(sessionManager.getSession());
  const [activeTab, setActiveTab] = useState<"upload" | "lessons" | "review" | "consent">("upload");
  const [authError, setAuthError] = useState<string | null>(null);
  const [selectedConsentDeedId, setSelectedConsentDeedId] = useState<string>("");
  const [selectedArtisanId, setSelectedArtisanId] = useState<string>("");

  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      const tabParam = params.get("tab");
      if (tabParam === "lessons" || tabParam === "review" || tabParam === "consent" || tabParam === "upload") {
        setActiveTab(tabParam);
      } else {
        setActiveTab("lessons");
      }
    }
  }, []);

  useEffect(() => {
    const unsubscribe = sessionManager.subscribe((newSession) => {
      setSession(newSession);
    });
    return () => {
      unsubscribe();
    };
  }, []);

  const isAuthorizedContributor =
    session.isAuthenticated &&
    (session.user?.role === "ARTISAN" || session.user?.role === "CURATOR" || session.user?.role === "ADMIN");
  const isAuthorizedReviewer = isAuthorizedContributor;
  const isLearnerSession = session.isAuthenticated && session.user?.role === "LEARNER";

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
          Preserve your workshop&apos;s living lineage, upload master craft recordings, establish your digital consent deeds,
          and govern how your knowledge is shared with learners.
        </p>
      </div>

      {/* Session State Banner */}
      <Card style={{ marginBottom: "2.5rem", backgroundColor: "var(--bg-parchment)", border: "1px solid var(--border-subtle)" }}>
        <CardContent style={{ padding: "1.75rem", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1.25rem" }}>
          <div style={{ display: "flex", gap: "1.25rem", alignItems: "center" }}>
            <div
              style={{
                width: "52px",
                height: "52px",
                borderRadius: "var(--radius-sm)",
                backgroundColor: session.isAuthenticated ? "var(--color-forest-light)" : "var(--bg-canvas)",
                color: session.isAuthenticated ? "var(--color-forest)" : "var(--text-muted)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: "1.6rem",
                border: "1px solid var(--border-subtle)",
              }}
            >
              {session.isAuthenticated ? "🧑‍🎨" : "🔒"}
            </div>

            <div>
              {session.isAuthenticated && session.user ? (
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", flexWrap: "wrap" }}>
                    <strong style={{ fontSize: "1.15rem", color: "var(--text-primary)" }}>{session.user.username}</strong>
                    <Badge
                      variant={
                        session.user.role === "ARTISAN"
                          ? "forest"
                          : session.user.role === "CURATOR" || session.user.role === "ADMIN"
                          ? "terracotta"
                          : "default"
                      }
                      size="sm"
                    >
                      {session.user.role === "ARTISAN"
                        ? "Artisan Contributor"
                        : session.user.role === "CURATOR"
                        ? "Heritage Curator"
                        : session.user.role === "ADMIN"
                        ? "Administrator"
                        : session.user.role === "LEARNER"
                        ? "Learner Account"
                        : session.user.role}
                    </Badge>
                  </div>
                  <span style={{ fontSize: "0.825rem", color: "var(--text-muted)", marginTop: "0.2rem", display: "block" }}>
                    Email: <code>{session.user.email}</code> • ID: <code>{session.user.id}</code> • Status:{" "}
                    {isAuthorizedContributor ? "Active Contributor" : "Read-Only Learner (Artisan Role Required to Upload)"}
                  </span>
                </div>
              ) : (
                <div>
                  <strong style={{ fontSize: "1.1rem", color: "var(--text-primary)" }}>Guest Mode (Authentication Required)</strong>
                  <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", margin: "0.2rem 0 0 0" }}>
                    Sign in with your Google account below to upload workshop recordings.
                  </p>
                </div>
              )}
            </div>
          </div>

          <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap" }}>
            {!session.isAuthenticated ? (
              <Link href="/artisan" style={{ textDecoration: "none" }}>
                <Button variant="secondary" size="sm">
                  Artisan Portal →
                </Button>
              </Link>
            ) : (
              <Button variant="outline" size="sm" onClick={() => void sessionManager.logout()}>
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
                  Sign in with Google to access your account. New accounts start as Learner; Artisan or Curator privileges are assigned during workshop onboarding for uploads and review.
                </p>
              </div>
            </div>
          </CardHeader>
          <CardContent style={{ textAlign: "center", padding: "1.5rem" }}>
            {authError && (
              <p style={{ color: "var(--color-crimson, #c00)", fontSize: "0.875rem", marginBottom: "1rem" }}>
                {authError}
              </p>
            )}
            <div style={{ display: "flex", justifyContent: "center" }}>
              <GoogleSignInButton size="large" onError={(err) => setAuthError(err)} />
            </div>
          </CardContent>
        </Card>
      )}

      {/* Clear Workflow Guidance Bar */}
      <div
        style={{
          display: "flex",
          gap: "0.65rem",
          alignItems: "center",
          flexWrap: "wrap",
          marginBottom: "1.25rem",
          padding: "0.75rem 1rem",
          borderRadius: "var(--radius-sm)",
          backgroundColor: "var(--bg-parchment)",
          border: "1px solid var(--border-subtle)",
          fontSize: "0.85rem",
          color: "var(--text-secondary)",
        }}
      >
        <strong style={{ color: "var(--text-primary)" }}>Recommended flow:</strong>
        <button
          type="button"
          onClick={() => setActiveTab("consent")}
          style={{ background: "none", border: "none", padding: 0, cursor: "pointer", color: "var(--color-terracotta)", fontWeight: 600, font: "inherit" }}
        >
          1. Register Consent Deed
        </button>
        <span>→</span>
        <button
          type="button"
          onClick={() => setActiveTab("upload")}
          style={{ background: "none", border: "none", padding: 0, cursor: "pointer", color: "var(--color-terracotta)", fontWeight: 600, font: "inherit" }}
        >
          2. Upload Recording
        </button>
        <span>→</span>
        <button
          type="button"
          onClick={() => setActiveTab("review")}
          style={{ background: "none", border: "none", padding: 0, cursor: "pointer", color: "var(--color-terracotta)", fontWeight: 600, font: "inherit" }}
        >
          3. Review &amp; Approve Techniques
        </button>
      </div>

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
          onClick={() => setActiveTab("lessons")}
          className={`editorial-tab-btn ${activeTab === "lessons" ? "active" : ""}`}
          aria-selected={activeTab === "lessons"}
          role="tab"
        >
          2. Craft Lessons &amp; Manuals
        </button>

        <button
          onClick={() => setActiveTab("review")}
          className={`editorial-tab-btn ${activeTab === "review" ? "active" : ""}`}
          aria-selected={activeTab === "review"}
          role="tab"
        >
          3. Review Extracted Techniques
        </button>

        <button
          onClick={() => setActiveTab("consent")}
          className={`editorial-tab-btn ${activeTab === "consent" ? "active" : ""}`}
          aria-selected={activeTab === "consent"}
          role="tab"
        >
          4. Consent &amp; Rights Framework
        </button>
      </div>

      {/* Tab 1: Upload Media */}
      {activeTab === "upload" && (
        isAuthorizedContributor ? (
          <div style={{ display: "grid", gap: "1rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem", padding: "0.85rem 1.1rem", borderRadius: "var(--radius-sm)", backgroundColor: "var(--bg-parchment)", border: "1px solid var(--border-subtle)", fontSize: "0.875rem" }}>
              <span>
                {selectedConsentDeedId
                  ? <>Active Consent Deed selected: <code>{selectedConsentDeedId}</code></>
                  : <>No Consent Deed selected yet. Register or pick an explicit Consent Deed before uploading.</>}
              </span>
              <Button variant="outline" size="sm" onClick={() => setActiveTab("consent")}>
                {selectedConsentDeedId ? "Manage Consent Deeds" : "Create Consent Deed →"}
              </Button>
            </div>
            <MediaUploader
              currentArtisanId={selectedArtisanId || session.user?.id}
              selectedConsentDeedId={selectedConsentDeedId}
            />
          </div>
        ) : isLearnerSession ? (
          <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)", padding: "2.5rem 2rem", textAlign: "center" }}>
            <div style={{ maxWidth: "560px", margin: "0 auto" }}>
              <Badge variant="ochre" style={{ marginBottom: "1rem" }}>Artisan or Curator Role Required</Badge>
              <h3 style={{ fontFamily: "var(--font-serif)", fontSize: "1.5rem", marginBottom: "0.75rem", color: "var(--text-primary)" }}>
                Contributor Access Required to Upload Recordings
              </h3>
              <p style={{ color: "var(--text-secondary)", fontSize: "0.95rem", lineHeight: 1.6, marginBottom: "1.75rem" }}>
                Your account (<code>{session.user?.email}</code>) is currently signed in with the <strong>LEARNER</strong> role.
                To safeguard cultural heritage provenance, new Google accounts default to Learner access.
                Direct workshop recording uploads require an <strong>Artisan</strong> or <strong>Curator</strong> role assigned during onboarding.
              </p>
              <div style={{ display: "flex", gap: "0.75rem", justifyContent: "center", flexWrap: "wrap" }}>
                <Link href="/explore" style={{ textDecoration: "none" }}>
                  <Button variant="primary" size="sm">Explore Public Archive</Button>
                </Link>
                <Link href="/lessons" style={{ textDecoration: "none" }}>
                  <Button variant="outline" size="sm">Browse Craft Lessons</Button>
                </Link>
                <Link href="/qa" style={{ textDecoration: "none" }}>
                  <Button variant="outline" size="sm">Ask Q&amp;A</Button>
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
                Sign in with your Google account to access Artisan Studio. Direct intake of primary craft recordings
                requires an approved Artisan or Curator role and a valid workshop Consent Deed.
              </p>
              <div style={{ display: "flex", justifyContent: "center", marginBottom: "1.25rem" }}>
                <GoogleSignInButton size="large" />
              </div>
              <div>
                <Link href="/explore" style={{ textDecoration: "none" }}>
                  <Button variant="outline" size="sm">Explore Public Archive Without Login</Button>
                </Link>
              </div>
            </div>
          </Card>
        )
      )}

      {/* Tab 2: Craft Lessons & Manuals */}
      {activeTab === "lessons" && (
        isAuthorizedContributor ? (
          <ArtisanLessonManager currentArtisanId={session.user?.id} />
        ) : isLearnerSession ? (
          <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)", padding: "2.5rem 2rem", textAlign: "center" }}>
            <div style={{ maxWidth: "560px", margin: "0 auto" }}>
              <Badge variant="ochre" style={{ marginBottom: "1rem" }}>Artisan or Curator Role Required</Badge>
              <h3 style={{ fontFamily: "var(--font-serif)", fontSize: "1.5rem", marginBottom: "0.75rem", color: "var(--text-primary)" }}>
                Artisan Role Required to Author Lessons
              </h3>
              <p style={{ color: "var(--text-secondary)", fontSize: "0.95rem", lineHeight: 1.6, marginBottom: "1.75rem" }}>
                Your account (<code>{session.user?.email}</code>) is currently signed in as a <strong>LEARNER</strong>.
                Creating craft lessons, uploading instructional PDF manuals, and publishing lessons require an <strong>Artisan</strong> or <strong>Curator</strong> role.
                You can browse all published lessons and study with the AI tutor right away.
              </p>
              <div style={{ display: "flex", gap: "0.75rem", justifyContent: "center", flexWrap: "wrap" }}>
                <Link href="/lessons" style={{ textDecoration: "none" }}>
                  <Button variant="primary" size="sm">Browse Craft Lessons</Button>
                </Link>
                <Link href="/explore" style={{ textDecoration: "none" }}>
                  <Button variant="outline" size="sm">Explore Public Archive</Button>
                </Link>
              </div>
            </div>
          </Card>
        ) : (
          <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)", padding: "2.5rem 2rem", textAlign: "center" }}>
            <div style={{ maxWidth: "560px", margin: "0 auto" }}>
              <Badge variant="terracotta" style={{ marginBottom: "1rem" }}>Authentication Required</Badge>
              <h3 style={{ fontFamily: "var(--font-serif)", fontSize: "1.5rem", marginBottom: "0.75rem", color: "var(--text-primary)" }}>
                Sign In to Manage Lessons &amp; Manuals
              </h3>
              <p style={{ color: "var(--text-secondary)", fontSize: "0.95rem", lineHeight: 1.6, marginBottom: "1.75rem" }}>
                Craft lesson authoring, manual uploads, and publishing are available to authenticated Artisans and Curators.
                Sign in with your Google account to access your lesson studio.
              </p>
              <div style={{ display: "flex", justifyContent: "center", marginBottom: "1.25rem" }}>
                <GoogleSignInButton size="large" />
              </div>
              <div>
                <Link href="/lessons" style={{ textDecoration: "none" }}>
                  <Button variant="outline" size="sm">Browse Public Lessons Without Login</Button>
                </Link>
              </div>
            </div>
          </Card>
        )
      )}

      {/* Tab 3: Candidate Review */}
      {activeTab === "review" && (
        isAuthorizedReviewer ? (
          <CandidateReviewQueue />
        ) : (
          <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)", padding: "2.5rem 2rem", textAlign: "center" }}>
            <div style={{ maxWidth: "560px", margin: "0 auto" }}>
              <Badge variant="terracotta" style={{ marginBottom: "1rem" }}>Curatorial Governance</Badge>
              <h3 style={{ fontFamily: "var(--font-serif)", fontSize: "1.5rem", marginBottom: "0.75rem", color: "var(--text-primary)" }}>
                Technique Review & Canonical Verification
              </h3>
              <p style={{ color: "var(--text-secondary)", fontSize: "0.95rem", lineHeight: 1.6, marginBottom: "1.75rem" }}>
                Reviewing, approving, or correcting extracted canonical knowledge claims is reserved for recognized Master Artisans and Heritage Curators to preserve epistemic rigor.
                {isLearnerSession && (
                  <> Your current account role is <strong>LEARNER</strong>.</>
                )}
              </p>
              <div style={{ display: "flex", gap: "1rem", justifyContent: "center", flexWrap: "wrap" }}>
                <Link href="/explore" style={{ textDecoration: "none" }}>
                  <Button variant="primary">Browse Verified Crafts</Button>
                </Link>
              </div>
            </div>
          </Card>
        )
      )}

      {/* Tab 4: Consent & Rights Framework */}
      {activeTab === "consent" && (
        <div style={{ display: "grid", gridTemplateColumns: "1fr", gap: "1.75rem" }}>
          {isAuthorizedContributor && (
            <ConsentDeedManager
              userRole={session.user?.role}
              selectedDeedId={selectedConsentDeedId}
              onSelectDeed={(deedId, artisanId) => {
                setSelectedConsentDeedId(deedId);
                if (artisanId) setSelectedArtisanId(artisanId);
              }}
              onUseDeedInUploader={(deedId, artisanId) => {
                setSelectedConsentDeedId(deedId);
                if (artisanId) setSelectedArtisanId(artisanId);
                setActiveTab("upload");
              }}
            />
          )}
          <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)" }}>
            <CardHeader>
              <CardTitle style={{ fontFamily: "var(--font-serif)", fontSize: "1.5rem" }}>
                Artisan Consent & Governance Framework
              </CardTitle>
            </CardHeader>
            <CardContent style={{ fontSize: "0.95rem", lineHeight: 1.65, color: "var(--text-secondary)" }}>
              <p style={{ marginBottom: "1.25rem" }}>
                In Kaivinai, contributor and artisan consent is granular, explicit, and sovereign.
                Contributing craft recordings does not surrender your intellectual authority or give away unrestricted rights.
                You decide exactly how your recordings and techniques may be used.
              </p>

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "1.5rem", marginTop: "1.75rem" }}>
                <div style={{ padding: "1.5rem", backgroundColor: "var(--bg-parchment)", borderRadius: "var(--radius-sm)", border: "1px solid var(--border-subtle)" }}>
                  <Badge variant="forest" size="sm" style={{ marginBottom: "0.6rem" }}>Scope A: Educational Sharing</Badge>
                  <h4 style={{ fontSize: "1.1rem", marginBottom: "0.4rem", color: "var(--text-primary)" }}>Pedagogical Demonstration</h4>
                  <p style={{ fontSize: "0.875rem", color: "var(--text-secondary)", margin: 0, lineHeight: 1.55 }}>
                    Permits streaming timestamped excerpts to public learners with full attribution.
                  </p>
                </div>

                <div style={{ padding: "1.5rem", backgroundColor: "var(--bg-parchment)", borderRadius: "var(--radius-sm)", border: "1px solid var(--border-subtle)" }}>
                  <Badge variant="ochre" size="sm" style={{ marginBottom: "0.6rem" }}>Scope B: Technique Assistance</Badge>
                  <h4 style={{ fontSize: "1.1rem", marginBottom: "0.4rem", color: "var(--text-primary)" }}>Draft Technique Documentation</h4>
                  <p style={{ fontSize: "0.875rem", color: "var(--text-secondary)", margin: 0, lineHeight: 1.55 }}>
                    Authorizes AI signal decomposition to draft descriptions for review.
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
