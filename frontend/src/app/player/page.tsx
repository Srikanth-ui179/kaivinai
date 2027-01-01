"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { apiClient, KaivinaiAPIError } from "../../lib/api";
import { EvidenceStreamResponse } from "../../lib/types";
import { Alert, Badge, Button, Card, CardContent, Input } from "../../components/ui";
import { EvidencePlayer } from "../../components/player/EvidencePlayer";

function PlayerContent() {
  const searchParams = useSearchParams();
  const initialRef = searchParams.get("evidence_ref") || "";
  const initialExcerpt = searchParams.get("excerpt") || null;
  const initialTradition = searchParams.get("tradition") || null;
  const initialArtisan = searchParams.get("artisan") || null;

  const [evidenceRef, setEvidenceRef] = useState(initialRef);
  const [resolvedStream, setResolvedStream] = useState<EvidenceStreamResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);

  useEffect(() => {
    if (initialRef) {
      resolveToken(initialRef);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialRef]);

  const resolveToken = async (token: string) => {
    const trimmed = token.trim();
    if (!trimmed) {
      setError("Please enter a valid evidence reference.");
      return;
    }

    setIsLoading(true);
    setError(null);
    setErrorStatus(null);
    setCorrelationId(null);

    try {
      const stream = await apiClient.media.resolveEvidence({
        evidence_ref: trimmed,
      });

      setResolvedStream(stream);
    } catch (err) {
      setResolvedStream(null);
      if (err instanceof KaivinaiAPIError) {
        setErrorStatus(err.status);
        setError(
          err.status === 401
            ? "Sign-in is currently required by the archive gateway to resolve protected demonstration streams. Please sign in via Artisan Portal and try again."
            : err.message
        );
        setCorrelationId(err.correlationId || null);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Unable to load this demonstration from the media archive.");
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="app-container" style={{ padding: "3.5rem 1.5rem 4rem 1.5rem" }}>
      {/* Header */}
      <div style={{ marginBottom: "2.5rem" }}>
        <div style={{ display: "inline-flex", gap: "0.5rem", marginBottom: "0.75rem", flexWrap: "wrap" }}>
          <Badge variant="terracotta">Primary Recordings</Badge>
          <Badge variant="forest">Artisan Demonstrations</Badge>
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
          Craft Demonstrations
        </h1>
        <p style={{ color: "var(--text-secondary)", fontSize: "1.05rem", maxWidth: "760px", lineHeight: 1.65 }}>
          Watch authentic artisan demonstrations, listen to spoken explanations, and observe close-up
          techniques documented directly in traditional workshops.
        </p>
      </div>

      {/* Reference Lookup Form (Parchment Box) */}
      <Card style={{ marginBottom: "2.5rem", backgroundColor: "var(--bg-parchment)", border: "1px solid var(--border-subtle)" }}>
        <CardContent style={{ padding: "1.75rem" }}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              resolveToken(evidenceRef);
            }}
            role="search"
            aria-label="Demonstration reference lookup"
          >
            <div style={{ display: "flex", gap: "1rem", alignItems: "flex-end", flexWrap: "wrap" }}>
              <div style={{ flex: 1, minWidth: "280px" }}>
                <Input
                  label="Demonstration Reference (Evidence Token)"
                  id="evidence-token-input"
                  placeholder="e.g., ev_ref_... or select a demonstration from Explore Crafts"
                  value={evidenceRef}
                  onChange={(e) => setEvidenceRef(e.target.value)}
                  style={{ width: "100%" }}
                />
              </div>
              <Button type="submit" variant="primary" disabled={isLoading} style={{ height: "42px", minWidth: "160px" }}>
                {isLoading ? "Loading..." : "Watch Demonstration"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Error Alert */}
      {error && (
        <Alert
          variant="error"
          title="Demonstration Notice"
          correlationId={correlationId || undefined}
          style={{ marginBottom: "2rem" }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1rem" }}>
            <span>{error}</span>
            <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
              {errorStatus === 401 && (
                <Link href="/artisan" style={{ textDecoration: "none" }}>
                  <Button variant="primary" size="sm">
                    Sign In →
                  </Button>
                </Link>
              )}
              <Button
                variant="outline"
                size="sm"
                onClick={() => resolveToken(evidenceRef)}
              >
                Try again
              </Button>
            </div>
          </div>
        </Alert>
      )}

      {/* Loading Skeleton */}
      {isLoading && (
        <div
          role="status"
          aria-live="polite"
          style={{
            textAlign: "center",
            padding: "4rem 2rem",
            backgroundColor: "var(--bg-surface)",
            borderRadius: "var(--radius-sm)",
            border: "1px solid var(--border-subtle)",
          }}
        >
          <div
            style={{
              display: "inline-block",
              width: "36px",
              height: "36px",
              border: "3px solid var(--border-subtle)",
              borderTopColor: "var(--color-terracotta)",
              borderRadius: "50%",
              animation: "spin 1s linear infinite",
              marginBottom: "1rem",
            }}
          />
          <p style={{ color: "var(--text-secondary)", fontWeight: 500, margin: 0 }}>
            Verifying permissions and streaming recording from the archive vault...
          </p>
        </div>
      )}

      {/* Resolved Evidence Player */}
      {!isLoading && resolvedStream && (
        <EvidencePlayer
          evidence={resolvedStream}
          transcriptExcerpt={initialExcerpt}
          traditionName={initialTradition}
          artisanName={initialArtisan}
        />
      )}

      {/* Rich Unresolved / Empty State (Museum Guide) */}
      {!isLoading && !resolvedStream && !error && (
        <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)", padding: "3rem 2rem" }}>
          <div style={{ textAlign: "center", maxWidth: "640px", margin: "0 auto 2.5rem auto" }}>
            <div
              style={{
                width: "56px",
                height: "56px",
                borderRadius: "50%",
                backgroundColor: "var(--bg-parchment)",
                color: "var(--color-terracotta)",
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: "1.5rem",
                marginBottom: "1rem",
              }}
            >
              ▶
            </div>
            <h3
              style={{
                fontFamily: "var(--font-serif)",
                fontSize: "1.65rem",
                fontWeight: 600,
                marginBottom: "0.6rem",
                color: "var(--text-primary)",
              }}
            >
              No Demonstration Selected
            </h3>
            <p style={{ color: "var(--text-secondary)", lineHeight: 1.65, margin: 0 }}>
              Enter an evidence reference token above, or explore documented techniques in the
              craft catalogue to watch timestamped artisan demonstrations.
            </p>
          </div>

          {/* Quick-Explore Suggestion Cards */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
              gap: "1.25rem",
              marginBottom: "2rem",
            }}
          >
            <div
              style={{
                padding: "1.25rem",
                backgroundColor: "var(--bg-parchment)",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <Badge variant="terracotta" size="sm" style={{ marginBottom: "0.5rem" }}>
                Kalamkari
              </Badge>
              <h4 style={{ fontSize: "1.05rem", marginBottom: "0.35rem", color: "var(--text-primary)" }}>
                Natural Dye Fermentation
              </h4>
              <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", lineHeight: 1.5, marginBottom: "0.85rem" }}>
                Iron scrap fermented with palm jaggery for 21 days to yield rich black outline mai.
              </p>
              <Link href="/explore?craft=sikalnayakanpet_kalamkari" style={{ fontSize: "0.85rem", color: "var(--color-terracotta)", fontWeight: 500 }}>
                Find Kalamkari demonstrations →
              </Link>
            </div>

            <div
              style={{
                padding: "1.25rem",
                backgroundColor: "var(--bg-parchment)",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <Badge variant="forest" size="sm" style={{ marginBottom: "0.5rem" }}>
                Bronze Casting
              </Badge>
              <h4 style={{ fontSize: "1.05rem", marginBottom: "0.35rem", color: "var(--text-primary)" }}>
                Lost-Wax Modeling
              </h4>
              <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", lineHeight: 1.5, marginBottom: "0.85rem" }}>
                Precision beeswax sculpting and alluvial Kaveri loam mold building in Swamimalai.
              </p>
              <Link href="/explore?craft=swamimalai_bronze" style={{ fontSize: "0.85rem", color: "var(--color-forest)", fontWeight: 500 }}>
                Find Bronze demonstrations →
              </Link>
            </div>

            <div
              style={{
                padding: "1.25rem",
                backgroundColor: "var(--bg-parchment)",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <Badge variant="ochre" size="sm" style={{ marginBottom: "0.5rem" }}>
                Thanjavur Sacred Art
              </Badge>
              <h4 style={{ fontSize: "1.05rem", marginBottom: "0.35rem", color: "var(--text-primary)" }}>
                Gesso Relief Embossing
              </h4>
              <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", lineHeight: 1.5, marginBottom: "0.85rem" }}>
                Unrefined chalk paste and Arabic gum embossed relief work with 22ct gold leaf.
              </p>
              <Link href="/explore?craft=thanjavur_painting" style={{ fontSize: "0.85rem", color: "var(--color-ochre)", fontWeight: 500 }}>
                Find Thanjavur demonstrations →
              </Link>
            </div>
          </div>

          <div style={{ textAlign: "center" }}>
            <Link href="/explore" style={{ textDecoration: "none" }}>
              <Button variant="primary">
                Browse all documented craft techniques →
              </Button>
            </Link>
          </div>
        </Card>
      )}
    </div>
  );
}

export default function PlayerPage() {
  return (
    <Suspense fallback={<div style={{ padding: "4rem", textAlign: "center" }}>Loading demonstration player...</div>}>
      <PlayerContent />
    </Suspense>
  );
}
