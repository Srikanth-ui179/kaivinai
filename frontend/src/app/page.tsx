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
  CardDescription,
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
    <div style={{ paddingBottom: "5rem" }}>
      {/* Editorial Hero Section */}
      <section
        style={{
          padding: "5rem 0 4.5rem 0",
          borderBottom: "1px solid var(--border-subtle)",
          background: "linear-gradient(180deg, #FDFCF9 0%, var(--bg-canvas) 100%)",
        }}
      >
        <div className="app-container">
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(360px, 1fr))",
              gap: "4rem",
              alignItems: "center",
            }}
          >
            {/* Left Column: Editorial Headline & Narrative */}
            <div>
              <div
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "0.6rem",
                  marginBottom: "1.5rem",
                }}
              >
                <Badge variant="terracotta">Living Cultural Heritage</Badge>
                <span style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>•</span>
                <span
                  style={{
                    fontSize: "0.825rem",
                    fontWeight: 600,
                    letterSpacing: "0.06em",
                    textTransform: "uppercase",
                    color: "var(--color-terracotta)",
                  }}
                >
                  Tamil Nadu Craft Traditions
                </span>
              </div>

              <h1
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "clamp(2.5rem, 5vw, 3.75rem)",
                  lineHeight: 1.12,
                  letterSpacing: "-0.01em",
                  marginBottom: "1.5rem",
                  color: "var(--text-primary)",
                  fontWeight: 600,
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
                  fontSize: "1.15rem",
                  lineHeight: 1.7,
                  color: "var(--text-secondary)",
                  marginBottom: "2.25rem",
                  maxWidth: "540px",
                }}
              >
                Discover traditional crafts through the people who practise them.
                Explore demonstrations, understand techniques, and keep generations of knowledge alive.
              </p>

              {/* Action Buttons */}
              <div
                style={{
                  display: "flex",
                  gap: "1rem",
                  flexWrap: "wrap",
                  alignItems: "center",
                  marginBottom: "2.5rem",
                }}
              >
                <Link href="/explore" style={{ textDecoration: "none" }}>
                  <Button variant="primary" size="lg">
                    Explore crafts
                  </Button>
                </Link>
                <Link href="/studio" style={{ textDecoration: "none" }}>
                  <Button variant="secondary" size="lg">
                    Share your knowledge
                  </Button>
                </Link>
                <Link href="/qa" style={{ textDecoration: "none" }}>
                  <Button variant="ghost" size="lg" style={{ color: "var(--color-terracotta)" }}>
                    Ask a question →
                  </Button>
                </Link>
              </div>

              {/* The Core Epistemic Rule Pill */}
              <div
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "0.75rem",
                  padding: "0.6rem 1.15rem",
                  borderRadius: "var(--radius-full)",
                  backgroundColor: "var(--bg-surface)",
                  border: "1px solid var(--border-strong)",
                  fontSize: "0.825rem",
                  color: "var(--text-secondary)",
                  boxShadow: "var(--shadow-sm)",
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

            {/* Right Column: Craft Illustration Showcase */}
            <div style={{ position: "relative" }}>
              <div
                style={{
                  position: "relative",
                  borderRadius: "var(--radius-md)",
                  overflow: "hidden",
                  boxShadow: "0 20px 40px -15px rgba(26, 25, 24, 0.15)",
                  border: "1px solid var(--border-subtle)",
                  backgroundColor: "var(--color-sand)",
                  aspectRatio: "4/3",
                }}
              >
                <Image
                  src="/images/hero_kalamkari.jpg"
                  alt="Illustration depicting traditional Kalamkari freehand drawing technique using a bamboo kalam pen"
                  fill
                  sizes="(max-width: 768px) 100vw, 50vw"
                  priority
                  style={{
                    objectFit: "cover",
                  }}
                />
                <div
                  style={{
                    position: "absolute",
                    inset: 0,
                    background:
                      "linear-gradient(180deg, rgba(26, 25, 24, 0) 60%, rgba(26, 25, 24, 0.75) 100%)",
                  }}
                />
                <div
                  style={{
                    position: "absolute",
                    bottom: "1.25rem",
                    left: "1.5rem",
                    right: "1.5rem",
                    color: "#ffffff",
                  }}
                >
                  <p
                    style={{
                      fontFamily: "var(--font-serif)",
                      fontSize: "1.1rem",
                      fontWeight: 500,
                      margin: 0,
                      textShadow: "0 2px 4px rgba(0,0,0,0.5)",
                    }}
                  >
                    Sikalnayakanpet Kalamkari
                  </p>
                  <p
                    style={{
                      fontSize: "0.8rem",
                      color: "rgba(255, 255, 255, 0.85)",
                      margin: "0.2rem 0 0 0",
                    }}
                  >
                    Illustration of traditional freehand drawing using a carved bamboo kalam and natural mordant
                  </p>
                </div>
              </div>

              {/* Floating Architectural Badge */}
              <div
                style={{
                  position: "absolute",
                  top: "-1rem",
                  right: "-1rem",
                  backgroundColor: "var(--bg-surface)",
                  border: "1px solid var(--border-subtle)",
                  borderRadius: "var(--radius-sm)",
                  padding: "0.75rem 1rem",
                  boxShadow: "var(--shadow-md)",
                  maxWidth: "220px",
                }}
                className="desktop-status"
              >
                <span
                  style={{
                    fontSize: "0.7rem",
                    textTransform: "uppercase",
                    letterSpacing: "0.06em",
                    color: "var(--color-terracotta)",
                    fontWeight: 600,
                    display: "block",
                  }}
                >
                  Digital Archive
                </span>
                <p style={{ fontSize: "0.8rem", margin: "0.25rem 0 0 0", color: "var(--text-primary)", fontWeight: 500 }}>
                  Preserving tacit motor memory, natural recipes, and living traditions.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 4 Guiding Principles / Ethos Section */}
      <section
        style={{
          padding: "5rem 0",
          backgroundColor: "var(--bg-surface)",
          borderBottom: "1px solid var(--border-subtle)",
        }}
      >
        <div className="app-container">
          <div style={{ textAlign: "center", maxWidth: "680px", margin: "0 auto 3.5rem auto" }}>
            <span
              style={{
                fontSize: "0.825rem",
                textTransform: "uppercase",
                letterSpacing: "0.08em",
                color: "var(--color-terracotta)",
                fontWeight: 600,
                display: "block",
                marginBottom: "0.5rem",
              }}
            >
              How Kaivinai Works
            </span>
            <h2
              style={{
                fontFamily: "var(--font-serif)",
                fontSize: "2.35rem",
                fontWeight: 600,
                marginBottom: "1rem",
                color: "var(--text-primary)",
              }}
            >
              Rooted in practice. Governed by artisans.
            </h2>
            <p style={{ fontSize: "1.05rem", color: "var(--text-secondary)", lineHeight: 1.6 }}>
              A respectful learning space built around firsthand workshop demonstrations, authentic vernacular terminology, and honest evidence limits.
            </p>
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 260px), 1fr))",
              gap: "2rem",
            }}
          >
            {/* Pillar 1 */}
            <div
              style={{
                padding: "2rem 1.75rem",
                backgroundColor: "var(--bg-canvas)",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-subtle)",
                transition: "border-color 0.2s ease, transform 0.2s ease",
              }}
            >
              <div
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "1.5rem",
                  color: "var(--color-terracotta)",
                  fontWeight: 600,
                  marginBottom: "0.75rem",
                }}
              >
                01
              </div>
              <h3
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "1.35rem",
                  fontWeight: 600,
                  marginBottom: "0.75rem",
                  color: "var(--text-primary)",
                }}
              >
                Generations of Knowledge
              </h3>
              <p style={{ fontSize: "0.925rem", color: "var(--text-secondary)", lineHeight: 1.65, margin: 0 }}>
                Traditional crafts carry knowledge passed down through generations, embodying tacit rhythm, touch, and intuition that words alone cannot capture.
              </p>
            </div>

            {/* Pillar 2 */}
            <div
              style={{
                padding: "2rem 1.75rem",
                backgroundColor: "var(--bg-canvas)",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-subtle)",
                transition: "border-color 0.2s ease, transform 0.2s ease",
              }}
            >
              <div
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "1.5rem",
                  color: "var(--color-terracotta)",
                  fontWeight: 600,
                  marginBottom: "0.75rem",
                }}
              >
                02
              </div>
              <h3
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "1.35rem",
                  fontWeight: 600,
                  marginBottom: "0.75rem",
                  color: "var(--text-primary)",
                }}
              >
                Artisans as the Authority
              </h3>
              <p style={{ fontSize: "0.925rem", color: "var(--text-secondary)", lineHeight: 1.65, margin: 0 }}>
                Practicing craftspeople remain the sole authority on their lineage. No technique is published or claimed without verified artisan approval.
              </p>
            </div>

            {/* Pillar 3 */}
            <div
              style={{
                padding: "2rem 1.75rem",
                backgroundColor: "var(--bg-canvas)",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-subtle)",
                transition: "border-color 0.2s ease, transform 0.2s ease",
              }}
            >
              <div
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "1.5rem",
                  color: "var(--color-terracotta)",
                  fontWeight: 600,
                  marginBottom: "0.75rem",
                }}
              >
                03
              </div>
              <h3
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "1.35rem",
                  fontWeight: 600,
                  marginBottom: "0.75rem",
                  color: "var(--text-primary)",
                }}
              >
                Real Demonstrations
              </h3>
              <p style={{ fontSize: "0.925rem", color: "var(--text-secondary)", lineHeight: 1.65, margin: 0 }}>
                Learners explore step-by-step techniques documented at the workbench. See how natural dyes are fermented, clays are kneaded, and metals are poured.
              </p>
            </div>

            {/* Pillar 4 */}
            <div
              style={{
                padding: "2rem 1.75rem",
                backgroundColor: "var(--bg-canvas)",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-subtle)",
                transition: "border-color 0.2s ease, transform 0.2s ease",
              }}
            >
              <div
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "1.5rem",
                  color: "var(--color-terracotta)",
                  fontWeight: 600,
                  marginBottom: "0.75rem",
                }}
              >
                04
              </div>
              <h3
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "1.35rem",
                  fontWeight: 600,
                  marginBottom: "0.75rem",
                  color: "var(--text-primary)",
                }}
              >
                Honest Answers
              </h3>
              <p style={{ fontSize: "0.925rem", color: "var(--text-secondary)", lineHeight: 1.65, margin: 0 }}>
                When you ask questions, answers must not claim more than the available evidence supports. If evidence is missing, we acknowledge the limit openly.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Featured Craft Traditions Showcase */}
      <section
        id="traditions"
        style={{
          padding: "5rem 0",
          backgroundColor: "var(--bg-canvas)",
          borderBottom: "1px solid var(--border-subtle)",
        }}
      >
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
              <span
                style={{
                  fontSize: "0.825rem",
                  textTransform: "uppercase",
                  letterSpacing: "0.08em",
                  color: "var(--color-terracotta)",
                  fontWeight: 600,
                  display: "block",
                  marginBottom: "0.5rem",
                }}
              >
                Digital Heritage Archive
              </span>
              <h2
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "2.35rem",
                  fontWeight: 600,
                  color: "var(--text-primary)",
                  margin: 0,
                }}
              >
                Living Craft Traditions
              </h2>
            </div>
            <Link href="/explore" style={{ textDecoration: "none" }}>
              <Button variant="outline" size="sm">
                View all documented traditions →
              </Button>
            </Link>
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 320px), 1fr))",
              gap: "2.5rem",
            }}
          >
            {/* Tradition 1: Sikalnayakanpet Kalamkari */}
            <div
              style={{
                backgroundColor: "var(--bg-surface)",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-subtle)",
                overflow: "hidden",
                display: "flex",
                flexDirection: "column",
                boxShadow: "var(--shadow-sm)",
              }}
            >
              <div style={{ position: "relative", width: "100%", height: "240px", backgroundColor: "var(--color-sand)" }}>
                <Image
                  src="/images/hero_kalamkari.jpg"
                  alt="Illustration depicting traditional Kalamkari freehand drawing with a bamboo kalam"
                  fill
                  sizes="(max-width: 768px) 100vw, 33vw"
                  style={{ objectFit: "cover" }}
                />
                <div
                  style={{
                    position: "absolute",
                    top: "1rem",
                    left: "1rem",
                    display: "flex",
                    gap: "0.4rem",
                  }}
                >
                  <Badge variant="terracotta" size="sm">
                    Thanjavur District
                  </Badge>
                  <Badge variant="default" size="sm">
                    GI Registered
                  </Badge>
                </div>
              </div>
              <div style={{ padding: "1.75rem", display: "flex", flexDirection: "column", flex: 1 }}>
                <div style={{ marginBottom: "0.5rem" }}>
                  <h3
                    style={{
                      fontFamily: "var(--font-serif)",
                      fontSize: "1.45rem",
                      fontWeight: 600,
                      color: "var(--text-primary)",
                      margin: "0 0 0.25rem 0",
                    }}
                  >
                    Sikalnayakanpet Kalamkari
                  </h3>
                  <span
                    style={{
                      fontSize: "0.875rem",
                      color: "var(--color-terracotta)",
                      fontFamily: "var(--font-serif)",
                    }}
                  >
                    சிக்கல்நாயக்கன்பேட்டை கலம்சாரி மரபு
                  </span>
                </div>
                <p style={{ fontSize: "0.925rem", color: "var(--text-secondary)", lineHeight: 1.6, marginBottom: "1.25rem" }}>
                  Distinctive freehand cloth drawing using hand-carved bamboo pens (<em>kalam</em>), fermented iron mordants (<em>kasim</em>), myrobalan nut tannins, and river mineral washes.
                </p>
                <div
                  style={{
                    marginTop: "auto",
                    paddingTop: "1rem",
                    borderTop: "1px solid var(--border-subtle)",
                  }}
                >
                  <span
                    style={{
                      fontSize: "0.75rem",
                      textTransform: "uppercase",
                      letterSpacing: "0.06em",
                      color: "var(--text-muted)",
                      display: "block",
                      marginBottom: "0.5rem",
                    }}
                  >
                    Traditional Vocabulary
                  </span>
                  <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap", marginBottom: "1.25rem" }}>
                    <Badge variant="default" size="sm">கலம் (kalam)</Badge>
                    <Badge variant="default" size="sm">காசிம் (kasim)</Badge>
                    <Badge variant="default" size="sm">கரிசல் (karisal)</Badge>
                  </div>
                  <Link
                    href="/explore?craft=sikalnayakanpet_kalamkari"
                    style={{ textDecoration: "none" }}
                  >
                    <Button variant="secondary" size="sm" style={{ width: "100%" }}>
                      Explore Kalamkari records →
                    </Button>
                  </Link>
                </div>
              </div>
            </div>

            {/* Tradition 2: Swamimalai Bronze Casting */}
            <div
              style={{
                backgroundColor: "var(--bg-surface)",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-subtle)",
                overflow: "hidden",
                display: "flex",
                flexDirection: "column",
                boxShadow: "var(--shadow-sm)",
              }}
            >
              <div style={{ position: "relative", width: "100%", height: "240px", backgroundColor: "var(--color-sand)" }}>
                <Image
                  src="/images/swamimalai_bronze.jpg"
                  alt="Illustration depicting classical lost-wax bronze casting technique"
                  fill
                  sizes="(max-width: 768px) 100vw, 33vw"
                  style={{ objectFit: "cover" }}
                />
                <div
                  style={{
                    position: "absolute",
                    top: "1rem",
                    left: "1rem",
                    display: "flex",
                    gap: "0.4rem",
                  }}
                >
                  <Badge variant="ochre" size="sm">
                    Kaveri Basin
                  </Badge>
                  <Badge variant="default" size="sm">
                    Chola Lineage
                  </Badge>
                </div>
              </div>
              <div style={{ padding: "1.75rem", display: "flex", flexDirection: "column", flex: 1 }}>
                <div style={{ marginBottom: "0.5rem" }}>
                  <h3
                    style={{
                      fontFamily: "var(--font-serif)",
                      fontSize: "1.45rem",
                      fontWeight: 600,
                      color: "var(--text-primary)",
                      margin: "0 0 0.25rem 0",
                    }}
                  >
                    Swamimalai Bronze Casting
                  </h3>
                  <span
                    style={{
                      fontSize: "0.875rem",
                      color: "var(--color-terracotta)",
                      fontFamily: "var(--font-serif)",
                    }}
                  >
                    சுவாமிமலை வெண்கலச் சிற்பக்கலை
                  </span>
                </div>
                <p style={{ fontSize: "0.925rem", color: "var(--text-secondary)", lineHeight: 1.6, marginBottom: "1.25rem" }}>
                  Centuries-old lost-wax bronze casting (<em>madhuchishtavidhana</em>) utilizing alluvial Kaveri loam, natural beeswax modeling, and millennia-old metallurgical proportions.
                </p>
                <div
                  style={{
                    marginTop: "auto",
                    paddingTop: "1rem",
                    borderTop: "1px solid var(--border-subtle)",
                  }}
                >
                  <span
                    style={{
                      fontSize: "0.75rem",
                      textTransform: "uppercase",
                      letterSpacing: "0.06em",
                      color: "var(--text-muted)",
                      display: "block",
                      marginBottom: "0.5rem",
                    }}
                  >
                    Traditional Vocabulary
                  </span>
                  <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap", marginBottom: "1.25rem" }}>
                    <Badge variant="default" size="sm">மெழுகு (melugu)</Badge>
                    <Badge variant="default" size="sm">வண்டல் மண் (vandal mann)</Badge>
                    <Badge variant="default" size="sm">கருவண்டு (karuvandu)</Badge>
                  </div>
                  <Link
                    href="/explore?craft=swamimalai_bronze"
                    style={{ textDecoration: "none" }}
                  >
                    <Button variant="secondary" size="sm" style={{ width: "100%" }}>
                      Explore Bronze records →
                    </Button>
                  </Link>
                </div>
              </div>
            </div>

            {/* Tradition 3: Thanjavur Sacred Art */}
            <div
              style={{
                backgroundColor: "var(--bg-surface)",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-subtle)",
                overflow: "hidden",
                display: "flex",
                flexDirection: "column",
                boxShadow: "var(--shadow-sm)",
              }}
            >
              <div style={{ position: "relative", width: "100%", height: "240px", backgroundColor: "var(--color-sand)" }}>
                <Image
                  src="/images/thanjavur_gold.jpg"
                  alt="Illustration depicting traditional gold foil relief work in Thanjavur art"
                  fill
                  sizes="(max-width: 768px) 100vw, 33vw"
                  style={{ objectFit: "cover" }}
                />
                <div
                  style={{
                    position: "absolute",
                    top: "1rem",
                    left: "1rem",
                    display: "flex",
                    gap: "0.4rem",
                  }}
                >
                  <Badge variant="ochre" size="sm">
                    Thanjavur Royal Court
                  </Badge>
                  <Badge variant="default" size="sm">
                    GI Registered
                  </Badge>
                </div>
              </div>
              <div style={{ padding: "1.75rem", display: "flex", flexDirection: "column", flex: 1 }}>
                <div style={{ marginBottom: "0.5rem" }}>
                  <h3
                    style={{
                      fontFamily: "var(--font-serif)",
                      fontSize: "1.45rem",
                      fontWeight: 600,
                      color: "var(--text-primary)",
                      margin: "0 0 0.25rem 0",
                    }}
                  >
                    Thanjavur Sacred Art
                  </h3>
                  <span
                    style={{
                      fontSize: "0.875rem",
                      color: "var(--color-terracotta)",
                      fontFamily: "var(--font-serif)",
                    }}
                  >
                    தஞ்சாவூர் கலைத்தட்டு & ஓவியம்
                  </span>
                </div>
                <p style={{ fontSize: "0.925rem", color: "var(--text-secondary)", lineHeight: 1.6, marginBottom: "1.25rem" }}>
                  Intricate gesso relief layered with pure 22-carat gold foil, precious stone settings, and traditional art plates crafted with brass, silver, and copper repoussé work.
                </p>
                <div
                  style={{
                    marginTop: "auto",
                    paddingTop: "1rem",
                    borderTop: "1px solid var(--border-subtle)",
                  }}
                >
                  <span
                    style={{
                      fontSize: "0.75rem",
                      textTransform: "uppercase",
                      letterSpacing: "0.06em",
                      color: "var(--text-muted)",
                      display: "block",
                      marginBottom: "0.5rem",
                    }}
                  >
                    Traditional Vocabulary
                  </span>
                  <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap", marginBottom: "1.25rem" }}>
                    <Badge variant="default" size="sm">தங்கத் தகடு (gold foil)</Badge>
                    <Badge variant="default" size="sm">சுண்ணாம்பு பூச்சு (gesso)</Badge>
                    <Badge variant="default" size="sm">கலைத்தட்டு (art plate)</Badge>
                  </div>
                  <Link
                    href="/explore?craft=thanjavur_painting"
                    style={{ textDecoration: "none" }}
                  >
                    <Button variant="secondary" size="sm" style={{ width: "100%" }}>
                      Explore Thanjavur records →
                    </Button>
                  </Link>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Editorial Feature: Workbench Material Preparation */}
      <section
        style={{
          padding: "5rem 0",
          backgroundColor: "var(--bg-canvas)",
          borderBottom: "1px solid var(--border-subtle)",
        }}
      >
        <div className="app-container">
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 420px), 1fr))",
              gap: "3.5rem",
              alignItems: "center",
            }}
          >
            <div style={{ position: "relative" }}>
              <div
                style={{
                  position: "relative",
                  borderRadius: "var(--radius-sm)",
                  overflow: "hidden",
                  boxShadow: "var(--shadow-editorial)",
                  border: "1px solid var(--border-subtle)",
                  aspectRatio: "4/3",
                  backgroundColor: "var(--color-sand)",
                }}
              >
                <Image
                  src="/images/natural_dyes.jpg"
                  alt="Illustration depicting traditional extraction and boiling of botanical dyes"
                  fill
                  sizes="(max-width: 768px) 100vw, 50vw"
                  style={{ objectFit: "cover" }}
                />
                <div
                  style={{
                    position: "absolute",
                    inset: 0,
                    background:
                      "linear-gradient(180deg, rgba(26, 25, 24, 0) 60%, rgba(26, 25, 24, 0.75) 100%)",
                  }}
                />
                <div
                  style={{
                    position: "absolute",
                    bottom: "1.25rem",
                    left: "1.5rem",
                    right: "1.5rem",
                    color: "#ffffff",
                  }}
                >
                  <p
                    style={{
                      fontFamily: "var(--font-serif)",
                      fontSize: "1.05rem",
                      fontWeight: 500,
                      margin: 0,
                      textShadow: "0 2px 4px rgba(0,0,0,0.5)",
                    }}
                  >
                    Botanical Formulations & Mordant Boiling
                  </p>
                  <p
                    style={{
                      fontSize: "0.8rem",
                      color: "rgba(255, 255, 255, 0.85)",
                      margin: "0.2rem 0 0 0",
                    }}
                  >
                    Illustration depicting traditional boiling of natural plant matter and mineral mordants
                  </p>
                </div>
              </div>
            </div>

            <div>
              <span
                style={{
                  fontSize: "0.825rem",
                  textTransform: "uppercase",
                  letterSpacing: "0.08em",
                  color: "var(--color-terracotta)",
                  fontWeight: 600,
                  display: "block",
                  marginBottom: "0.5rem",
                }}
              >
                Workshop Chemistry
              </span>
              <h2
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "2.35rem",
                  fontWeight: 600,
                  color: "var(--text-primary)",
                  marginBottom: "0.75rem",
                }}
              >
                Material Preparation & Natural Fermentation
              </h2>
              <span
                style={{
                  fontSize: "0.95rem",
                  color: "var(--color-terracotta)",
                  fontFamily: "var(--font-serif)",
                  display: "block",
                  marginBottom: "1.25rem",
                }}
              >
                இயற்கை சாய தயாரிப்பு மற்றும் நொதித்தல் முறை
              </span>
              <p
                style={{
                  fontSize: "0.975rem",
                  color: "var(--text-secondary)",
                  lineHeight: 1.7,
                  marginBottom: "1.25rem",
                }}
              >
                Traditional craft mastery begins well before drawing or casting. Artisans cultivate fermented jaggery and rusty iron scrap in earthen jars to yield deep black mordant, boil powdered madder roots in copper vats for crimson tones, and treat unbleached cotton with buffalo milk and myrobalan nut tannins.
              </p>
              <p
                style={{
                  fontSize: "0.925rem",
                  color: "var(--text-muted)",
                  lineHeight: 1.65,
                  marginBottom: "2rem",
                }}
              >
                The digital archive records these chemical formulations, boiling temperatures, and resting intervals directly from artisan demonstrations, preserving essential technical steps alongside finished works.
              </p>
              <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap" }}>
                <Link href="/explore?q=dye" style={{ textDecoration: "none" }}>
                  <Button variant="primary" size="sm">
                    Explore dye preparation records →
                  </Button>
                </Link>
                <Link href="/qa?q=How+is+the+black+outline+dye+prepared" style={{ textDecoration: "none" }}>
                  <Button variant="outline" size="sm">
                    Inquire about natural mordants
                  </Button>
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Two Learning Spaces: For Learners & For Artisans */}
      <section
        style={{
          padding: "5rem 0",
          backgroundColor: "var(--bg-surface)",
          borderBottom: "1px solid var(--border-subtle)",
        }}
      >
        <div className="app-container">
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 320px), 1fr))",
              gap: "3rem",
            }}
          >
            {/* Box 1: For Learners */}
            <div
              style={{
                padding: "2.5rem",
                borderRadius: "var(--radius-sm)",
                backgroundColor: "var(--bg-canvas)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <Badge variant="terracotta" style={{ marginBottom: "1rem" }}>
                For Learners & Researchers
              </Badge>
              <h3
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "1.75rem",
                  fontWeight: 600,
                  marginBottom: "1rem",
                  color: "var(--text-primary)",
                }}
              >
                Learn directly from the source.
              </h3>
              <p style={{ fontSize: "0.95rem", color: "var(--text-secondary)", lineHeight: 1.65, marginBottom: "1.5rem" }}>
                Explore traditional techniques, watch timestamped recordings from workshops, and ask questions about tools, steps, and natural recipes.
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
                backgroundColor: "var(--bg-canvas)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <Badge variant="ochre" style={{ marginBottom: "1rem" }}>
                For Master Artisans & Workshops
              </Badge>
              <h3
                style={{
                  fontFamily: "var(--font-serif)",
                  fontSize: "1.75rem",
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
                <Link href="/studio" style={{ textDecoration: "none" }}>
                  <Button variant="secondary">Artisan Studio</Button>
                </Link>
                <Link href="/player" style={{ textDecoration: "none" }}>
                  <Button variant="ghost">Watch demonstrations →</Button>
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Discrete Archive Gateway Status Section (Preserves Verification Probe) */}
      <section style={{ padding: "3rem 0" }}>
        <div className="app-container" style={{ maxWidth: "700px", textAlign: "center" }}>
          <span style={{ fontSize: "0.8rem", color: "var(--text-muted)", display: "block", marginBottom: "0.75rem" }}>
            Archive System Verification
          </span>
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
