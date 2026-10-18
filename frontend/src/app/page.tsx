"use client";

import React, { useState } from "react";
import Link from "next/link";
import Image from "next/image";
import { apiClient } from "../lib/api";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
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
        message: `Archive gateway responded with status: '${ready.status}' in ${elapsed}ms`,
        latencyMs: elapsed,
        details: ready,
      });
    } catch (err) {
      const elapsed = Date.now() - start;
      setApiProbeResult({
        status: "error",
        message:
          err instanceof Error
            ? `Connection to archive gateway failed: ${err.message}`
            : "Archive gateway connection error",
        latencyMs: elapsed,
      });
    } finally {
      setIsProbing(false);
    }
  };

  return (
    <div>
      {/* 1. EDITORIAL HERO SECTION */}
      <section className="section-ivory" style={{ padding: "4.5rem 0 4rem 0" }}>
        <div className="app-container">
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 460px), 1fr))",
              gap: "3.5rem",
              alignItems: "center",
            }}
          >
            {/* Left Column: Narrative & Primary CTAs */}
            <div>
              <div
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "0.65rem",
                  marginBottom: "1.25rem",
                }}
              >
                <Badge variant="terracotta">Living Cultural Archive</Badge>
                <span style={{ fontSize: "0.85rem", color: "var(--border-strong)" }}>•</span>
                <span className="editorial-kicker">Tamil Nadu Traditions</span>
              </div>

              <h1
                style={{
                  fontSize: "clamp(2.4rem, 4.8vw, 3.6rem)",
                  lineHeight: 1.14,
                  letterSpacing: "-0.02em",
                  marginBottom: "1.35rem",
                  color: "var(--text-primary)",
                  fontWeight: 500,
                }}
              >
                Every craft has a story.
                <br />
                <span style={{ fontStyle: "italic", fontWeight: 400, color: "var(--color-terracotta)" }}>
                  Every technique has a reason.
                </span>
              </h1>

              <p
                style={{
                  fontSize: "1.1rem",
                  lineHeight: 1.7,
                  color: "var(--text-secondary)",
                  marginBottom: "2rem",
                  maxWidth: "540px",
                }}
              >
                Discover traditional crafts through the people who practise them.
                Explore demonstrations, understand techniques, and keep generations of knowledge alive.
              </p>

              {/* Action Controls */}
              <div
                style={{
                  display: "flex",
                  gap: "0.85rem",
                  flexWrap: "wrap",
                  alignItems: "center",
                  marginBottom: "2.25rem",
                }}
              >
                <Link href="/explore" style={{ textDecoration: "none" }}>
                  <Button variant="primary" size="lg">
                    Explore crafts
                  </Button>
                </Link>
                <Link href="/artisan" style={{ textDecoration: "none" }}>
                  <Button variant="secondary" size="lg">
                    Share your knowledge
                  </Button>
                </Link>
                <Link href="/qa" style={{ textDecoration: "none" }}>
                  <Button variant="outline" size="lg">
                    Ask a question →
                  </Button>
                </Link>
              </div>

              {/* Epistemic Authority Pill */}
              <div
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "0.75rem",
                  padding: "0.6rem 1.15rem",
                  borderRadius: "var(--radius-full)",
                  backgroundColor: "var(--bg-parchment)",
                  border: "1px solid var(--border-subtle)",
                  fontSize: "0.825rem",
                  color: "var(--text-secondary)",
                  boxShadow: "var(--shadow-sm)",
                  flexWrap: "wrap",
                }}
              >
                <span style={{ color: "var(--color-terracotta)", fontWeight: 600 }}>
                  Artisans remain the authority
                </span>
                <span style={{ color: "var(--border-strong)" }}>|</span>
                <span style={{ color: "var(--text-primary)", fontWeight: 500 }}>
                  Every explanation is backed by real demonstrations
                </span>
              </div>
            </div>

            {/* Right Column: Framed Archival Image Plate with Structured Non-Overlapping Caption */}
            <div>
              <div className="editorial-framed-plate">
                <div className="editorial-framed-image">
                  <Image
                    src="/images/hero_kalamkari.jpg"
                    alt="Illustration depicting traditional Kalamkari freehand drawing technique using a carved bamboo pen"
                    fill
                    sizes="(max-width: 768px) 100vw, 50vw"
                    priority
                    style={{ objectFit: "cover" }}
                  />
                </div>
                {/* Dedicated Editorial Caption Plaque - Clean, Framed, Zero Overlap */}
                <div className="editorial-caption-band">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.4rem" }}>
                    <h3
                      style={{
                        fontFamily: "var(--font-serif)",
                        fontSize: "1.15rem",
                        fontWeight: 600,
                        color: "var(--text-primary)",
                        margin: 0,
                      }}
                    >
                      Sikalnayakanpet Kalamkari
                    </h3>
                    <Badge variant="terracotta" size="sm">
                      Craft Illustration
                    </Badge>
                  </div>
                  <p
                    style={{
                      fontSize: "0.85rem",
                      color: "var(--text-secondary)",
                      lineHeight: 1.55,
                      margin: 0,
                    }}
                  >
                    Illustration of traditional freehand drawing using a carved bamboo kalam and natural mordant.
                    Generated for visual context; not a historical photograph.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 2. PHILOSOPHY & EPISTEMIC FOUNDATION SECTION */}
      <section className="section-parchment" style={{ padding: "4.5rem 0" }}>
        <div className="app-container">
          <div style={{ maxWidth: "760px", marginBottom: "3rem" }}>
            <span className="editorial-kicker" style={{ marginBottom: "0.5rem" }}>
              Archive Philosophy
            </span>
            <h2
              style={{
                fontSize: "clamp(1.8rem, 3.2vw, 2.4rem)",
                fontWeight: 500,
                color: "var(--text-primary)",
                marginBottom: "1rem",
              }}
            >
              Living Knowledge Grounded in Artisan Authority
            </h2>
            <p style={{ fontSize: "1.05rem", lineHeight: 1.7, color: "var(--text-secondary)" }}>
              Traditional craft knowledge is neither generic folklore nor speculative description.
              It is an exacting, empirical body of wisdom practiced daily by master craftspeople.
              Kaivinai preserves that knowledge through three unbending principles:
            </p>
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))",
              gap: "2rem",
            }}
          >
            {/* Pillar 1 */}
            <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)" }}>
              <CardContent style={{ padding: "2rem" }}>
                <span
                  style={{
                    fontFamily: "var(--font-serif)",
                    fontSize: "2rem",
                    color: "var(--color-terracotta)",
                    fontWeight: 600,
                    display: "block",
                    marginBottom: "0.75rem",
                  }}
                >
                  01
                </span>
                <h3 style={{ fontSize: "1.25rem", marginBottom: "0.6rem", color: "var(--text-primary)" }}>
                  Artisan Authority
                </h3>
                <p style={{ fontSize: "0.925rem", color: "var(--text-secondary)", lineHeight: 1.65, margin: 0 }}>
                  Master practitioners remain the ultimate judges of how their methods are described.
                  No technique enters the permanent public catalogue without verified artisan review and approval.
                </p>
              </CardContent>
            </Card>

            {/* Pillar 2 */}
            <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)" }}>
              <CardContent style={{ padding: "2rem" }}>
                <span
                  style={{
                    fontFamily: "var(--font-serif)",
                    fontSize: "2rem",
                    color: "var(--color-forest)",
                    fontWeight: 600,
                    display: "block",
                    marginBottom: "0.75rem",
                  }}
                >
                  02
                </span>
                <h3 style={{ fontSize: "1.25rem", marginBottom: "0.6rem", color: "var(--text-primary)" }}>
                  Primary Evidence
                </h3>
                <p style={{ fontSize: "0.925rem", color: "var(--text-secondary)", lineHeight: 1.65, margin: 0 }}>
                  Every claim is tied directly to primary audiovisual recordings and workshop timecodes.
                  When recordings lack evidence on a question, the archive abstains honestly rather than inventing answers.
                </p>
              </CardContent>
            </Card>

            {/* Pillar 3 */}
            <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)" }}>
              <CardContent style={{ padding: "2rem" }}>
                <span
                  style={{
                    fontFamily: "var(--font-serif)",
                    fontSize: "2rem",
                    color: "var(--color-ochre)",
                    fontWeight: 600,
                    display: "block",
                    marginBottom: "0.75rem",
                  }}
                >
                  03
                </span>
                <h3 style={{ fontSize: "1.25rem", marginBottom: "0.6rem", color: "var(--text-primary)" }}>
                  Vernacular Fidelity
                </h3>
                <p style={{ fontSize: "0.925rem", color: "var(--text-secondary)", lineHeight: 1.65, margin: 0 }}>
                  Workshop idioms, colloquial Tamil terminology, and generational formulas are preserved
                  in their native script and pronunciation, connecting contemporary learners to genuine heritage.
                </p>
              </CardContent>
            </Card>
          </div>
        </div>
      </section>

      {/* 3. VISUALLY RICH CRAFT COLLECTION */}
      <section className="section-ivory" style={{ padding: "4.5rem 0" }}>
        <div className="app-container">
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "flex-end",
              marginBottom: "3rem",
              flexWrap: "wrap",
              gap: "1.5rem",
            }}
          >
            <div>
              <span className="editorial-kicker" style={{ marginBottom: "0.5rem" }}>
                Living Traditions
              </span>
              <h2
                style={{
                  fontSize: "clamp(1.8rem, 3.2vw, 2.4rem)",
                  fontWeight: 500,
                  color: "var(--text-primary)",
                  margin: 0,
                }}
              >
                Documented Craft Lineages
              </h2>
            </div>
            <Link href="/explore" style={{ textDecoration: "none" }}>
              <Button variant="outline" size="md">
                View all techniques in catalog →
              </Button>
            </Link>
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))",
              gap: "2.25rem",
            }}
          >
            {/* Craft Card 1: Kalamkari */}
            <Card hoverable style={{ backgroundColor: "var(--bg-surface)", display: "flex", flexDirection: "column" }}>
              <div className="editorial-framed-image" style={{ aspectRatio: "16/10" }}>
                <Image
                  src="/images/natural_dyes.jpg"
                  alt="Illustration showing natural dye preparation with myrobalan and iron mordants"
                  fill
                  sizes="(max-width: 768px) 100vw, 33vw"
                  style={{ objectFit: "cover" }}
                />
              </div>
              <CardContent style={{ padding: "1.5rem", flex: 1, display: "flex", flexDirection: "column" }}>
                <div style={{ display: "flex", gap: "0.5rem", marginBottom: "0.6rem" }}>
                  <Badge variant="terracotta" size="sm">Textiles & Dyes</Badge>
                  <Badge variant="default" size="sm">Thanjavur District</Badge>
                </div>
                <h3 style={{ fontSize: "1.35rem", marginBottom: "0.25rem", color: "var(--text-primary)" }}>
                  Sikalnayakanpet Kalamkari
                </h3>
                <span style={{ fontSize: "0.9rem", color: "var(--color-terracotta)", fontWeight: 500, fontFamily: "var(--font-serif)", marginBottom: "0.75rem" }}>
                  சீகநாயக்கன்பேட்டை கலம்சாரி
                </span>
                <p style={{ fontSize: "0.9rem", color: "var(--text-secondary)", lineHeight: 1.6, marginBottom: "1.25rem", flex: 1 }}>
                  Freehand drawing on river-washed cotton using carved bamboo kalam pens, natural myrobalan fruit mordants,
                  and 21-day fermented iron jaggery black dye.
                </p>
                <div style={{ borderTop: "1px solid var(--border-subtle)", paddingTop: "1rem" }}>
                  <Link href="/explore?craft=sikalnayakanpet_kalamkari" style={{ textDecoration: "none" }}>
                    <Button variant="secondary" size="sm" style={{ width: "100%" }}>
                      Explore Kalamkari Archive
                    </Button>
                  </Link>
                </div>
              </CardContent>
            </Card>

            {/* Craft Card 2: Swamimalai Bronze */}
            <Card hoverable style={{ backgroundColor: "var(--bg-surface)", display: "flex", flexDirection: "column" }}>
              <div className="editorial-framed-image" style={{ aspectRatio: "16/10" }}>
                <Image
                  src="/images/swamimalai_bronze.jpg"
                  alt="Illustration showing lost-wax bronze casting with Kaveri loam clay mold"
                  fill
                  sizes="(max-width: 768px) 100vw, 33vw"
                  style={{ objectFit: "cover" }}
                />
              </div>
              <CardContent style={{ padding: "1.5rem", flex: 1, display: "flex", flexDirection: "column" }}>
                <div style={{ display: "flex", gap: "0.5rem", marginBottom: "0.6rem" }}>
                  <Badge variant="emerald" size="sm">Metal Casting</Badge>
                  <Badge variant="default" size="sm">Kumbakonam Region</Badge>
                </div>
                <h3 style={{ fontSize: "1.35rem", marginBottom: "0.25rem", color: "var(--text-primary)" }}>
                  Swamimalai Bronze Casting
                </h3>
                <span style={{ fontSize: "0.9rem", color: "var(--color-forest)", fontWeight: 500, fontFamily: "var(--font-serif)", marginBottom: "0.75rem" }}>
                  சுவாமிமலை வெண்கலச் சிற்பங்கள்
                </span>
                <p style={{ fontSize: "0.9rem", color: "var(--text-secondary)", lineHeight: 1.6, marginBottom: "1.25rem", flex: 1 }}>
                  Centuries-old lost-wax process (Madhuchehishtavidhana) utilizing handmade beeswax models,
                  fine alluvial Kaveri river loam, and traditional crucible alloy melting.
                </p>
                <div style={{ borderTop: "1px solid var(--border-subtle)", paddingTop: "1rem" }}>
                  <Link href="/explore?craft=swamimalai_bronze" style={{ textDecoration: "none" }}>
                    <Button variant="secondary" size="sm" style={{ width: "100%" }}>
                      Explore Bronze Archive
                    </Button>
                  </Link>
                </div>
              </CardContent>
            </Card>

            {/* Craft Card 3: Thanjavur Art */}
            <Card hoverable style={{ backgroundColor: "var(--bg-surface)", display: "flex", flexDirection: "column" }}>
              <div className="editorial-framed-image" style={{ aspectRatio: "16/10" }}>
                <Image
                  src="/images/thanjavur_gold.jpg"
                  alt="Illustration showing embossed 22-carat gold leaf relief work on sacred art plate"
                  fill
                  sizes="(max-width: 768px) 100vw, 33vw"
                  style={{ objectFit: "cover" }}
                />
              </div>
              <CardContent style={{ padding: "1.5rem", flex: 1, display: "flex", flexDirection: "column" }}>
                <div style={{ display: "flex", gap: "0.5rem", marginBottom: "0.6rem" }}>
                  <Badge variant="ochre" size="sm">Gesso & Gold</Badge>
                  <Badge variant="default" size="sm">Thanjavur Enclave</Badge>
                </div>
                <h3 style={{ fontSize: "1.35rem", marginBottom: "0.25rem", color: "var(--text-primary)" }}>
                  Thanjavur Sacred Art
                </h3>
                <span style={{ fontSize: "0.9rem", color: "var(--color-ochre)", fontWeight: 500, fontFamily: "var(--font-serif)", marginBottom: "0.75rem" }}>
                  தஞ்சாவூர் கலைத்தட்டு & ஓவியம்
                </span>
                <p style={{ fontSize: "0.9rem", color: "var(--text-secondary)", lineHeight: 1.6, marginBottom: "1.25rem", flex: 1 }}>
                  Embossed sukkan chunnam gesso work, precious gemstone setting, and 22-carat gold foil overlay
                  applied to seasoned jackwood and brass art plates.
                </p>
                <div style={{ borderTop: "1px solid var(--border-subtle)", paddingTop: "1rem" }}>
                  <Link href="/explore?craft=thanjavur_painting" style={{ textDecoration: "none" }}>
                    <Button variant="secondary" size="sm" style={{ width: "100%" }}>
                      Explore Thanjavur Archive
                    </Button>
                  </Link>
                </div>
              </CardContent>
            </Card>
          </div>
        </div>
      </section>

      {/* 4. CONTRASTING DEMONSTRATION DISCOVERY SECTION */}
      <section className="section-forest" style={{ padding: "5rem 0" }}>
        <div className="app-container">
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 460px), 1fr))",
              gap: "3.5rem",
              alignItems: "center",
            }}
          >
            <div>
              <span
                style={{
                  fontSize: "0.78rem",
                  letterSpacing: "0.14em",
                  textTransform: "uppercase",
                  fontWeight: 600,
                  color: "var(--bg-canvas)",
                  opacity: 0.9,
                  display: "block",
                  marginBottom: "0.75rem",
                }}
              >
                Tactile Primary Evidence
              </span>
              <h2
                style={{
                  fontSize: "clamp(2rem, 3.8vw, 2.75rem)",
                  lineHeight: 1.18,
                  marginBottom: "1.25rem",
                  color: "#FFFFFF",
                }}
              >
                Watch demonstrations that reveal what words alone cannot convey.
              </h2>
              <p
                style={{
                  fontSize: "1.05rem",
                  lineHeight: 1.7,
                  color: "rgba(247, 242, 232, 0.9)",
                  marginBottom: "2rem",
                }}
              >
                How much pressure should be applied to a bamboo pen? How does clay sound when the mold is properly dried?
                Our video archive captures the micro-decisions and tactile nuances recorded directly in master workshops.
              </p>
              <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap" }}>
                <Link href="/player" style={{ textDecoration: "none" }}>
                  <Button variant="primary" size="lg">
                    Watch demonstrations
                  </Button>
                </Link>
                <Link href="/qa" style={{ textDecoration: "none" }}>
                  <Button variant="secondary" size="lg">
                    Inquire in Q&A space
                  </Button>
                </Link>
              </div>
            </div>

            <div
              style={{
                backgroundColor: "rgba(247, 242, 232, 0.08)",
                border: "1px solid rgba(247, 242, 232, 0.2)",
                padding: "2rem",
                borderRadius: "var(--radius-sm)",
              }}
            >
              <h3 style={{ color: "#FFFFFF", fontSize: "1.25rem", marginBottom: "1rem" }}>
                Grounded In Every Detail
              </h3>
              <ul
                style={{
                  listStyle: "none",
                  padding: 0,
                  margin: 0,
                  display: "grid",
                  gap: "1.25rem",
                  fontSize: "0.95rem",
                  color: "rgba(247, 242, 232, 0.88)",
                }}
              >
                <li style={{ display: "flex", gap: "0.75rem", alignItems: "flex-start" }}>
                  <span style={{ color: "var(--color-terracotta)", fontWeight: "bold" }}>✦</span>
                  <span><strong>Timestamped evidence segments:</strong> Jump directly to the relevant technique in each video.</span>
                </li>
                <li style={{ display: "flex", gap: "0.75rem", alignItems: "flex-start" }}>
                  <span style={{ color: "var(--color-terracotta)", fontWeight: "bold" }}>✦</span>
                  <span><strong>Vernacular spoken audio:</strong> Hear masters describe formulations in their workshop dialect.</span>
                </li>
                <li style={{ display: "flex", gap: "0.75rem", alignItems: "flex-start" }}>
                  <span style={{ color: "var(--color-terracotta)", fontWeight: "bold" }}>✦</span>
                  <span><strong>Strict abstention boundaries:</strong> If a method is unverified or sacred, the archive openly states so.</span>
                </li>
              </ul>
            </div>
          </div>
        </div>
      </section>

      {/* 5. ARTISAN INVITATION SECTION */}
      <section className="section-parchment" style={{ padding: "4.5rem 0" }}>
        <div className="app-container">
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 360px), 1fr))",
              gap: "2.5rem",
            }}
          >
            {/* Box 1: For Learners */}
            <div
              style={{
                padding: "2.5rem",
                borderRadius: "var(--radius-sm)",
                backgroundColor: "var(--bg-surface)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <Badge variant="forest" style={{ marginBottom: "1rem" }}>
                For Learners & Researchers
              </Badge>
              <h3
                style={{
                  fontSize: "1.65rem",
                  fontWeight: 600,
                  marginBottom: "1rem",
                  color: "var(--text-primary)",
                }}
              >
                Study living traditions with authentic nuance.
              </h3>
              <p style={{ fontSize: "0.95rem", color: "var(--text-secondary)", lineHeight: 1.65, marginBottom: "1.5rem" }}>
                Move past textbook summaries. Study verified craft lineages directly through the words, hand motions, and explanations of practicing artisans.
              </p>
              <ul style={{ paddingLeft: "1.2rem", fontSize: "0.9rem", color: "var(--text-secondary)", lineHeight: 1.8, marginBottom: "2rem" }}>
                <li>Watch demonstrations with close-up tactile camera angles.</li>
                <li>Search authentic vocabulary in native Tamil and English.</li>
                <li>Receive truthful answers tied directly to video and audio proof.</li>
              </ul>
              <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap" }}>
                <Link href="/explore" style={{ textDecoration: "none" }}>
                  <Button variant="primary">Explore crafts</Button>
                </Link>
                <Link href="/qa" style={{ textDecoration: "none" }}>
                  <Button variant="outline">Ask a question</Button>
                </Link>
              </div>
            </div>

            {/* Box 2: For Artisans */}
            <div
              style={{
                padding: "2.5rem",
                borderRadius: "var(--radius-sm)",
                backgroundColor: "var(--bg-surface)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <Badge variant="terracotta" style={{ marginBottom: "1rem" }}>
                For Master Artisans & Workshops
              </Badge>
              <h3
                style={{
                  fontSize: "1.65rem",
                  fontWeight: 600,
                  marginBottom: "1rem",
                  color: "var(--text-primary)",
                }}
              >
                Preserve your workshop&apos;s legacy.
              </h3>
              <p style={{ fontSize: "0.95rem", color: "var(--text-secondary)", lineHeight: 1.65, marginBottom: "1.5rem" }}>
                Contribute primary recordings of your methods, establish your rights, and remain the ultimate authority on how your knowledge is shared.
              </p>
              <ul style={{ paddingLeft: "1.2rem", fontSize: "0.9rem", color: "var(--text-secondary)", lineHeight: 1.8, marginBottom: "2rem" }}>
                <li>Upload workshop recordings with explicit consent and rights.</li>
                <li>Review and approve every technique before it enters the archive.</li>
                <li>Keep sacred formulations protected and workshop variations recognized.</li>
              </ul>
              <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap" }}>
                <Link href="/artisan" style={{ textDecoration: "none" }}>
                  <Button variant="secondary">Artisan Portal</Button>
                </Link>
                <Link href="/studio" style={{ textDecoration: "none" }}>
                  <Button variant="outline">Artisan Studio</Button>
                </Link>
                <Link href="/player" style={{ textDecoration: "none" }}>
                  <Button variant="ghost">Watch demonstrations →</Button>
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 6. DISCRETE ARCHIVE GATEWAY VERIFICATION SECTION */}
      <section className="section-ivory" style={{ padding: "3rem 0" }}>
        <div className="app-container" style={{ maxWidth: "700px", textAlign: "center" }}>
          <span className="editorial-kicker" style={{ display: "block", marginBottom: "0.5rem" }}>
            Archive Verification Gate
          </span>
          <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", marginBottom: "1rem" }}>
            Verify real-time authoritative connectivity to the Kaivinai FastAPI archive gateway.
          </p>
          <div style={{ display: "flex", justifyContent: "center", gap: "1rem", alignItems: "center" }}>
            <Button
              variant="outline"
              size="sm"
              onClick={testApiGateway}
              isLoading={isProbing}
            >
              Verify archive connection
            </Button>
          </div>

          {apiProbeResult && (
            <div style={{ marginTop: "1.25rem", textAlign: "left" }}>
              <Alert
                variant={
                  apiProbeResult.status === "success"
                    ? "success"
                    : apiProbeResult.status === "warning"
                    ? "warning"
                    : "error"
                }
                title="Archive Gateway Response"
              >
                <p style={{ margin: 0 }}>{apiProbeResult.message}</p>
                {Boolean(apiProbeResult.details) && (
                  <pre
                    style={{
                      marginTop: "0.5rem",
                      padding: "0.5rem",
                      backgroundColor: "rgba(0,0,0,0.04)",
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
    </div>
  );
}
