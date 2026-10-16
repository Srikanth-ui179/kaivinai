"use client";

import React from "react";
import Link from "next/link";
import { KnowledgeClaimResponse } from "../../lib/types";
import { Card, CardContent, CardHeader, CardTitle } from "../ui/Card";
import { Badge } from "../ui/Badge";
import { EpistemicBadge } from "../ui/EpistemicBadge";
import { Button } from "../ui/Button";

export interface ClaimCardProps {
  claim: KnowledgeClaimResponse;
  onExploreCitation?: (evidenceRef: string) => void;
}

export function ClaimCard({ claim }: ClaimCardProps) {
  const hasEvidence = claim.evidence_anchors && claim.evidence_anchors.length > 0;
  const primaryAnchor = hasEvidence ? claim.evidence_anchors[0] : null;
  const primaryEvidenceRef = primaryAnchor ? primaryAnchor.evidence_ref : null;
  const playerHref = primaryAnchor
    ? `/player?evidence_ref=${encodeURIComponent(primaryAnchor.evidence_ref)}${
        primaryAnchor.transcript_excerpt ? `&excerpt=${encodeURIComponent(primaryAnchor.transcript_excerpt)}` : ""
      }`
    : null;

  return (
    <Card
      style={{
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        transition: "transform 0.15s ease, box-shadow 0.15s ease",
      }}
    >
      <CardHeader style={{ paddingBottom: "0.75rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "0.5rem", flexWrap: "wrap" }}>
          <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap", alignItems: "center" }}>
            <EpistemicBadge status={claim.lifecycle_status} size="sm" />
            <Badge variant="default" size="sm">
              {claim.claim_type.replace(/_/g, " ")}
            </Badge>
            {claim.is_current_approved_version && (
              <Badge variant="emerald" size="sm">
                Canonical v{claim.version}
              </Badge>
            )}
          </div>
          <span style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
            ID: {claim.claim_id.slice(0, 8)}...
          </span>
        </div>

        <CardTitle style={{ marginTop: "0.75rem", fontSize: "1.15rem", lineHeight: 1.4 }}>
          {claim.assertion_native}
        </CardTitle>

        {claim.assertion_normalized_en && (
          <p
            style={{
              fontSize: "0.9rem",
              color: "var(--text-secondary)",
              marginTop: "0.35rem",
              fontStyle: "italic",
            }}
          >
            &ldquo;{claim.assertion_normalized_en}&rdquo;
          </p>
        )}
      </CardHeader>

      <CardContent style={{ paddingTop: 0 }}>
        {/* Tradition & Provenance Metadata */}
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))",
            gap: "0.5rem",
            padding: "0.75rem",
            backgroundColor: "var(--bg-surface-subtle)",
            borderRadius: "var(--radius-sm)",
            fontSize: "0.8rem",
            marginBottom: "1rem",
          }}
        >
          <div>
            <span style={{ color: "var(--text-muted)", display: "block" }}>Tradition</span>
            <strong style={{ color: "var(--text-primary)" }}>
              {claim.tradition_id.replace(/_/g, " ")}
            </strong>
          </div>
          <div>
            <span style={{ color: "var(--text-muted)", display: "block" }}>Artisan Source</span>
            <strong style={{ color: "var(--text-primary)" }}>
              {claim.artisan_id.slice(0, 10)}
            </strong>
          </div>
          <div>
            <span style={{ color: "var(--text-muted)", display: "block" }}>Evidence Anchors</span>
            <strong style={{ color: hasEvidence ? "var(--color-emerald-grounded)" : "var(--text-muted)" }}>
              {claim.evidence_anchors.length} Verified
            </strong>
          </div>
        </div>

        {/* Evidence anchor preview badges */}
        {hasEvidence && (
          <div style={{ marginBottom: "1rem" }}>
            <span style={{ fontSize: "0.75rem", color: "var(--text-muted)", display: "block", marginBottom: "0.25rem" }}>
              Anchor Modalities:
            </span>
            <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap" }}>
              {claim.evidence_anchors.map((anchor, idx) => (
                <Badge key={idx} variant="ochre" size="sm">
                  {anchor.media_type}
                  {anchor.temporal_bounds ? ` [${Math.round(anchor.temporal_bounds[0] / 1000)}s - ${Math.round(anchor.temporal_bounds[1] / 1000)}s]` : ""}
                </Badge>
              ))}
            </div>
          </div>
        )}

        {/* Actions: View in Player & Inquire in Q&A */}
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginTop: "auto" }}>
          {playerHref ? (
            <Link
              href={playerHref}
              style={{ textDecoration: "none", flex: 1, minWidth: "120px" }}
            >
              <Button variant="secondary" size="sm" style={{ width: "100%" }}>
                ▶ Player Evidence
              </Button>
            </Link>
          ) : (
            <Button variant="ghost" size="sm" disabled style={{ flex: 1, minWidth: "120px" }}>
              No Media Anchor
            </Button>
          )}

          <Link
            href={`/qa?q=${encodeURIComponent(claim.assertion_native)}`}
            style={{ textDecoration: "none", flex: 1, minWidth: "120px" }}
          >
            <Button variant="outline" size="sm" style={{ width: "100%" }}>
              💬 Inquire in Q&A
            </Button>
          </Link>
        </div>
      </CardContent>
    </Card>
  );
}
