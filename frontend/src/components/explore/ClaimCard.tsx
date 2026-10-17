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
        borderRadius: "var(--radius-sm)",
        backgroundColor: "var(--bg-surface)",
        border: "1px solid var(--border-subtle)",
      }}
      hoverable
    >
      <CardHeader style={{ paddingBottom: "0.85rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "0.5rem", flexWrap: "wrap" }}>
          <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap", alignItems: "center" }}>
            <EpistemicBadge status={claim.lifecycle_status} size="sm" />
            <Badge variant="default" size="sm">
              {claim.claim_type.replace(/_/g, " ")}
            </Badge>
            {claim.is_current_approved_version && (
              <Badge variant="forest" size="sm">
                Approved v{claim.version}
              </Badge>
            )}
          </div>
          <span style={{ fontSize: "0.75rem", color: "var(--text-muted)", fontFamily: "monospace" }}>
            ID: {claim.claim_id.slice(0, 8)}
          </span>
        </div>

        <CardTitle
          style={{
            marginTop: "0.85rem",
            fontSize: "1.2rem",
            lineHeight: 1.5,
            fontFamily: "var(--font-serif)",
            fontWeight: 600,
            color: "var(--text-primary)",
          }}
        >
          {claim.assertion_native}
        </CardTitle>

        {claim.assertion_normalized_en && (
          <p
            style={{
              fontSize: "0.925rem",
              color: "var(--text-secondary)",
              marginTop: "0.45rem",
              fontStyle: "italic",
              lineHeight: 1.55,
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
            gap: "0.6rem",
            padding: "0.85rem",
            backgroundColor: "var(--bg-parchment)",
            borderRadius: "var(--radius-sm)",
            fontSize: "0.825rem",
            marginBottom: "1rem",
            border: "1px solid var(--border-subtle)",
          }}
        >
          <div>
            <span style={{ color: "var(--text-muted)", display: "block", fontSize: "0.75rem" }}>Tradition</span>
            <strong style={{ color: "var(--text-primary)" }}>
              {claim.tradition_id.replace(/_/g, " ")}
            </strong>
          </div>
          <div>
            <span style={{ color: "var(--text-muted)", display: "block", fontSize: "0.75rem" }}>Artisan Source</span>
            <strong style={{ color: "var(--text-primary)" }}>
              {claim.artisan_id.slice(0, 10)}
            </strong>
          </div>
          <div>
            <span style={{ color: "var(--text-muted)", display: "block", fontSize: "0.75rem" }}>Demonstrations</span>
            <strong style={{ color: hasEvidence ? "var(--color-forest)" : "var(--text-muted)" }}>
              {claim.evidence_anchors.length} Verified
            </strong>
          </div>
        </div>

        {/* Evidence anchor preview badges */}
        {hasEvidence && (
          <div style={{ marginBottom: "1.25rem" }}>
            <span style={{ fontSize: "0.75rem", color: "var(--text-muted)", display: "block", marginBottom: "0.3rem" }}>
              Demonstration Recordings:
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
        <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap", marginTop: "auto" }}>
          {playerHref ? (
            <Link
              href={playerHref}
              style={{ textDecoration: "none", flex: 1, minWidth: "130px" }}
            >
              <Button variant="secondary" size="sm" style={{ width: "100%" }}>
                ▶ Watch Demonstration
              </Button>
            </Link>
          ) : (
            <div
              style={{
                flex: 1,
                minWidth: "130px",
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
                padding: "0.4rem 0.85rem",
                fontSize: "0.825rem",
                color: "var(--text-muted)",
                backgroundColor: "var(--bg-parchment)",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              No Media Linked
            </div>
          )}

          <Link
            href={`/qa?q=${encodeURIComponent(claim.assertion_native)}`}
            style={{ textDecoration: "none", flex: 1, minWidth: "130px" }}
          >
            <Button variant="outline" size="sm" style={{ width: "100%" }}>
              💬 Ask Question
            </Button>
          </Link>
        </div>
      </CardContent>
    </Card>
  );
}
