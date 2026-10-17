"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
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
    setCorrelationId(null);

    try {
      const stream = await apiClient.media.resolveEvidence({
        evidence_ref: trimmed,
      });

      setResolvedStream(stream);
    } catch (err) {
      setResolvedStream(null);
      if (err instanceof KaivinaiAPIError) {
        setError(err.message);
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
    <div className="app-container" style={{ padding: "3rem 1.5rem 6rem 1.5rem" }}>
      {/* Header */}
      <div style={{ marginBottom: "2.5rem" }}>
        <div style={{ display: "inline-flex", gap: "0.5rem", marginBottom: "0.75rem" }}>
          <Badge variant="terracotta">Primary Recordings</Badge>
          <Badge variant="emerald">Artisan Demonstrations</Badge>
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
          Craft Demonstrations
        </h1>
        <p style={{ color: "var(--text-secondary)", fontSize: "1.1rem", maxWidth: "760px", lineHeight: 1.6 }}>
          Watch authentic artisan demonstrations, listen to spoken explanations, and observe close-up
          techniques documented in traditional workshops.
        </p>
      </div>

      {/* Reference Lookup Form */}
      <Card style={{ marginBottom: "2.5rem", boxShadow: "var(--shadow-sm)" }}>
        <CardContent style={{ padding: "1.5rem" }}>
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
                  label="Demonstration Reference (Evidence Reference)"
                  id="evidence-token-input"
                  placeholder="e.g., ev_ref_... or select a demonstration from Explore Crafts"
                  value={evidenceRef}
                  onChange={(e) => setEvidenceRef(e.target.value)}
                  style={{ width: "100%" }}
                />
              </div>
              <Button type="submit" variant="primary" disabled={isLoading} style={{ height: "42px" }}>
                {isLoading ? "Loading Demonstration..." : "Watch Demonstration"}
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
          style={{ marginBottom: "1.75rem" }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span>{error}</span>
            <Button
              variant="outline"
              size="sm"
              onClick={() => resolveToken(evidenceRef)}
              style={{ marginLeft: "1rem" }}
            >
              Try again
            </Button>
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
          <p style={{ color: "var(--text-secondary)", fontWeight: 500 }}>
            Verifying permissions and loading recording from the archive...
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

      {/* Unresolved / Empty State */}
      {!isLoading && !resolvedStream && !error && (
        <Card style={{ textAlign: "center", padding: "4rem 2rem" }}>
          <div
            style={{
              width: "64px",
              height: "64px",
              borderRadius: "50%",
              backgroundColor: "var(--color-terracotta-light)",
              color: "var(--color-terracotta)",
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              fontSize: "1.75rem",
              marginBottom: "1.25rem",
            }}
          >
            ▶
          </div>
          <h3
            style={{
              fontFamily: "var(--font-serif)",
              fontSize: "1.5rem",
              fontWeight: 600,
              marginBottom: "0.5rem",
              color: "var(--text-primary)",
            }}
          >
            No Demonstration Selected
          </h3>
          <p style={{ color: "var(--text-muted)", maxWidth: "520px", margin: "0 auto 1.75rem auto", lineHeight: 1.6 }}>
            Enter an evidence reference above, or explore documented techniques in{" "}
            <strong>Explore Crafts</strong> to watch timestamped artisan demonstrations.
          </p>
          <Button
            variant="outline"
            onClick={() => {
              window.location.href = "/explore";
            }}
          >
            Browse craft demonstrations
          </Button>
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
