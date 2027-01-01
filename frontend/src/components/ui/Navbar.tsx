"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { sessionManager, SessionState } from "../../lib/auth";
import { Badge } from "./Badge";
import { Button } from "./Button";
import { StatusIndicator } from "./StatusIndicator";
import { WovenMark } from "./WovenMark";

export function Navbar() {
  const [session, setSession] = useState<SessionState>(sessionManager.getSession());
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const pathname = usePathname();

  useEffect(() => {
    sessionManager.restoreSession().catch(() => {});
    const unsubscribe = sessionManager.subscribe((newSession) => {
      setSession(newSession);
    });
    return () => {
      unsubscribe();
    };
  }, []);

  // Close mobile menu on route change
  useEffect(() => {
    setMobileMenuOpen(false);
  }, [pathname]);

  const navLinks = [
    { label: "Overview", href: "/" },
    { label: "Craft Lessons", href: "/lessons" },
    { label: "Explore Archive", href: "/explore" },
    session.isAuthenticated
      ? { label: "Artisan Studio", href: "/studio", isSpecial: true }
      : { label: "Artisan Portal", href: "/artisan", isSpecial: true },
  ];

  return (
    <header
      style={{
        height: "var(--header-height)",
        backgroundColor: "var(--bg-canvas)",
        borderBottom: "1px solid var(--border-subtle)",
        position: "sticky",
        top: 0,
        zIndex: 50,
        transition: "all 0.15s ease",
      }}
    >
      <div
        className="app-container"
        style={{
          height: "100%",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "1.5rem",
        }}
      >
        {/* Brand identity: Original woven mark and serif wordmark */}
        <Link
          href="/"
          style={{
            display: "flex",
            alignItems: "center",
            gap: "0.75rem",
            textDecoration: "none",
            color: "var(--text-primary)",
            flexShrink: 0,
          }}
          aria-label="Kaivinai Home"
        >
          <div
            style={{
              width: "36px",
              height: "36px",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              flexShrink: 0,
            }}
            aria-hidden="true"
          >
            <WovenMark size={32} />
          </div>
          <div style={{ display: "flex", flexDirection: "column", justifyContent: "center" }}>
            <span
              style={{
                fontFamily: "var(--font-serif)",
                fontSize: "1.35rem",
                fontWeight: 600,
                letterSpacing: "-0.01em",
                color: "var(--text-primary)",
                lineHeight: 1.05,
              }}
            >
              Kaivinai
            </span>
            <span
              style={{
                fontFamily: "var(--font-serif)",
                fontSize: "0.75rem",
                color: "var(--color-terracotta)",
                fontWeight: 500,
                letterSpacing: "0.02em",
                lineHeight: 1.2,
                marginTop: "1px",
              }}
            >
              கைவினை
            </span>
            <span
              style={{
                fontSize: "0.58rem",
                color: "var(--text-muted)",
                letterSpacing: "0.05em",
                textTransform: "uppercase",
                fontFamily: "var(--font-sans)",
                fontWeight: 500,
                lineHeight: 1.15,
                marginTop: "1px",
                whiteSpace: "nowrap",
              }}
            >
              A Living Craft Archive
            </span>
          </div>
        </Link>

        {/* Desktop Navigation Links */}
        <nav
          aria-label="Main Navigation"
          style={{
            display: "flex",
            alignItems: "center",
            gap: "1.35rem",
          }}
          className="desktop-nav"
        >
          {navLinks.map((link) => {
            const isActive = pathname === link.href;
            return (
              <Link
                key={link.href}
                href={link.href}
                style={{
                  fontSize: "0.875rem",
                  fontWeight: isActive ? 600 : 500,
                  color: link.isSpecial
                    ? "var(--color-terracotta)"
                    : isActive
                    ? "var(--text-primary)"
                    : "var(--text-secondary)",
                  textDecoration: "none",
                  letterSpacing: "0.01em",
                  position: "relative",
                  padding: "0.35rem 0.15rem",
                  whiteSpace: "nowrap",
                  transition: "color 0.15s ease",
                }}
              >
                {link.label}
                {isActive && (
                  <span
                    style={{
                      position: "absolute",
                      bottom: 0,
                      left: 0,
                      right: 0,
                      height: "2px",
                      backgroundColor: "var(--color-terracotta)",
                      borderRadius: "1px",
                    }}
                  />
                )}
              </Link>
            );
          })}
        </nav>

        {/* Right side controls: Health status + Session badge + Mobile hamburger */}
        <div style={{ display: "flex", alignItems: "center", gap: "1rem" }}>
          <div className="desktop-status">
            <StatusIndicator />
          </div>

          {session.isAuthenticated && session.user ? (
            <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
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
                  ? "Artisan"
                  : session.user.role === "CURATOR"
                  ? "Curator"
                  : session.user.role === "ADMIN"
                  ? "Admin"
                  : session.user.role === "LEARNER"
                  ? "Learner"
                  : "Contributor"}
              </Badge>
              <span
                style={{
                  fontSize: "0.85rem",
                  fontWeight: 500,
                  color: "var(--text-primary)",
                  display: "inline-block",
                  maxWidth: "120px",
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  whiteSpace: "nowrap",
                }}
              >
                {session.user.username}
              </span>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => void sessionManager.logout()}
                aria-label="Log out"
                style={{ padding: "0.3rem 0.6rem", fontSize: "0.8rem" }}
              >
                Sign out
              </Button>
            </div>
          ) : (
            <div className="desktop-status" style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
              <Badge variant="default" size="sm">
                Learner Space
              </Badge>
              <Link href="/artisan" style={{ textDecoration: "none" }}>
                <Button variant="outline" size="sm" style={{ padding: "0.3rem 0.65rem", fontSize: "0.8rem" }}>
                  Sign in with Google
                </Button>
              </Link>
            </div>
          )}

          {/* Mobile Menu Toggle Button */}
          <button
            type="button"
            className="mobile-nav-toggle"
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={mobileMenuOpen}
            style={{
              display: "none",
              background: "none",
              border: "1px solid var(--border-subtle)",
              borderRadius: "var(--radius-sm)",
              padding: "0.5rem",
              cursor: "pointer",
              color: "var(--text-primary)",
            }}
          >
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              {mobileMenuOpen ? (
                <>
                  <line x1="18" y1="6" x2="6" y2="18" />
                  <line x1="6" y1="6" x2="18" y2="18" />
                </>
              ) : (
                <>
                  <line x1="3" y1="12" x2="21" y2="12" />
                  <line x1="3" y1="6" x2="21" y2="6" />
                  <line x1="3" y1="18" x2="21" y2="18" />
                </>
              )}
            </svg>
          </button>
        </div>
      </div>

      {/* Mobile Drawer Menu */}
      {mobileMenuOpen && (
        <div
          style={{
            position: "absolute",
            top: "var(--header-height)",
            left: 0,
            right: 0,
            backgroundColor: "var(--bg-canvas)",
            borderBottom: "1px solid var(--border-subtle)",
            boxShadow: "var(--shadow-md)",
            padding: "1.25rem 1.5rem",
            display: "flex",
            flexDirection: "column",
            gap: "1rem",
            zIndex: 49,
          }}
          className="mobile-drawer"
        >
          <nav aria-label="Mobile Navigation" style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
            {navLinks.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                style={{
                  fontSize: "1rem",
                  fontWeight: pathname === link.href ? 600 : 500,
                  color: link.isSpecial ? "var(--color-terracotta)" : "var(--text-primary)",
                  textDecoration: "none",
                  padding: "0.5rem 0",
                  borderBottom: "1px solid var(--border-subtle)",
                }}
              >
                {link.label}
              </Link>
            ))}
          </nav>

          <div style={{ paddingTop: "0.5rem", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <StatusIndicator />
            {!session.isAuthenticated && (
              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                <Badge variant="default" size="sm">
                  Learner Space
                </Badge>
                <Link href="/artisan" style={{ textDecoration: "none" }}>
                  <Button variant="outline" size="sm" style={{ padding: "0.25rem 0.5rem", fontSize: "0.75rem" }}>
                    Artisan Portal
                  </Button>
                </Link>
              </div>
            )}
          </div>
        </div>
      )}

      <style jsx global>{`
        @media (max-width: 1120px) and (min-width: 961px) {
          .desktop-nav {
            gap: 0.85rem !important;
          }
          .desktop-nav a {
            font-size: 0.825rem !important;
          }
          .desktop-status {
            gap: 0.4rem !important;
          }
        }
        @media (max-width: 960px) {
          .desktop-nav {
            display: none !important;
          }
          .desktop-status {
            display: none !important;
          }
          .mobile-nav-toggle {
            display: flex !important;
            align-items: center;
            justify-content: center;
          }
        }
      `}</style>
    </header>
  );
}
