"use client";

import React, { useState } from "react";
import Link from "next/link";
import { GroundedAnswerResponse } from "../../lib/types";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../ui/Card";

export interface GroundedAnswerViewProps {
  query: string;
  answer: GroundedAnswerResponse;
}

export function GroundedAnswerView({ query, answer }: GroundedAnswerViewProps) {
  const [selectedCitation, setSelectedCitation] = useState<number | null>(null);

  const isAbstained = answer.answer_status === "ABSTAINED";
  const isPartiallyGrounded = answer.answer_status === "PARTIALLY_GROUNDED";
  const isFullyGrounded = answer.answer_status === "FULLY_GROUNDED";

  // If abstained, render authoritative epistemic abstention per Phase 11 Section 7
  if (isAbstained) {
    return (
      <Card
        style={{
          borderLeft: "4px solid var(--color-slate-abstained)",
          backgroundColor: "var(--bg-surface)",
          boxShadow: "var(--shadow-md)",
          borderTop: "1px solid var(--border-subtle)",
          borderRight: "1px solid var(--border-subtle)",
          borderBottom: "1px solid var(--border-subtle)",
        }}
      >
        <CardHeader>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
            <Badge variant="slate" size="md">
              Authoritative Epistemic Abstention
            </Badge>
            <span style={{ fontSize: "0.8rem", color: "var(--text-muted)", fontFamily: "monospace" }}>
              Trace: {(answer.retrieval_trace_id || "").slice(0, 10)}...
            </span>
          </div>

          <CardTitle style={{ marginTop: "0.75rem", fontSize: "1.35rem", color: "var(--text-primary)", fontFamily: "var(--font-serif)" }}>
            Archival Documentation Boundary
          </CardTitle>
        </CardHeader>

        <CardContent>
          <div
            style={{
              padding: "1.25rem",
              backgroundColor: "var(--bg-parchment)",
              borderRadius: "var(--radius-sm)",
              marginBottom: "1.25rem",
              color: "var(--text-primary)",
              lineHeight: 1.65,
              border: "1px solid var(--border-subtle)",
            }}
          >
            <p style={{ fontWeight: 600, marginBottom: "0.5rem", color: "var(--text-primary)" }}>
              The authoritative craft recordings do not currently contain verified artisan evidence to substantiate this inquiry:
            </p>
            <p style={{ fontStyle: "italic", color: "var(--color-terracotta)", marginBottom: "0.75rem", fontSize: "1.05rem" }}>
              &ldquo;{query}&rdquo;
            </p>
            <p style={{ fontSize: "0.9rem", color: "var(--text-secondary)", margin: 0 }}>
              தமிழ் விளக்கம்: சரிபார்க்கப்பட்ட மூலப் பதிவுகளில் இந்த நுட்பம் குறித்த சான்றுகள் இதுவரை ஆவணப்படுத்தப்படவில்லை.
            </p>
          </div>

          {answer.abstention_detail && (() => {
            const detail = answer.abstention_detail;
            const reasonCode = String(detail.reason_code || detail.reason || "INSUFFICIENT_EVIDENCE");
            const explanation =
              detail.explanation && typeof detail.explanation === "object"
                ? (detail.explanation as { en?: string; ta?: string })
                : null;
            const messageText =
              explanation?.en || (typeof detail.message === "string" ? detail.message : null);
            const tamilText = explanation?.ta || null;

            return (
              <div style={{ fontSize: "0.85rem", color: "var(--text-muted)", marginBottom: "1.5rem", lineHeight: 1.55 }}>
                <div>
                  <strong>Boundary Code:</strong> {reasonCode}
                </div>
                {messageText && (
                  <p style={{ margin: "0.35rem 0 0 0", color: "var(--text-secondary)" }}>
                    {messageText}
                  </p>
                )}
                {tamilText && tamilText !== messageText && (
                  <p style={{ margin: "0.25rem 0 0 0", color: "var(--text-secondary)" }}>
                    {tamilText}
                  </p>
                )}
              </div>
            );
          })()}

          {/* Constructive Pathways */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
              gap: "1.25rem",
              paddingTop: "1.25rem",
              borderTop: "1px solid var(--border-subtle)",
            }}
          >
            <div style={{ padding: "1rem", backgroundColor: "var(--bg-parchment)", borderRadius: "var(--radius-sm)", border: "1px solid var(--border-subtle)" }}>
              <h4 style={{ fontSize: "0.95rem", marginBottom: "0.35rem", color: "var(--text-primary)" }}>Explore Documented Knowledge</h4>
              <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", marginBottom: "0.85rem", lineHeight: 1.5 }}>
                Browse verified craft claims and traditional techniques in the archive.
              </p>
              <Link href="/explore">
                <Button variant="outline" size="sm">
                  Search Craft Explorer ↗
                </Button>
              </Link>
            </div>

            <div style={{ padding: "1rem", backgroundColor: "var(--bg-parchment)", borderRadius: "var(--radius-sm)", border: "1px solid var(--border-subtle)" }}>
              <h4 style={{ fontSize: "0.95rem", marginBottom: "0.35rem", color: "var(--text-primary)" }}>Are You a Practicing Artisan?</h4>
              <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", marginBottom: "0.85rem", lineHeight: 1.5 }}>
                Contribute master recordings and preserve your workshop&apos;s living tradition.
              </p>
              <Link href="/studio">
                <Button variant="secondary" size="sm">
                  Artisan Contribution Studio ↗
                </Button>
              </Link>
            </div>
          </div>
        </CardContent>
      </Card>
    );
  }

  // Answer is fully or partially grounded
  return (
    <div style={{ display: "grid", gridTemplateColumns: "1fr", gap: "2rem" }}>
      {/* Main Grounded Answer Card */}
      <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)", boxShadow: "var(--shadow-md)" }}>
        <CardHeader>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
            <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}>
              {isFullyGrounded && (
                <Badge variant="forest" size="md">
                  ✓ Grounded in Artisan Evidence
                </Badge>
              )}
              {isPartiallyGrounded && (
                <Badge variant="ochre" size="md">
                  ⚠️ Partially Grounded (Archive Limits Noted)
                </Badge>
              )}
              <span style={{ fontSize: "0.825rem", color: "var(--text-muted)" }}>
                {answer.propositions.length} Verified Points
              </span>
            </div>

            <div style={{ display: "flex", gap: "0.5rem", fontSize: "0.75rem", color: "var(--text-muted)" }}>
              <span>Archive Ref: <code>{(answer.retrieval_trace_id || "").slice(0, 8)}</code></span>
            </div>
          </div>

          <div style={{ marginTop: "1.25rem" }}>
            <span className="editorial-kicker" style={{ marginBottom: "0.4rem" }}>
              Documented Craft Recordings Show:
            </span>
            <CardTitle style={{ marginTop: "0.4rem", fontSize: "1.45rem", fontWeight: 500, lineHeight: 1.6, fontFamily: "var(--font-serif)" }}>
              {answer.answer_text}
            </CardTitle>
          </div>
        </CardHeader>

        {/* Multi-Artisan Practice Variations Notice */}
        {answer.variation_summary && (
          <CardContent style={{ paddingTop: 0, paddingBottom: "1.25rem" }}>
            <div
              style={{
                backgroundColor: "var(--color-ochre-light)",
                borderLeft: "4px solid var(--color-ochre)",
                padding: "0.9rem 1.15rem",
                borderRadius: "0 var(--radius-sm) var(--radius-sm) 0",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.25rem" }}>
                <span style={{ fontSize: "1rem" }}>⚖️</span>
                <strong style={{ fontSize: "0.9rem", color: "var(--text-primary)" }}>
                  Documented Lineage Variation Noted
                </strong>
              </div>
              <p style={{ fontSize: "0.875rem", color: "var(--text-secondary)", margin: 0, lineHeight: 1.55 }}>
                {answer.variation_summary}
              </p>
            </div>
          </CardContent>
        )}
      </Card>

      {/* Evidentiary Citations Dock */}
      <div>
        <div style={{ display: "flex", alignItems: "baseline", gap: "0.75rem", marginBottom: "1rem", flexWrap: "wrap" }}>
          <h3 style={{ fontSize: "1.35rem", fontFamily: "var(--font-serif)", fontWeight: 600, margin: 0, color: "var(--text-primary)" }}>
            Documented Evidence & Demonstrations
          </h3>
          <span style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
            Each statement is verified against recorded artisan demonstrations
          </span>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(320px, 1fr))", gap: "1.25rem" }}>
          {answer.propositions.map((prop, idx) => {
            const isSelected = selectedCitation === idx;
            return (
              <Card
                key={idx}
                style={{
                  border: isSelected ? "2px solid var(--color-terracotta)" : "1px solid var(--border-subtle)",
                  backgroundColor: isSelected ? "var(--color-terracotta-light)" : "var(--bg-surface)",
                  transition: "all 0.15s ease",
                  cursor: "pointer",
                }}
                onClick={() => setSelectedCitation(isSelected ? null : idx)}
              >
                <CardHeader style={{ padding: "1rem 1.25rem 0.5rem 1.25rem" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div style={{ display: "flex", gap: "0.35rem", alignItems: "center" }}>
                      <Badge variant="terracotta" size="sm">
                        [{idx + 1}]
                      </Badge>
                      <Badge
                        variant={
                          prop.entailment_status === "ENTAILED"
                            ? "forest"
                            : prop.entailment_status === "CONTRADICTED"
                            ? "crimson"
                            : "default"
                        }
                        size="sm"
                      >
                        {prop.entailment_status}
                      </Badge>
                    </div>

                    <span style={{ fontSize: "0.75rem", color: "var(--text-muted)", fontFamily: "monospace" }}>
                      Claim: {prop.claim_id.slice(0, 8)}...
                    </span>
                  </div>
                </CardHeader>

                <CardContent style={{ padding: "0.5rem 1.25rem 1.15rem 1.25rem" }}>
                  <p style={{ fontSize: "0.925rem", color: "var(--text-primary)", lineHeight: 1.55, marginBottom: "0.85rem" }}>
                    &ldquo;{prop.proposition_text}&rdquo;
                  </p>

                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
                    <span style={{ fontSize: "0.75rem", color: "var(--text-muted)", fontFamily: "monospace" }}>
                      Opaque Ref: <code>{prop.evidence_ref ? `${prop.evidence_ref.slice(0, 12)}...` : "unavailable"}</code>
                    </span>

                    {prop.evidence_ref && prop.evidence_ref !== "ev_unknown" ? (
                      <Link
                        href={`/player?evidence_ref=${encodeURIComponent(prop.evidence_ref)}`}
                        style={{ textDecoration: "none" }}
                        onClick={(e) => e.stopPropagation()}
                      >
                        <Button variant="secondary" size="sm">
                          ▶ Watch Demonstration
                        </Button>
                      </Link>
                    ) : (
                      <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                        Media preview unavailable
                      </span>
                    )}
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </div>
    </div>
  );
}
