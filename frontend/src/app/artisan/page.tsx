"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { sessionManager, SessionState } from "../../lib/auth";
import { apiClient, KaivinaiAPIError } from "../../lib/api";
import { UserRole } from "../../lib/types";
import { Alert, Badge, Button, Card, CardContent, CardHeader, CardTitle, Input } from "../../components/ui";

export interface ArtisanPortalPageProps {
  params?: Record<string, string | string[] | undefined>;
  searchParams?: { tab?: string; [key: string]: string | string[] | undefined };
}

export default function ArtisanPortalPage({ searchParams }: ArtisanPortalPageProps) {
  const defaultTab = searchParams?.tab === "register" ? "register" : "signin";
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
  const [activeTab, setActiveTab] = useState<"signin" | "register">(defaultTab);

  // Sign In Form State
  const [loginIdentifier, setLoginIdentifier] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [loginError, setLoginError] = useState<string | null>(null);
  const [isLoggingIn, setIsLoggingIn] = useState(false);

  // Registration Form State
  const [regUsername, setRegUsername] = useState("");
  const [regEmail, setRegEmail] = useState("");
  const [regPassword, setRegPassword] = useState("");
  const [regConfirmPassword, setRegConfirmPassword] = useState("");
  const [regConsentAgreed, setRegConsentAgreed] = useState(false);
  const [regError, setRegError] = useState<string | null>(null);
  const [regSuccess, setRegSuccess] = useState<string | null>(null);
  const [isRegistering, setIsRegistering] = useState(false);

  useEffect(() => {
    const unsubscribe = sessionManager.subscribe((newSession) => {
      setSession(newSession);
    });
    return () => {
      unsubscribe();
    };
  }, []);

  const handleSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError(null);

    const trimmedIdentifier = loginIdentifier.trim();
    if (!trimmedIdentifier) {
      setLoginError("Please enter your registered username or email address.");
      return;
    }
    if (!loginPassword) {
      setLoginError("Please enter your account password.");
      return;
    }

    setIsLoggingIn(true);
    try {
      const tokenRes = await apiClient.auth.login({
        username_or_email: trimmedIdentifier,
        password: loginPassword,
      });

      const userProfile = await apiClient.auth.getMe({
        token: tokenRes.access_token,
      });

      sessionManager.setSession(tokenRes, userProfile);

      // If user has artisan/curator privileges, route directly to Studio
      if (userProfile.role === "ARTISAN" || userProfile.role === "CURATOR" || userProfile.role === "ADMIN") {
        navigateTo("/studio");
      }
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        if (err.status === 401 || err.status === 403) {
          setLoginError("Invalid username, email, or password. Please verify your artisan credentials.");
        } else if (err.code === "NETWORK_ERROR") {
          setLoginError("Archive gateway is currently unreachable. Please ensure the backend service is running.");
        } else {
          setLoginError(err.message || "Sign-in failed. Please try again.");
        }
      } else if (err instanceof Error) {
        setLoginError(err.message);
      } else {
        setLoginError("An unexpected error occurred during sign-in. Please try again.");
      }
    } finally {
      setIsLoggingIn(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setRegError(null);
    setRegSuccess(null);

    const trimmedUsername = regUsername.trim();
    const trimmedEmail = regEmail.trim();

    if (trimmedUsername.length < 3) {
      setRegError("Username must be at least 3 characters in length.");
      return;
    }
    if (trimmedUsername.length > 50) {
      setRegError("Username must not exceed 50 characters.");
      return;
    }
    if (!/^[a-zA-Z0-9_.-]+$/.test(trimmedUsername)) {
      setRegError("Username may only contain letters, numbers, underscores, dots, or hyphens.");
      return;
    }
    if (!trimmedEmail || !trimmedEmail.includes("@") || !trimmedEmail.includes(".")) {
      setRegError("Please provide a valid email address.");
      return;
    }
    if (regPassword.length < 8) {
      setRegError("Password must be at least 8 characters long.");
      return;
    }
    if (regPassword !== regConfirmPassword) {
      setRegError("Passwords do not match. Please re-enter your password confirmation.");
      return;
    }
    if (!regConsentAgreed) {
      setRegError("Please review and accept the archive governance & onboarding principles to proceed.");
      return;
    }

    setIsRegistering(true);
    try {
      // 1. Register user (public registration always creates a verified base Learner account)
      await apiClient.auth.register({
        username: trimmedUsername,
        email: trimmedEmail,
        password: regPassword,
      });

      // 2. Automatically authenticate upon successful registration
      const tokenRes = await apiClient.auth.login({
        username_or_email: trimmedUsername,
        password: regPassword,
      });

      const userProfile = await apiClient.auth.getMe({
        token: tokenRes.access_token,
      });

      sessionManager.setSession(tokenRes, userProfile);
      setRegSuccess(
        "Account successfully created! Your learner profile is active. Please note that Master Artisan studio uploads and technique review authority require separate curator onboarding."
      );

      setTimeout(() => {
        if (userProfile.role === "ARTISAN" || userProfile.role === "CURATOR" || userProfile.role === "ADMIN") {
          navigateTo("/studio");
        } else {
          navigateTo("/explore");
        }
      }, 1500);
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        if (err.status === 409) {
          setRegError("A user with this username or email already exists. Please sign in or use different credentials.");
        } else if (err.code === "NETWORK_ERROR") {
          setRegError("Archive gateway is currently unreachable. Please check backend connection.");
        } else {
          setRegError(err.message || "Registration failed. Please verify your details.");
        }
      } else if (err instanceof Error) {
        setRegError(err.message);
      } else {
        setRegError("An unexpected error occurred during registration. Please try again.");
      }
    } finally {
      setIsRegistering(false);
    }
  };

  return (
    <div className="app-container" style={{ padding: "3.5rem 1.5rem 4.5rem 1.5rem", maxWidth: "1020px" }}>
      {/* Header */}
      <div style={{ marginBottom: "2.5rem" }}>
        <div style={{ display: "inline-flex", gap: "0.5rem", marginBottom: "0.75rem", flexWrap: "wrap" }}>
          <Badge variant="terracotta">Artisan Portal</Badge>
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
          Master Artisan & Workshop Gateway
        </h1>
        <p style={{ color: "var(--text-secondary)", fontSize: "1.05rem", maxWidth: "780px", lineHeight: 1.65 }}>
          Welcome to the dedicated portal for traditional craft practitioners, guild masters, and heritage curators.
          Sign in or register to contribute firsthand workshop recordings, exercise review authority, and establish explicit consent deeds.
        </p>
      </div>

      {/* Already Authenticated Banner */}
      {session.isAuthenticated && session.user && (
        <Card
          style={{
            marginBottom: "2.5rem",
            backgroundColor: session.user.role === "ARTISAN" || session.user.role === "CURATOR" ? "var(--bg-parchment)" : "var(--bg-surface)",
            border: "1px solid var(--border-subtle)",
          }}
        >
          <CardContent style={{ padding: "1.75rem", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1.25rem" }}>
            <div style={{ display: "flex", gap: "1.25rem", alignItems: "center" }}>
              <div
                style={{
                  width: "52px",
                  height: "52px",
                  borderRadius: "var(--radius-sm)",
                  backgroundColor: session.user.role === "ARTISAN" ? "var(--color-forest-light)" : "var(--bg-canvas)",
                  color: session.user.role === "ARTISAN" ? "var(--color-forest)" : "var(--text-muted)",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: "1.6rem",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                {session.user.role === "ARTISAN" ? "🧑‍🎨" : "👤"}
              </div>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", flexWrap: "wrap" }}>
                  <strong style={{ fontSize: "1.15rem", color: "var(--text-primary)" }}>{session.user.username}</strong>
                  <Badge variant={session.user.role === "ARTISAN" ? "forest" : session.user.role === "CURATOR" ? "terracotta" : "default"} size="sm">
                    {session.user.role === "ARTISAN" ? "Master Artisan" : session.user.role === "CURATOR" ? "Heritage Curator" : "Learner Account"}
                  </Badge>
                </div>
                <span style={{ fontSize: "0.85rem", color: "var(--text-muted)", marginTop: "0.25rem", display: "block" }}>
                  Email: <code>{session.user.email}</code> • ID: <code>{session.user.id}</code>
                </span>
                {session.user.role === "LEARNER" && (
                  <p style={{ fontSize: "0.85rem", color: "var(--color-terracotta)", margin: "0.4rem 0 0 0" }}>
                    Notice: You are currently signed in with a Learner profile. Workshop uploads and candidate review require an Artisan or Curator account.
                  </p>
                )}
              </div>
            </div>

            <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
              {(session.user.role === "ARTISAN" || session.user.role === "CURATOR" || session.user.role === "ADMIN") ? (
                <Link href="/studio" style={{ textDecoration: "none" }}>
                  <Button variant="primary">
                    Enter Artisan Studio →
                  </Button>
                </Link>
              ) : (
                <Link href="/explore" style={{ textDecoration: "none" }}>
                  <Button variant="secondary">
                    Browse Crafts (Learner Mode)
                  </Button>
                </Link>
              )}
              <Button variant="outline" onClick={() => sessionManager.clearSession()}>
                Sign Out
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Main Authentication Card */}
      <Card style={{ marginBottom: "3rem", border: "1px solid var(--border-strong)", backgroundColor: "var(--bg-surface)" }}>
        {/* Tab Switcher */}
        <div
          style={{
            display: "flex",
            borderBottom: "1px solid var(--border-subtle)",
            backgroundColor: "var(--bg-canvas)",
          }}
          role="tablist"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "signin"}
            onClick={() => setActiveTab("signin")}
            style={{
              flex: 1,
              padding: "1rem 1.5rem",
              background: "none",
              border: "none",
              borderBottom: activeTab === "signin" ? "2px solid var(--color-terracotta)" : "2px solid transparent",
              color: activeTab === "signin" ? "var(--color-terracotta)" : "var(--text-secondary)",
              fontWeight: activeTab === "signin" ? 600 : 500,
              fontSize: "1rem",
              fontFamily: "var(--font-serif)",
              cursor: "pointer",
              transition: "all 0.15s ease",
            }}
          >
            1. Sign In to Workshop
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "register"}
            onClick={() => setActiveTab("register")}
            style={{
              flex: 1,
              padding: "1rem 1.5rem",
              background: "none",
              border: "none",
              borderBottom: activeTab === "register" ? "2px solid var(--color-terracotta)" : "2px solid transparent",
              color: activeTab === "register" ? "var(--color-terracotta)" : "var(--text-secondary)",
              fontWeight: activeTab === "register" ? 600 : 500,
              fontSize: "1rem",
              fontFamily: "var(--font-serif)",
              cursor: "pointer",
              transition: "all 0.15s ease",
            }}
          >
            2. Register Account
          </button>
        </div>

        <CardContent style={{ padding: "2.25rem 2rem" }}>
          {/* TAB 1: SIGN IN */}
          {activeTab === "signin" && (
            <div>
              <div style={{ marginBottom: "1.75rem" }}>
                <h2 style={{ fontFamily: "var(--font-serif)", fontSize: "1.35rem", marginBottom: "0.35rem", color: "var(--text-primary)" }}>
                  Sign In with Workshop Credentials
                </h2>
                <p style={{ fontSize: "0.9rem", color: "var(--text-secondary)", margin: 0 }}>
                  Enter your registered username or email to access the recording intake, technique review queue, and consent governance.
                </p>
              </div>

              {loginError && (
                <Alert variant="error" title="Sign-In Error" style={{ marginBottom: "1.5rem" }}>
                  {loginError}
                </Alert>
              )}

              <form onSubmit={handleSignIn} style={{ display: "grid", gap: "1.35rem", maxWidth: "560px" }}>
                <div>
                  <Input
                    label="Username or Email Address"
                    id="artisan-login-username"
                    value={loginIdentifier}
                    onChange={(e) => setLoginIdentifier(e.target.value)}
                    placeholder="Enter your username or email"
                    required
                    autoComplete="username"
                  />
                </div>

                <div>
                  <Input
                    label="Password"
                    id="artisan-login-password"
                    type="password"
                    value={loginPassword}
                    onChange={(e) => setLoginPassword(e.target.value)}
                    placeholder="Enter your account password"
                    required
                    autoComplete="current-password"
                  />
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: "1rem", marginTop: "0.5rem" }}>
                  <Button
                    type="submit"
                    variant="primary"
                    disabled={isLoggingIn}
                    style={{ minWidth: "180px", height: "44px" }}
                  >
                    {isLoggingIn ? "Signing In..." : "Sign In to Workshop"}
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => setActiveTab("register")}
                    style={{ fontSize: "0.9rem" }}
                  >
                    Need an account? Register →
                  </Button>
                </div>
              </form>
            </div>
          )}

          {/* TAB 2: REGISTER */}
          {activeTab === "register" && (
            <div>
              <div style={{ marginBottom: "1.75rem" }}>
                <h2 style={{ fontFamily: "var(--font-serif)", fontSize: "1.35rem", marginBottom: "0.35rem", color: "var(--text-primary)" }}>
                  Register for Kaivinai Contributor Account
                </h2>
                <p style={{ fontSize: "0.9rem", color: "var(--text-secondary)", margin: 0 }}>
                  Create a verified user account. Public registration grants Learner access; contributing workshop footage and reviewing claims requires separate artisan verification and onboarding.
                </p>
              </div>

              {/* Artisan Onboarding Notice */}
              <div
                style={{
                  padding: "1rem 1.25rem",
                  borderRadius: "var(--radius-sm)",
                  backgroundColor: "var(--bg-canvas)",
                  border: "1px solid var(--border-subtle)",
                  marginBottom: "1.5rem",
                }}
              >
                <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", marginBottom: "0.4rem" }}>
                  <Badge variant="terracotta" size="sm">Artisan Onboarding Notice</Badge>
                  <span style={{ fontSize: "0.85rem", fontWeight: 600, color: "var(--text-primary)" }}>
                    Separate Verification Required for Studio Access
                  </span>
                </div>
                <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", margin: 0, lineHeight: 1.55 }}>
                  Public registration creates a verified <strong>Learner</strong> account. To protect traditional craftsmanship integrity, Master Artisan studio privileges (workshop demonstration uploads, claim review, and consent deed signing) require separate verification and lineage onboarding by a Heritage Curator.
                </p>
              </div>

              {regError && (
                <Alert variant="error" title="Registration Error" style={{ marginBottom: "1.5rem" }}>
                  {regError}
                </Alert>
              )}

              {regSuccess && (
                <Alert variant="success" title="Registration Successful" style={{ marginBottom: "1.5rem" }}>
                  {regSuccess}
                </Alert>
              )}

              <form onSubmit={handleRegister} style={{ display: "grid", gap: "1.35rem", maxWidth: "620px" }}>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "1.25rem" }}>
                  <Input
                    label="Username"
                    id="artisan-reg-username"
                    value={regUsername}
                    onChange={(e) => setRegUsername(e.target.value)}
                    placeholder="e.g. swamimalai_sthapati"
                    required
                    autoComplete="username"
                  />
                  <Input
                    label="Email Address"
                    id="artisan-reg-email"
                    type="email"
                    value={regEmail}
                    onChange={(e) => setRegEmail(e.target.value)}
                    placeholder="workshop@domain.com"
                    required
                    autoComplete="email"
                  />
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "1.25rem" }}>
                  <Input
                    label="Password (min 8 characters)"
                    id="artisan-reg-password"
                    type="password"
                    value={regPassword}
                    onChange={(e) => setRegPassword(e.target.value)}
                    placeholder="Create secure password"
                    required
                    autoComplete="new-password"
                  />
                  <Input
                    label="Confirm Password"
                    id="artisan-reg-confirm-password"
                    type="password"
                    value={regConfirmPassword}
                    onChange={(e) => setRegConfirmPassword(e.target.value)}
                    placeholder="Re-enter password"
                    required
                    autoComplete="new-password"
                  />
                </div>

                <div
                  style={{
                    padding: "1rem 1.25rem",
                    borderRadius: "var(--radius-sm)",
                    backgroundColor: "var(--bg-canvas)",
                    border: "1px solid var(--border-subtle)",
                    display: "flex",
                    gap: "0.75rem",
                    alignItems: "flex-start",
                  }}
                >
                  <input
                    type="checkbox"
                    id="artisan-reg-consent"
                    checked={regConsentAgreed}
                    onChange={(e) => setRegConsentAgreed(e.target.checked)}
                    style={{ marginTop: "0.25rem", cursor: "pointer" }}
                    required
                  />
                  <label
                    htmlFor="artisan-reg-consent"
                    style={{ fontSize: "0.85rem", color: "var(--text-secondary)", lineHeight: 1.55, cursor: "pointer" }}
                  >
                    <strong>Heritage Rights &amp; Governance Commitment:</strong> I agree to the archive terms and understand that contributing workshop recordings or reviewing techniques requires separate artisan verification and revocable consent deeds.
                  </label>
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: "1rem", marginTop: "0.5rem" }}>
                  <Button
                    type="submit"
                    variant="primary"
                    disabled={isRegistering}
                    style={{ minWidth: "220px", height: "44px" }}
                  >
                    {isRegistering ? "Registering Account..." : "Register Account"}
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => setActiveTab("signin")}
                    style={{ fontSize: "0.9rem" }}
                  >
                    Already registered? Sign In →
                  </Button>
                </div>
              </form>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Epistemic Principles & Learner Redirection */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: "2rem" }}>
        {/* Card 1: Ethical Commitments */}
        <Card style={{ backgroundColor: "var(--bg-parchment)", border: "1px solid var(--border-subtle)" }}>
          <CardHeader>
            <CardTitle style={{ fontFamily: "var(--font-serif)", fontSize: "1.25rem" }}>
              Artisan Authority & Consent Deeds
            </CardTitle>
          </CardHeader>
          <CardContent style={{ fontSize: "0.9rem", color: "var(--text-secondary)", lineHeight: 1.65 }}>
            <p style={{ marginBottom: "0.75rem" }}>
              In Kaivinai, traditional artisans remain the sovereign authority over their tacit knowledge:
            </p>
            <ul style={{ paddingLeft: "1.2rem", margin: 0 }}>
              <li style={{ marginBottom: "0.5rem" }}>
                <strong>No Unrestricted Surrender:</strong> You grant granular rights (Educational, Technique Assistance, or Workshop Confidentiality).
              </li>
              <li style={{ marginBottom: "0.5rem" }}>
                <strong>Permanent Attribution:</strong> Master names, guild lineages, and Tamil dialect terms are preserved on every claim.
              </li>
              <li>
                <strong>Human Verification:</strong> Candidate extractions require your explicit approval before entering the canonical archive.
              </li>
            </ul>
          </CardContent>
        </Card>

        {/* Card 2: Public Learner Mode Notice */}
        <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)" }}>
          <CardHeader>
            <CardTitle style={{ fontFamily: "var(--font-serif)", fontSize: "1.25rem" }}>
              Looking to Learn or Explore?
            </CardTitle>
          </CardHeader>
          <CardContent style={{ fontSize: "0.9rem", color: "var(--text-secondary)", lineHeight: 1.65 }}>
            <p style={{ marginBottom: "1rem" }}>
              If you are a student, researcher, or craft enthusiast, <strong>no account or login is needed</strong>!
              Public Learner Mode provides full access to all verified craft records, tactile demonstrations, vernacular glossaries, and grounded Q&A.
            </p>
            <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
              <Link href="/explore" style={{ textDecoration: "none" }}>
                <Button variant="outline" size="sm">
                  Explore Crafts
                </Button>
              </Link>
              <Link href="/player" style={{ textDecoration: "none" }}>
                <Button variant="outline" size="sm">
                  Watch Demonstrations
                </Button>
              </Link>
              <Link href="/qa" style={{ textDecoration: "none" }}>
                <Button variant="outline" size="sm">
                  Ask Questions
                </Button>
              </Link>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
