"use client";

import React, { useState } from "react";
import Link from "next/link";
import { apiClient } from "../lib/api";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EpistemicBadge,
} from "../components/ui";

export default function HomePage() {
  const [apiProbeResult, setApiProbeResult] = useState<{
    status: string;
    message: string;
    latencyMs?: number;
    details?: unknown;
  } | null>(null);
  const [isProbing, setIsProbing] = useState(false);

  const testApiGateway = async () => {
    setIsProbing(true);
    const start = Date.now();
    try {
      const ready = await apiClient.health.getReady();
      const elapsed = Date.now() - start;
      setApiProbeResult({
        status: ready.status === "ready" ? "success" : "warning",
        message: `FastAPI Gateway responded with status: '${ready.status}' in ${elapsed}ms`,
        latencyMs: elapsed,
        details: ready,
      });
    } catch (err) {
      const elapsed = Date.now() - start;
      setApiProbeResult({
        status: "error",
        message:
          err instanceof Error
            ? `Connection to backend failed: ${err.message}`
            : "Backend connection error",
        latencyMs: elapsed,
      });
    } finally {
      setIsProbing(false);
    }
  };

  return (
    <div style={{ paddingBottom: "4rem" }}>
      {/* Hero Section */}
      <section
        style={{
          background: "linear-gradient(180deg, var(--bg-surface-subtle) 0%, var(--bg-canvas) 100%)",
          padding: "4rem 0 3.5rem 0",
          borderBottom: "1px solid var(--border-subtle)",
        }}
      >
        <div className="app-container" style={{ textAlign: "center", maxWidth: "860px" }}>
          <div style={{ display: "inline-flex", gap: "0.5rem", marginBottom: "1.25rem" }}>
            <Badge variant="terracotta">Living Cultural Heritage</Badge>
            <Badge variant="ochre">Tamil Nadu Artisans</Badge>
            <Badge variant="slate">Untrusted Presentation Client</Badge>
          </div>

          <h1 style={{ marginBottom: "1rem" }}>
            Preserving Living Craft Knowledge with Provenance & Humility
          </h1>

          <p
            style={{
              fontSize: "1.2rem",
              lineHeight: 1.6,
              color: "var(--text-secondary)",
              marginBottom: "2rem",
            }}
          >
            Kaivinai (<span style={{ color: "var(--color-terracotta)", fontWeight: 600 }}>கைவினை</span>) is an evidence-first preservation platform for indigenous craft traditions, documenting tacit knowledge, motor procedures, and vernacular terminology anchored directly in physical artisan master media.
          </p>

          {/* Constitutional Rule Pill */}
          <div
            style={{
              backgroundColor: "var(--bg-surface)",
              border: "1px solid var(--border-strong)",
              borderRadius: "var(--radius-full)",
              padding: "0.6rem 1.25rem",
              display: "inline-flex",
              alignItems: "center",
              gap: "0.75rem",
              fontSize: "0.85rem",
              fontWeight: 600,
              color: "var(--text-primary)",
              marginBottom: "2.5rem",
              boxShadow: "var(--shadow-sm)",
            }}
          >
            <span style={{ color: "var(--color-terracotta)" }}>Artisan = Source of Truth</span>
            <span style={{ color: "var(--text-muted)" }}>•</span>
            <span style={{ color: "var(--color-ochre)" }}>AI = Supporting Intelligence</span>
            <span style={{ color: "var(--text-muted)" }}>•</span>
            <span style={{ color: "var(--color-emerald-grounded)" }}>Evidence = Basis for Claims</span>
          </div>

          <div style={{ display: "flex", justifyContent: "center", gap: "1rem", flexWrap: "wrap" }}>
            <Link href="/explore">
              <Button variant="primary" size="lg">
                Explore Knowledge Archive
              </Button>
            </Link>
            <Link href="/qa">
              <Button variant="secondary" size="lg">
                Grounded Q&A
              </Button>
            </Link>
            <Link href="/studio">
              <Button variant="outline" size="lg">
                Artisan Studio
              </Button>
            </Link>
            <Button
              variant="ghost"
              size="lg"
              onClick={testApiGateway}
              isLoading={isProbing}
            >
              Verify Gateway Probes
            </Button>
          </div>

          {/* Live Gateway Verification Box */}
          {apiProbeResult && (
            <div style={{ marginTop: "1.75rem", textAlign: "left", maxWidth: "600px", marginInline: "auto" }}>
              <Alert
                variant={apiProbeResult.status === "success" ? "success" : apiProbeResult.status === "warning" ? "warning" : "error"}
                title="Authoritative Gateway Verification"
              >
                <p style={{ margin: 0 }}>{apiProbeResult.message}</p>
                {Boolean(apiProbeResult.details) && (
                  <pre
                    style={{
                      marginTop: "0.5rem",
                      padding: "0.5rem",
                      backgroundColor: "rgba(0,0,0,0.05)",
                      borderRadius: "var(--radius-sm)",
                      fontSize: "0.75rem",
                      overflowX: "auto",
                    }}
                  >
                    {JSON.stringify(apiProbeResult.details, null, 2)}
                  </pre>
                )}
              </Alert>
            </div>
          )}
        </div>
      </section>

      {/* Living Traditions Section */}
      <section id="traditions" style={{ padding: "4rem 0" }}>
        <div className="app-container">
          <div style={{ textAlign: "center", marginBottom: "3rem" }}>
            <h2 style={{ marginBottom: "0.5rem" }}>Living Craft Traditions</h2>
            <p style={{ maxWidth: "650px", margin: "0 auto" }}>
              Tacit craft knowledge anchored in centuries of regional lineage and master artisan workshops.
            </p>
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))",
              gap: "2rem",
            }}
          >
            {/* Exemplar 1: Sikalnayakanpet Kalamkari */}
            <Card hoverable>
              <CardHeader>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.5rem" }}>
                  <Badge variant="terracotta">Thanjavur District, TN</Badge>
                  <Badge variant="default">GI Registered</Badge>
                </div>
                <CardTitle>Sikalnayakanpet Kalamkari</CardTitle>
                <CardDescription>சிக்கல்நாயக்கன்பேட்டை கலம்சாரி மரபு</CardDescription>
              </CardHeader>
              <CardContent>
                <p style={{ fontSize: "0.95rem", lineHeight: 1.6, marginBottom: "1.25rem" }}>
                  Distinctive freehand cloth drawing using hand-carved bamboo pens (<em>kalam</em>), fermented iron mordant (<em>kasim</em>), myrobalan nut tannins, and river mineral washes.
                </p>
                <div
                  style={{
                    backgroundColor: "var(--bg-surface-subtle)",
                    padding: "0.75rem 1rem",
                    borderRadius: "var(--radius-md)",
                    fontSize: "0.85rem",
                  }}
                >
                  <strong style={{ display: "block", color: "var(--text-primary)", marginBottom: "0.25rem" }}>
                    Preserved Vernacular Terms:
                  </strong>
                  <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
                    <Badge variant="default" size="sm">கலம் (kalam)</Badge>
                    <Badge variant="default" size="sm">காசிம் (kasim)</Badge>
                    <Badge variant="default" size="sm">கரிசல் (karisal)</Badge>
                    <Badge variant="default" size="sm">வெள்ளை துணி (vellai thuni)</Badge>
                  </div>
                </div>
              </CardContent>
            </Card>

            {/* Exemplar 2: Thanjavur Art & Metalcraft */}
            <Card hoverable>
              <CardHeader>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.5rem" }}>
                  <Badge variant="ochre">Swamimalai & Thanjavur</Badge>
                  <Badge variant="default">Chola Lineage</Badge>
                </div>
                <CardTitle>Swamimalai Bronze & Thanjavur Art</CardTitle>
                <CardDescription>சுவாமிமலை வெண்கலச் சிற்பக்கலை</CardDescription>
              </CardHeader>
              <CardContent>
                <p style={{ fontSize: "0.95rem", lineHeight: 1.6, marginBottom: "1.25rem" }}>
                  Classical lost-wax bronze casting (<em>madhuchishtavidhana</em>) utilizing Kaveri river loam, natural beeswax modeling, and centuries of Chola metallurgical proportions.
                </p>
                <div
                  style={{
                    backgroundColor: "var(--bg-surface-subtle)",
                    padding: "0.75rem 1rem",
                    borderRadius: "var(--radius-md)",
                    fontSize: "0.85rem",
                  }}
                >
                  <strong style={{ display: "block", color: "var(--text-primary)", marginBottom: "0.25rem" }}>
                    Preserved Vernacular Terms:
                  </strong>
                  <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
                    <Badge variant="default" size="sm">மெழுகு (melugu)</Badge>
                    <Badge variant="default" size="sm">கருவண்டு (karuvandu)</Badge>
                    <Badge variant="default" size="sm">வண்டல் மண் (vandal mann)</Badge>
                    <Badge variant="default" size="sm">தங்கம் தகடு (thangam thagadu)</Badge>
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>
        </div>
      </section>

      {/* Craft Pedagogy & Epistemic Principles */}
      <section
        id="pedagogy"
        style={{
          padding: "4rem 0",
          backgroundColor: "var(--bg-surface-subtle)",
          borderTop: "1px solid var(--border-subtle)",
          borderBottom: "1px solid var(--border-subtle)",
        }}
      >
        <div className="app-container">
          <div style={{ textAlign: "center", marginBottom: "3rem" }}>
            <h2 style={{ marginBottom: "0.5rem" }}>Craft Pedagogy & Epistemic Trust</h2>
            <p style={{ maxWidth: "650px", margin: "0 auto" }}>
              How Kaivinai safeguards cultural integrity through grounded AI firewalls, sensory tacit cues, and respectful abstention.
            </p>
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))",
              gap: "2rem",
            }}
          >
            {/* Principle 1 */}
            <Card>
              <CardHeader>
                <CardTitle style={{ fontSize: "1.1rem" }}>
                  1. Procedural Process Steppers
                </CardTitle>
              </CardHeader>
              <CardContent>
                <p style={{ fontSize: "0.9rem", color: "var(--text-secondary)" }}>
                  Craft knowledge is procedural, not conversational. Chronological stages organize cloth soaking, outlining, dye boiling, and river washing with explicit sensory cue callouts.
                </p>
              </CardContent>
            </Card>

            {/* Principle 2 */}
            <Card>
              <CardHeader>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <CardTitle style={{ fontSize: "1.1rem" }}>
                    2. Grounded Generation Firewall
                  </CardTitle>
                  <EpistemicBadge status="FULLY_GROUNDED" />
                </div>
              </CardHeader>
              <CardContent>
                <p style={{ fontSize: "0.9rem", color: "var(--text-secondary)" }}>
                  Every substantive factual proposition in an answer is independently entailed against physical evidence anchors. Unverified assertions or hallucinations are strictly barred.
                </p>
              </CardContent>
            </Card>

            {/* Principle 3 */}
            <Card>
              <CardHeader>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <CardTitle style={{ fontSize: "1.1rem" }}>
                    3. First-Class Domain Abstention
                  </CardTitle>
                  <EpistemicBadge status="ABSTAINED" />
                </div>
              </CardHeader>
              <CardContent>
                <p style={{ fontSize: "0.9rem", color: "var(--text-secondary)" }}>
                  When evidence is absent or contradictory, the system abstains with humility, explaining archival limits rather than fabricating plausible answers.
                </p>
              </CardContent>
            </Card>

            {/* Principle 4 */}
            <Card>
              <CardHeader>
                <CardTitle style={{ fontSize: "1.1rem" }}>
                  4. Vernacular Terminology Primacy
                </CardTitle>
              </CardHeader>
              <CardContent>
                <p style={{ fontSize: "0.9rem", color: "var(--text-secondary)" }}>
                  Tamil craft terms are stored canonically in native script with functional glosses. Indigenous technical vocabulary is never translated away into generic English.
                </p>
              </CardContent>
            </Card>
          </div>
        </div>
      </section>

      {/* Epistemic Charter Section */}
      <section id="epistemic-charter" style={{ padding: "4rem 0" }}>
        <div className="app-container" style={{ maxWidth: "800px" }}>
          <Card>
            <CardHeader>
              <Badge variant="terracotta" style={{ marginBottom: "0.5rem" }}>
                Platform Governance
              </Badge>
              <CardTitle>Epistemic Sovereignty Charter</CardTitle>
              <CardDescription>
                Architectural guarantees locking artisan authority and evidence grounding.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <ul style={{ paddingLeft: "1.25rem", color: "var(--text-secondary)", lineHeight: 1.8 }}>
                <li>
                  <strong style={{ color: "var(--text-primary)" }}>Untrusted Client Invariant:</strong> This Next.js application has zero direct connection to PostgreSQL, Redis, or AI model providers. All operations flow through the authoritative FastAPI gateway.
                </li>
                <li>
                  <strong style={{ color: "var(--text-primary)" }}>Immutable Evidence Anchoring:</strong> Master media recordings in S3-compatible WORM storage cannot be deleted or mutated.
                </li>
                <li>
                  <strong style={{ color: "var(--text-primary)" }}>Artisan Consent & Governance:</strong> Contributing artisans retain exclusive authority to approve canonical knowledge. Curators organize and flag; AI models extract candidates; only human artisans approve.
                </li>
                <li>
                  <strong style={{ color: "var(--text-primary)" }}>Multi-Artisan Variation:</strong> Legitimate workshop differences (<em>VARIES_FROM</em>, <em>CONTRADICTS</em>) are preserved with attribution, never averaged into synthetic consensus.
                </li>
              </ul>
            </CardContent>
          </Card>
        </div>
      </section>
    </div>
  );
}
