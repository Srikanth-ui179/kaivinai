"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { sessionManager, SessionState } from "../../lib/auth";
import { Badge } from "./Badge";
import { Button } from "./Button";
import { StatusIndicator } from "./StatusIndicator";

export function Navbar() {
  const [session, setSession] = useState<SessionState>(sessionManager.getSession());

  useEffect(() => {
    const unsubscribe = sessionManager.subscribe((newSession) => {
      setSession(newSession);
    });
    return () => {
      unsubscribe();
    };
  }, []);

  return (
    <header
      style={{
        height: "var(--header-height)",
        backgroundColor: "var(--bg-surface)",
        borderBottom: "1px solid var(--border-subtle)",
        position: "sticky",
        top: 0,
        zIndex: 50,
      }}
    >
      <div
        className="app-container"
        style={{
          height: "100%",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        {/* Brand identity with vernacular Tamil and English title */}
        <Link
          href="/"
          style={{
            display: "flex",
            alignItems: "center",
            gap: "0.75rem",
            textDecoration: "none",
            color: "var(--text-primary)",
          }}
        >
          <div
            style={{
              width: "40px",
              height: "40px",
              borderRadius: "var(--radius-md)",
              backgroundColor: "var(--color-terracotta)",
              color: "#ffffff",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              fontFamily: "var(--font-serif)",
              fontSize: "1.25rem",
              fontWeight: 700,
            }}
            aria-hidden="true"
          >
            கை
          </div>
          <div>
            <div style={{ display: "flex", alignItems: "baseline", gap: "0.4rem" }}>
              <span style={{ fontSize: "1.15rem", fontWeight: 700, letterSpacing: "-0.01em" }}>
                Kaivinai
              </span>
              <span
                style={{
                  fontSize: "0.85rem",
                  color: "var(--color-terracotta)",
                  fontWeight: 600,
                }}
              >
                கைவினை
              </span>
            </div>
            <p style={{ fontSize: "0.75rem", color: "var(--text-muted)", margin: 0 }}>
              Traditional Craft Knowledge Platform
            </p>
          </div>
        </Link>

        {/* Global Navigation links */}
        <nav aria-label="Main Navigation" style={{ display: "flex", alignItems: "center", gap: "1.25rem", flexWrap: "wrap" }}>
          <Link
            href="/"
            style={{
              fontSize: "0.95rem",
              fontWeight: 500,
              color: "var(--text-primary)",
              textDecoration: "none",
            }}
          >
            Overview
          </Link>
          <Link
            href="/explore"
            style={{
              fontSize: "0.95rem",
              fontWeight: 500,
              color: "var(--text-primary)",
              textDecoration: "none",
            }}
          >
            Explore
          </Link>
          <Link
            href="/player"
            style={{
              fontSize: "0.95rem",
              fontWeight: 500,
              color: "var(--text-primary)",
              textDecoration: "none",
            }}
          >
            Player
          </Link>
          <Link
            href="/qa"
            style={{
              fontSize: "0.95rem",
              fontWeight: 500,
              color: "var(--text-primary)",
              textDecoration: "none",
            }}
          >
            Grounded Q&A
          </Link>
          <Link
            href="/studio"
            style={{
              fontSize: "0.95rem",
              fontWeight: 600,
              color: "var(--color-terracotta)",
              textDecoration: "none",
            }}
          >
            Artisan Studio
          </Link>
        </nav>

        {/* Right side controls: Health status + User session badge */}
        <div style={{ display: "flex", alignItems: "center", gap: "1rem" }}>
          <StatusIndicator />

          {session.isAuthenticated && session.user ? (
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <Badge variant="terracotta" size="sm">
                {session.user.role}
              </Badge>
              <span style={{ fontSize: "0.85rem", fontWeight: 500 }}>
                {session.user.username}
              </span>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => sessionManager.clearSession()}
                aria-label="Log out"
              >
                Logout
              </Button>
            </div>
          ) : (
            <Badge variant="default" size="sm">
              Learner Mode
            </Badge>
          )}
        </div>
      </div>
    </header>
  );
}
