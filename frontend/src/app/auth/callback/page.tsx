"use client";

import React, { Suspense, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { apiClient, KaivinaiAPIError } from "../../../lib/api";
import { sessionManager } from "../../../lib/auth";
import { Alert, Badge, Button, Card, CardContent } from "../../../components/ui";

function AuthCallbackContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const exchangedRef = useRef(false);

  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;
    if (exchangedRef.current) return;
    exchangedRef.current = true;

    async function handleExchange() {
      const errorParam = searchParams?.get("error");
      const errorDescription = searchParams?.get("error_description");
      if (errorParam) {
        if (isMounted) {
          setStatus("error");
          setErrorMessage(
            errorDescription ||
              (errorParam === "access_denied"
                ? "Sign-in was cancelled or access denied by Google."
                : `Google authentication returned error: ${errorParam}`)
          );
        }
        return;
      }

      const code = searchParams?.get("code");
      const credential = searchParams?.get("credential");

      if (!code && !credential) {
        if (isMounted) {
          setStatus("error");
          setErrorMessage("No authorization code or credential token was received from Google.");
        }
        return;
      }

      try {
        const redirectUri =
          typeof window !== "undefined"
            ? `${window.location.origin}/auth/callback`
            : "http://localhost:3000/auth/callback";

        const tokenRes = await apiClient.auth.googleLogin({
          code: code || undefined,
          credential: credential || undefined,
          redirect_uri: redirectUri,
        });

        const userProfile = await apiClient.auth.getMe({
          token: tokenRes.access_token,
        });

        sessionManager.setSession(tokenRes, userProfile);

        if (isMounted) {
          setStatus("success");
          router.replace("/studio");
        }
      } catch (err) {
        if (!isMounted) return;
        setStatus("error");
        if (err instanceof KaivinaiAPIError) {
          setErrorMessage(err.message || "Failed to verify Google authentication with backend.");
          setCorrelationId(err.correlationId || null);
        } else if (err instanceof Error) {
          setErrorMessage(err.message);
        } else {
          setErrorMessage("An unexpected authentication error occurred.");
        }
      }
    }

    handleExchange();

    return () => {
      isMounted = false;
    };
  }, [searchParams, router]);

  return (
    <div
      className="app-container"
      style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        minHeight: "calc(100vh - var(--header-height, 70px) - 100px)",
        padding: "2rem 1.5rem",
      }}
    >
      <Card
        style={{
          maxWidth: "520px",
          width: "100%",
          padding: "2rem",
          textAlign: "center",
          backgroundColor: "var(--bg-surface)",
          border: "1px solid var(--border-subtle)",
          boxShadow: "0 10px 30px rgba(0,0,0,0.06)",
        }}
      >
        <CardContent style={{ padding: 0 }}>
          <div style={{ marginBottom: "1.5rem" }}>
            <Badge variant="terracotta" style={{ marginBottom: "0.75rem" }}>
              Google OAuth Authentication
            </Badge>
            <h2
              style={{
                fontFamily: "var(--font-serif)",
                fontSize: "1.75rem",
                color: "var(--text-primary)",
                margin: 0,
              }}
            >
              {status === "loading" && "Authenticating with Google..."}
              {status === "success" && "Authentication Successful!"}
              {status === "error" && "Authentication Failed"}
            </h2>
          </div>

          {status === "loading" && (
            <div style={{ padding: "1.5rem 0" }}>
              <div
                style={{
                  width: "44px",
                  height: "44px",
                  border: "3px solid var(--border-subtle)",
                  borderTopColor: "var(--color-terracotta)",
                  borderRadius: "50%",
                  margin: "0 auto 1.5rem auto",
                  animation: "spin 1s linear infinite",
                }}
              />
              <p style={{ color: "var(--text-secondary)", fontSize: "0.95rem", lineHeight: 1.6 }}>
                Verifying your credentials and establishing your secure contributor session...
              </p>
              <style jsx>{`
                @keyframes spin {
                  0% {
                    transform: rotate(0deg);
                  }
                  100% {
                    transform: rotate(360deg);
                  }
                }
              `}</style>
            </div>
          )}

          {status === "success" && (
            <div style={{ padding: "1rem 0" }}>
              <p style={{ color: "var(--color-forest)", fontSize: "1.05rem", fontWeight: 500 }}>
                ✓ Identity verified. Redirecting you to Artisan Studio...
              </p>
            </div>
          )}

          {status === "error" && (
            <div>
              <Alert
                variant="error"
                title="Sign-In Unsuccessful"
                correlationId={correlationId || undefined}
                style={{ marginBottom: "1.5rem", textAlign: "left" }}
              >
                {errorMessage || "Unable to complete Google sign-in. Please try again."}
              </Alert>

              <div style={{ display: "flex", gap: "1rem", justifyContent: "center", flexWrap: "wrap" }}>
                <Link href="/artisan" style={{ textDecoration: "none" }}>
                  <Button variant="primary">Return to Sign In</Button>
                </Link>
                <Link href="/" style={{ textDecoration: "none" }}>
                  <Button variant="outline">Back to Home</Button>
                </Link>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default function AuthCallbackPage() {
  return (
    <Suspense
      fallback={
        <div
          className="app-container"
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            minHeight: "calc(100vh - 200px)",
            padding: "2rem",
          }}
        >
          <p style={{ color: "var(--text-secondary)" }}>Loading authentication handler...</p>
        </div>
      }
    >
      <AuthCallbackContent />
    </Suspense>
  );
}
