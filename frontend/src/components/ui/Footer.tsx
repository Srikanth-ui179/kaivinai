import React from "react";
import Link from "next/link";
import { WovenMark } from "./WovenMark";

export function Footer() {
  return (
    <footer
      style={{
        backgroundColor: "var(--bg-parchment)",
        borderTop: "1px solid var(--border-subtle)",
        padding: "3.5rem 0 2rem 0",
        marginTop: "auto",
      }}
    >
      <div className="app-container">
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 280px), 1fr))",
            gap: "3rem",
            marginBottom: "3rem",
          }}
        >
          {/* Column 1: Archival Purpose */}
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", marginBottom: "0.75rem" }}>
              <WovenMark size={28} />
              <div style={{ display: "flex", alignItems: "baseline", gap: "0.45rem" }}>
                <span
                  style={{
                    fontFamily: "var(--font-serif)",
                    fontSize: "1.45rem",
                    fontWeight: 600,
                    color: "var(--text-primary)",
                    letterSpacing: "-0.01em",
                  }}
                >
                  Kaivinai
                </span>
                <span
                  style={{
                    fontFamily: "var(--font-serif)",
                    fontSize: "0.85rem",
                    color: "var(--color-terracotta)",
                    fontWeight: 500,
                  }}
                >
                  கைவினை
                </span>
              </div>
            </div>
            <p
              style={{
                fontSize: "0.925rem",
                lineHeight: 1.65,
                color: "var(--text-secondary)",
                marginBottom: "1.25rem",
                maxWidth: "380px",
              }}
            >
              A digital archive and learning space dedicated to preserving the living craft traditions
              of Tamil Nadu through firsthand master recordings, vernacular terminology, and artisan authority.
            </p>
            <div
              style={{
                padding: "1rem 1.25rem",
                borderRadius: "var(--radius-sm)",
                backgroundColor: "var(--bg-canvas)",
                border: "1px solid var(--border-subtle)",
                fontSize: "0.85rem",
                color: "var(--text-secondary)",
                lineHeight: 1.6,
              }}
            >
              <strong style={{ color: "var(--text-primary)", display: "block", marginBottom: "0.25rem" }}>
                Our Core Principle
              </strong>
              Artisans remain the sole authority on their craft. Every technique and explanation is grounded in authentic demonstrations.
            </div>
          </div>

          {/* Column 2: Documented Traditions */}
          <div>
            <h4
              style={{
                fontFamily: "var(--font-serif)",
                fontSize: "1.2rem",
                fontWeight: 600,
                color: "var(--text-primary)",
                marginBottom: "1.25rem",
                letterSpacing: "0.01em",
              }}
            >
              Living Traditions
            </h4>
            <ul style={{ listStyle: "none", padding: 0, margin: 0, fontSize: "0.9rem" }}>
              <li style={{ marginBottom: "1rem" }}>
                <Link
                  href="/explore?craft=sikalnayakanpet_kalamkari"
                  style={{ textDecoration: "none", color: "inherit" }}
                >
                  <span style={{ fontWeight: 600, color: "var(--text-primary)", display: "block" }}>
                    Sikalnayakanpet Kalamkari
                  </span>
                  <span style={{ color: "var(--text-muted)", fontSize: "0.8rem", lineHeight: 1.5 }}>
                    Freehand drawing with bamboo pens, fermented iron mordants, and river-washed cotton.
                  </span>
                </Link>
              </li>
              <li style={{ marginBottom: "1rem" }}>
                <Link
                  href="/explore?craft=swamimalai_bronze"
                  style={{ textDecoration: "none", color: "inherit" }}
                >
                  <span style={{ fontWeight: 600, color: "var(--text-primary)", display: "block" }}>
                    Swamimalai Bronze Casting
                  </span>
                  <span style={{ color: "var(--text-muted)", fontSize: "0.8rem", lineHeight: 1.5 }}>
                    Centuries-old lost-wax technique utilizing alluvial Kaveri loam and beeswax modeling.
                  </span>
                </Link>
              </li>
              <li style={{ marginBottom: "1rem" }}>
                <Link
                  href="/explore?craft=thanjavur_painting"
                  style={{ textDecoration: "none", color: "inherit" }}
                >
                  <span style={{ fontWeight: 600, color: "var(--text-primary)", display: "block" }}>
                    Thanjavur Sacred Art
                  </span>
                  <span style={{ color: "var(--text-muted)", fontSize: "0.8rem", lineHeight: 1.5 }}>
                    Embossed gesso relief work with 22-carat gold foil and traditional art plates.
                  </span>
                </Link>
              </li>
              <li>
                <Link
                  href="/explore?craft=kanchipuram_silk"
                  style={{ textDecoration: "none", color: "inherit" }}
                >
                  <span style={{ fontWeight: 600, color: "var(--text-primary)", display: "block" }}>
                    Kanchipuram Silk Weaving
                  </span>
                  <span style={{ color: "var(--text-muted)", fontSize: "0.8rem", lineHeight: 1.5 }}>
                    Pure mulberry silk handloom weaving with pure gold zari, korvai borders, and petni pallu.
                  </span>
                </Link>
              </li>
            </ul>
          </div>

          {/* Column 3: The Archive's Commitments */}
          <div>
            <h4
              style={{
                fontFamily: "var(--font-serif)",
                fontSize: "1.2rem",
                fontWeight: 600,
                color: "var(--text-primary)",
                marginBottom: "1.25rem",
                letterSpacing: "0.01em",
              }}
            >
              Ethical Commitments
            </h4>
            <ul
              style={{
                listStyle: "none",
                padding: 0,
                margin: 0,
                fontSize: "0.875rem",
                color: "var(--text-secondary)",
                lineHeight: 1.7,
              }}
            >
              <li style={{ marginBottom: "0.5rem" }}>
                • <strong>Generational Knowledge:</strong> Preserving tacit craft lineage passed hand to hand.
              </li>
              <li style={{ marginBottom: "0.5rem" }}>
                • <strong>Artisan Authority:</strong> Practicing craftspeople govern how their knowledge is represented.
              </li>
              <li style={{ marginBottom: "0.5rem" }}>
                • <strong>Grounded Demonstrations:</strong> Explanations cite verified workshop recordings.
              </li>
              <li style={{ marginBottom: "0.5rem" }}>
                • <strong>Honest Limits:</strong> When recordings lack evidence, we state so openly.
              </li>
              <li style={{ marginBottom: "0.5rem" }}>
                • <strong>Vernacular Fidelity:</strong> Preserving Tamil terms in native script and dialect.
              </li>
            </ul>
          </div>
        </div>

        {/* Bottom bar */}
        <div
          style={{
            borderTop: "1px solid var(--border-subtle)",
            paddingTop: "1.75rem",
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "1rem",
            fontSize: "0.825rem",
            color: "var(--text-muted)",
          }}
        >
          <p style={{ margin: 0 }}>
            © {new Date().getFullYear()} Kaivinai. Preserving traditional craft knowledge with care and respect.
          </p>
          <div style={{ display: "flex", gap: "1.5rem" }}>
            <Link href="/explore" style={{ color: "inherit", textDecoration: "none" }}>
              Explore Crafts
            </Link>
            <Link href="/player" style={{ color: "inherit", textDecoration: "none" }}>
              Demonstrations
            </Link>
            <Link href="/qa" style={{ color: "inherit", textDecoration: "none" }}>
              Questions & Answers
            </Link>
            <Link href="/artisan" style={{ color: "inherit", textDecoration: "none" }}>
              Artisan Portal
            </Link>
            <Link href="/studio" style={{ color: "inherit", textDecoration: "none" }}>
              Artisan Studio
            </Link>
          </div>
        </div>
      </div>
    </footer>
  );
}
