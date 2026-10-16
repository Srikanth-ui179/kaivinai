"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { apiClient, KaivinaiAPIError } from "../../lib/api";
import { EvidenceStreamResponse } from "../../lib/types";
import { Alert, Badge, Button, Card, CardContent, CardHeader, CardTitle, Input } from "../../components/ui";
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
      setError("Please enter a valid opaque evidence reference token.");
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
        setError("Failed to resolve evidence reference token from the Media Vault.");
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="app-container" style={{ padding: "2.5rem 1.5rem 5rem 1.5rem" }}>
      {/* Header */}
      <div style={{ marginBottom: "2rem" }}>
        <div style={{ display: "inline-flex", gap: "0.5rem", marginBottom: "0.5rem" }}>
          <Badge variant="terracotta">Evidence-First Pedagogy</Badge>
          <Badge variant="emerald">Opaque Media Vault Gateway</Badge>
        </div>
        <h1 style={{ marginBottom: "0.5rem" }}>Evidence-Aware Media Player</h1>
        <p style={{ color: "var(--text-secondary)", fontSize: "1.05rem", maxWidth: "800px" }}>
          Inspect authenticated artisan demonstrations, spoken testimonies, and spatial tactile crops.
          All media access flows strictly through authorized, time-limited pre-signed URLs.
        </p>
      </div>

      {/* Token Resolver Form Card */}
      <Card style={{ marginBottom: "2rem", boxShadow: "var(--shadow-sm)" }}>
        <CardContent style={{ padding: "1.25rem" }}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              resolveToken(evidenceRef);
            }}
            role="search"
            aria-label="Evidence token lookup"
          >
            <div style={{ display: "flex", gap: "0.75rem", alignItems: "flex-end", flexWrap: "wrap" }}>
              <div style={{ flex: 1, minWidth: "280px" }}>
                <Input
                  label="Opaque Evidence Reference Token (evidence_ref)"
                  id="evidence-token-input"
                  placeholder="e.g., ev_ref_... or anchor token from search results"
                  value={evidenceRef}
                  onChange={(e) => setEvidenceRef(e.target.value)}
                  style={{ width: "100%" }}
                />
              </div>
              <Button type="submit" variant="primary" disabled={isLoading} style={{ height: "42px" }}>
                {isLoading ? "Resolving Vault Token..." : "Resolve & Play"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Error Alert */}
      {error && (
        <Alert
          variant="error"
          title="Evidence Resolution Error"
          correlationId={correlationId || undefined}
          style={{ marginBottom: "1.5rem" }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span>{error}</span>
            <Button
              variant="outline"
              size="sm"
              onClick={() => resolveToken(evidenceRef)}
              style={{ marginLeft: "1rem" }}
            >
              Retry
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
            borderRadius: "var(--radius-md)",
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
            Verifying consent deed and resolving pre-signed streaming URL from S3 Vault...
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
              width: "60px",
              height: "60px",
              borderRadius: "50%",
              backgroundColor: "var(--color-terracotta-light)",
              color: "var(--color-terracotta)",
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              fontSize: "1.75rem",
              marginBottom: "1rem",
            }}
          >
            ▶
          </div>
          <CardTitle style={{ marginBottom: "0.5rem" }}>No Media Loaded</CardTitle>
          <p style={{ color: "var(--text-muted)", maxWidth: "540px", margin: "0 auto 1.5rem auto" }}>
            Enter an opaque evidence reference token above, or click on an evidence anchor from the{" "}
            <strong>Craft Discovery Search</strong> to launch timestamped audio-visual demonstrations.
          </p>
          <Button
            variant="outline"
            onClick={() => {
              window.location.href = "/explore";
            }}
          >
            Browse Craft Knowledge in Explorer
          </Button>
        </Card>
      )}
    </div>
  );
}

export default function PlayerPage() {
  return (
    <Suspense fallback={<div style={{ padding: "4rem", textAlign: "center" }}>Loading evidence player...</div>}>
      <PlayerContent />
    </Suspense>
  );
}
