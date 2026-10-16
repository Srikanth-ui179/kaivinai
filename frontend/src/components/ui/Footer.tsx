import React from "react";

export function Footer() {
  return (
    <footer
      style={{
        backgroundColor: "var(--bg-surface)",
        borderTop: "1px solid var(--border-subtle)",
        padding: "3rem 0 2rem 0",
        marginTop: "auto",
      }}
    >
      <div className="app-container">
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))",
            gap: "2.5rem",
            marginBottom: "2.5rem",
          }}
        >
          {/* Column 1: Epistemic Charter */}
          <div>
            <div style={{ display: "flex", alignItems: "baseline", gap: "0.5rem", marginBottom: "0.5rem" }}>
              <span style={{ fontSize: "1.1rem", fontWeight: 700, color: "var(--text-primary)" }}>
                Kaivinai
              </span>
              <span style={{ fontSize: "0.9rem", color: "var(--color-terracotta)", fontWeight: 600 }}>
                கைவினை
              </span>
            </div>
            <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", marginBottom: "1rem" }}>
              Preserving living heritage traditions of Tamil Nadu through evidence-grounded provenance, vernacular fidelity, and artisan intellectual sovereignty.
            </p>
            <div
              style={{
                padding: "0.75rem 1rem",
                borderRadius: "var(--radius-md)",
                backgroundColor: "var(--bg-surface-subtle)",
                border: "1px solid var(--border-subtle)",
                fontSize: "0.8rem",
                color: "var(--text-muted)",
              }}
            >
              <strong style={{ color: "var(--text-primary)" }}>Constitutional Rule:</strong>
              <br />
              Artisan = Source of Truth.
              <br />
              AI = Supporting Intelligence.
              <br />
              Evidence = Basis for Claims.
            </div>
          </div>

          {/* Column 2: Reference Craft Exemplars */}
          <div>
            <h4 style={{ fontSize: "0.95rem", fontWeight: 600, marginBottom: "0.75rem" }}>
              Living Craft Traditions
            </h4>
            <ul style={{ listStyle: "none", padding: 0, margin: 0, fontSize: "0.85rem" }}>
              <li style={{ marginBottom: "0.5rem" }}>
                <span style={{ fontWeight: 600, color: "var(--text-primary)" }}>Sikalnayakanpet Kalamkari</span>
                <span style={{ display: "block", color: "var(--text-muted)", fontSize: "0.75rem" }}>
                  Natural Kasim mordanting, bamboo kalam drawing, river-washed cloth preparation
                </span>
              </li>
              <li style={{ marginBottom: "0.5rem" }}>
                <span style={{ fontWeight: 600, color: "var(--text-primary)" }}>Thanjavur Art & Metalcraft</span>
                <span style={{ display: "block", color: "var(--text-muted)", fontSize: "0.75rem" }}>
                  Swamimalai lost-wax bronze casting, wood carving, and gold-foil iconography
                </span>
              </li>
            </ul>
          </div>

          {/* Column 3: Trust & Governance */}
          <div>
            <h4 style={{ fontSize: "0.95rem", fontWeight: 600, marginBottom: "0.75rem" }}>
              Epistemic Trust & Governance
            </h4>
            <ul style={{ listStyle: "none", padding: 0, margin: 0, fontSize: "0.85rem", color: "var(--text-secondary)" }}>
              <li style={{ marginBottom: "0.4rem" }}>• Zero unverified AI knowledge generation</li>
              <li style={{ marginBottom: "0.4rem" }}>• Modality-aware physical anchor verification</li>
              <li style={{ marginBottom: "0.4rem" }}>• Language-neutral vernacular terminology preservation</li>
              <li style={{ marginBottom: "0.4rem" }}>• Mandatory master artisan canonical sign-off</li>
              <li style={{ marginBottom: "0.4rem" }}>• First-class domain abstention on missing evidence</li>
            </ul>
          </div>
        </div>

        {/* Bottom bar */}
        <div
          style={{
            borderTop: "1px solid var(--border-subtle)",
            paddingTop: "1.5rem",
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "1rem",
            fontSize: "0.8rem",
            color: "var(--text-muted)",
          }}
        >
          <p style={{ margin: 0 }}>
            © {new Date().getFullYear()} Kaivinai Platform. Preserving indigenous craft traditions.
          </p>
          <p style={{ margin: 0 }}>
            Stage 26 Untrusted Presentation Shell & Typed Wire Boundary
          </p>
        </div>
      </div>
    </footer>
  );
}
