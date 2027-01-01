"use client";

import React, { useState } from "react";
import { apiClient } from "../../lib/api";

export interface GoogleSignInButtonProps {
  redirectUri?: string;
  onError?: (err: string) => void;
  className?: string;
  style?: React.CSSProperties;
  size?: "default" | "large";
}

export function GoogleSignInButton({
  redirectUri,
  onError,
  className = "",
  style = {},
  size = "default",
}: GoogleSignInButtonProps) {
  const [loading, setLoading] = useState(false);

  const handleClick = async () => {
    if (loading) return;
    setLoading(true);
    try {
      const targetRedirect =
        redirectUri ||
        (typeof window !== "undefined"
          ? `${window.location.origin}/auth/callback`
          : "http://localhost:3000/auth/callback");

      const res = await apiClient.auth.getGoogleUrl(targetRedirect);
      if (res && res.url) {
        if (
          res.url.includes("client_id=mock-google-client-id") ||
          res.url.includes("your-google-oauth-client-id")
        ) {
          throw new Error(
            "Google OAuth is not configured locally. Please set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in your .env file."
          );
        }
        window.location.href = res.url;
      } else {
        throw new Error("Unable to retrieve Google authorization endpoint.");
      }
    } catch (err) {
      setLoading(false);
      const msg =
        err instanceof Error
          ? err.message
          : "Failed to initialize Google authentication.";
      if (onError) {
        onError(msg);
      } else {
        alert(msg);
      }
    }
  };

  const isLarge = size === "large";

  return (
    <button
      type="button"
      id="google-signin-button"
      onClick={handleClick}
      disabled={loading}
      className={`google-signin-btn ${className}`}
      style={{
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        gap: "0.85rem",
        backgroundColor: "#FFFFFF",
        color: "#1F1F1F",
        border: "1px solid #747775",
        borderRadius: "4px",
        padding: isLarge ? "0.85rem 1.75rem" : "0.65rem 1.25rem",
        fontSize: isLarge ? "1.05rem" : "0.95rem",
        fontWeight: 500,
        fontFamily: "'Roboto', 'Inter', system-ui, sans-serif",
        cursor: loading ? "wait" : "pointer",
        boxShadow: "0 1px 2px 0 rgba(60,64,67,0.3), 0 1px 3px 1px rgba(60,64,67,0.15)",
        transition: "background-color 0.15s, box-shadow 0.15s",
        outline: "none",
        width: "100%",
        maxWidth: "380px",
        opacity: loading ? 0.75 : 1,
        ...style,
      }}
    >
      {/* Official Google G Logo */}
      <svg
        width="20"
        height="20"
        viewBox="0 0 24 24"
        style={{ flexShrink: 0 }}
        aria-hidden="true"
      >
        <path
          fill="#4285F4"
          d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
        />
        <path
          fill="#34A853"
          d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.1-6.72-4.93H1.25v3.15C3.26 21.36 7.33 24 12 24Z"
        />
        <path
          fill="#FBBC05"
          d="M5.28 14.27c-.25-.72-.38-1.49-.38-2.27s.13-1.55.38-2.27V6.58H1.25C.45 8.18 0 10.04 0 12s.45 3.82 1.25 5.42l4.03-3.15Z"
        />
        <path
          fill="#EA4335"
          d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.33 0 3.26 2.64 1.25 6.58l4.03 3.15c.95-2.83 3.6-4.98 6.72-4.98Z"
        />
      </svg>
      <span>{loading ? "Redirecting to Google..." : "Continue with Google"}</span>
    </button>
  );
}
