"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { sessionManager, SessionState } from "../../lib/auth";
import { Alert, Badge, Button, Card, CardContent } from "../../components/ui";
import { GoogleSignInButton } from "../../components/auth/GoogleSignInButton";

export interface ArtisanPortalPageProps {
  params?: Record<string, string | string[] | undefined>;
  searchParams?: { [key: string]: string | string[] | undefined };
}

export default function ArtisanPortalPage() {
  let router: ReturnType<typeof useRouter> | null = null;
  try {
    // eslint-disable-next-line react-hooks/rules-of-hooks
    router = useRouter();
  } catch {
    router = null;
  }

  const navigateTo = (path: string) => {
    if (router) {
      try {
        router.push(path);
        return;
      } catch {
        // Fallback
      }
    }
    if (typeof window !== "undefined") {
      window.location.href = path;
    }
  };

  const [session, setSession] = useState<SessionState>(sessionManager.getSession());
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    const unsubscribe = sessionManager.subscribe((newSession) => {
      setSession(newSession);
    });
    return () => {
      unsubscribe();
    };
  }, []);

  return (
    <div className="app-container" style={{ padding: "3.5rem 1.5rem 4.5rem 1.5rem", maxWidth: "960px" }}>
      {/* Header */}
      <div style={{ marginBottom: "2.5rem" }}>
        <div style={{ display: "inline-flex", gap: "0.5rem", marginBottom: "0.75rem", flexWrap: "wrap" }}>
          <Badge variant="terracotta">Artisan & Contributor Portal</Badge>
          <Badge variant="forest">கைவினை பட்டறை</Badge>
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
          Sign In to Contribute & Govern
        </h1>
        <p style={{ color: "var(--text-secondary)", fontSize: "1.05rem", maxWidth: "780px", lineHeight: 1.65 }}>
          Kaivinai is open for everyone to explore. Sign in with your Google account to contribute firsthand workshop
          recordings, document living craft techniques, and establish digital consent deeds.
        </p>
      </div>

      {/* Already Authenticated Banner */}
      {session.isAuthenticated && session.user ? (
        <Card
          style={{
            marginBottom: "2.5rem",
            backgroundColor: "var(--bg-parchment)",
            border: "1px solid var(--border-subtle)",
          }}
        >
          <CardContent
            style={{
              padding: "1.75rem",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: "1.25rem",
            }}
          >
            <div style={{ display: "flex", gap: "1.25rem", alignItems: "center" }}>
              <div
                style={{
                  width: "52px",
                  height: "52px",
                  borderRadius: "var(--radius-sm)",
                  backgroundColor: "var(--color-forest-light)",
                  color: "var(--color-forest)",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: "1.6rem",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                🧑‍🎨
              </div>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", flexWrap: "wrap" }}>
                  <strong style={{ fontSize: "1.15rem", color: "var(--text-primary)" }}>
                    {session.user.username}
                  </strong>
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
                <span style={{ fontSize: "0.85rem", color: "var(--text-muted)", marginTop: "0.25rem", display: "block" }}>
                  Email: <code>{session.user.email}</code> • ID: <code>{session.user.id}</code>
                </span>
                {session.user.role === "LEARNER" ? (
                  <p style={{ fontSize: "0.85rem", color: "var(--color-ochre)", margin: "0.4rem 0 0 0", fontWeight: 500 }}>
                    Signed in as Learner. Uploading workshop recordings, authoring lessons, and reviewing claims require an Artisan or Curator role assigned during onboarding.
                  </p>
                ) : (
                  <p style={{ fontSize: "0.85rem", color: "var(--color-forest)", margin: "0.4rem 0 0 0", fontWeight: 500 }}>
                    ✓ You are signed in and authorized to upload recordings and document craft traditions.
                  </p>
                )}
              </div>
            </div>

            <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
              <Button variant="primary" onClick={() => navigateTo("/studio")}>
                Enter Artisan Studio →
              </Button>
              <Button variant="outline" onClick={() => void sessionManager.logout()}>
                Sign Out
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : (
        /* Sign-In Card: Google Sign-In is the ONLY login method */
        <Card
          style={{
            marginBottom: "3rem",
            border: "1px solid var(--border-strong)",
            backgroundColor: "var(--bg-surface)",
            boxShadow: "0 4px 20px rgba(0,0,0,0.04)",
          }}
        >
          <CardContent style={{ padding: "2.5rem 2rem", textAlign: "center" }}>
            <div style={{ maxWidth: "520px", margin: "0 auto" }}>
              <div
                style={{
                  width: "56px",
                  height: "56px",
                  borderRadius: "50%",
                  backgroundColor: "var(--bg-parchment)",
                  border: "1px solid var(--border-subtle)",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  margin: "0 auto 1.25rem auto",
                  fontSize: "1.75rem",
                }}
              >
                🔐
              </div>

              <h2
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "1.65rem",
                  color: "var(--text-primary)",
                  marginBottom: "0.75rem",
                }}
              >
                Authenticate with Google
              </h2>

              <p
                style={{
                  color: "var(--text-secondary)",
                  fontSize: "0.95rem",
                  lineHeight: 1.65,
                  marginBottom: "2rem",
                }}
              >
                Sign in with your Google account to access your Kaivinai profile. New accounts default to Learner access;
                Artisan and Curator privileges for uploading media and reviewing techniques are granted during workshop onboarding.
              </p>

              {authError && (
                <Alert variant="error" title="Sign-In Notice" style={{ marginBottom: "1.5rem", textAlign: "left" }}>
                  {authError}
                </Alert>
              )}

              <div style={{ display: "flex", justifyContent: "center", marginBottom: "1.5rem" }}>
                <GoogleSignInButton
                  size="large"
                  onError={(err) => setAuthError(err)}
                />
              </div>

              <p style={{ fontSize: "0.8rem", color: "var(--text-muted)", lineHeight: 1.5 }}>
                By signing in, you agree to Kaivinai&apos;s cultural heritage archiving standards and digital consent principles.
              </p>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Public Access Informational Panel */}
      <Card style={{ border: "1px solid var(--border-subtle)", backgroundColor: "var(--bg-canvas)" }}>
        <CardContent style={{ padding: "1.75rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1rem" }}>
            <div>
              <span
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "1.15rem",
                  fontWeight: 600,
                  color: "var(--text-primary)",
                  display: "block",
                  marginBottom: "0.35rem",
                }}
              >
                Looking to Explore Without Logging In?
              </span>
              <p style={{ color: "var(--text-secondary)", fontSize: "0.9rem", margin: 0, lineHeight: 1.5 }}>
                The entire Kaivinai archive—including high-resolution demonstrations, multilingual transcripts,
                3D artifacts, and AI Q&amp;A—is completely open and publicly accessible without an account.
              </p>
            </div>

            <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
              <Link href="/explore" style={{ textDecoration: "none" }}>
                <Button variant="secondary" size="sm">
                  Browse Craft Traditions →
                </Button>
              </Link>
              <Link href="/player" style={{ textDecoration: "none" }}>
                <Button variant="outline" size="sm">
                  Watch Demonstrations →
                </Button>
              </Link>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
