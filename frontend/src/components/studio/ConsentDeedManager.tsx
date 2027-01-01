"use client";

import React, { useCallback, useEffect, useState } from "react";
import { apiClient, KaivinaiAPIError } from "../../lib/api";
import {
  AccessScope,
  ConsentDeedResponse,
  UsageRights,
} from "../../lib/types";
import { Alert, Badge, Button, Card, CardContent, CardHeader, CardTitle, Select } from "../ui";

const TRADITION_OPTIONS = [
  { label: "Sikalnayakanpet Kalamkari", value: "0192a000-0000-7000-8000-000000000004" },
  { label: "Thanjavur Traditional Craft", value: "0192a000-0000-7000-8000-000000000001" },
  { label: "Swamimalai Bronze Casting", value: "0192a000-0000-7000-8000-000000000002" },
  { label: "Traditional Wood Carving", value: "0192a000-0000-7000-8000-000000000003" },
  { label: "Kanchipuram Silk Weaving", value: "0192a000-0000-7000-8000-000000000005" },
];

export interface ConsentDeedManagerProps {
  userRole?: string;
  selectedDeedId?: string;
  onSelectDeed?: (deedId: string, artisanId?: string) => void;
  onUseDeedInUploader?: (deedId: string, artisanId?: string) => void;
}

export function ConsentDeedManager({
  userRole,
  selectedDeedId,
  onSelectDeed,
  onUseDeedInUploader,
}: ConsentDeedManagerProps) {
  const canCreateOrRevoke = userRole === "ARTISAN" || userRole === "ADMIN";
  const [deeds, setDeeds] = useState<ConsentDeedResponse[]>([]);
  const [artisanId, setArtisanId] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [includeRevoked, setIncludeRevoked] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [createdDeedId, setCreatedDeedId] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Explicit consent form state — NO silent true defaults
  const [traditionId, setTraditionId] = useState(TRADITION_OPTIONS[0].value);
  const [accessScope, setAccessScope] = useState<AccessScope>("PUBLIC");
  const [usageRights, setUsageRights] = useState<UsageRights>("EDUCATIONAL_NON_COMMERCIAL");
  const [allowsAiProcessing, setAllowsAiProcessing] = useState(false);
  const [allowsEvaluationUse, setAllowsEvaluationUse] = useState(false);
  const [affirmativeConfirmed, setAffirmativeConfirmed] = useState(false);
  const [termsText, setTermsText] = useState("");

  const loadDeeds = useCallback(async () => {
    if (!canCreateOrRevoke) return;
    setIsLoading(true);
    setError(null);
    try {
      const resp = await apiClient.consent.listDeeds({ include_revoked: includeRevoked });
      setArtisanId(resp.artisan_id);
      setDeeds(resp.deeds);
    } catch (err) {
      if (err instanceof KaivinaiAPIError && err.code === "ARTISAN_PROFILE_NOT_FOUND") {
        setDeeds([]);
        setArtisanId(null);
      } else {
        setError(err instanceof Error ? err.message : "Failed to load consent deeds.");
      }
    } finally {
      setIsLoading(false);
    }
  }, [canCreateOrRevoke, includeRevoked]);

  useEffect(() => {
    void loadDeeds();
  }, [loadDeeds]);

  const handleCopy = async (id: string) => {
    try {
      await navigator.clipboard.writeText(id);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 2000);
    } catch {
      // Clipboard unavailable in some environments
    }
  };

  const handleCreateDeed = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    if (!affirmativeConfirmed) {
      setError("You must explicitly confirm informed consent before creating a consent deed.");
      return;
    }

    setIsSubmitting(true);
    try {
      const created = await apiClient.consent.createDeed({
        access_scope: accessScope,
        usage_rights: usageRights,
        allows_ai_processing: allowsAiProcessing,
        allows_evaluation_use: allowsEvaluationUse,
        affirmative_consent_confirmed: true,
        terms_text: termsText.trim() || null,
        tradition_id: artisanId ? undefined : traditionId,
      });
      setCreatedDeedId(created.id);
      setArtisanId(created.artisan_id);
      setSuccessMsg(`Consent deed registered: ${created.id}`);
      setAffirmativeConfirmed(false);
      setTermsText("");
      onSelectDeed?.(created.id, created.artisan_id);
      await loadDeeds();
    } catch (err) {
      setError(
        err instanceof KaivinaiAPIError
          ? err.message
          : err instanceof Error
          ? err.message
          : "Failed to register consent deed."
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleRevoke = async (deedId: string) => {
    setError(null);
    setSuccessMsg(null);
    try {
      await apiClient.consent.revokeDeed(deedId);
      setSuccessMsg(`Consent deed ${deedId} revoked.`);
      await loadDeeds();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke consent deed.");
    }
  };

  return (
    <div style={{ display: "grid", gridTemplateColumns: "1fr", gap: "1.5rem" }}>
      {canCreateOrRevoke && (
        <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)" }}>
          <CardHeader>
            <CardTitle style={{ fontFamily: "var(--font-serif)", fontSize: "1.35rem" }}>
              Register Explicit Consent Deed
            </CardTitle>
            <p style={{ fontSize: "0.875rem", color: "var(--text-secondary)", margin: "0.25rem 0 0 0" }}>
              Kaivinai never creates consent automatically. Choose exact audience visibility, usage rights, and AI processing permissions before uploading recordings.
            </p>
          </CardHeader>
          <CardContent>
            {error && (
              <Alert variant="error" style={{ marginBottom: "1rem" }}>
                {error}
              </Alert>
            )}
            {successMsg && (
              <Alert variant="success" style={{ marginBottom: "1rem" }}>
                <div style={{ display: "flex", flexDirection: "column", gap: "0.4rem" }}>
                  <span>{successMsg}</span>
                  {createdDeedId && (
                    <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
                      <code data-testid="created-consent-deed-id">{createdDeedId}</code>
                      <Button variant="outline" size="sm" onClick={() => void handleCopy(createdDeedId)}>
                        {copiedId === createdDeedId ? "Copied" : "Copy ID"}
                      </Button>
                      {onUseDeedInUploader && (
                        <Button
                          variant="primary"
                          size="sm"
                          onClick={() => onUseDeedInUploader(createdDeedId, artisanId ?? undefined)}
                        >
                          Use in Uploader →
                        </Button>
                      )}
                    </div>
                  )}
                </div>
              </Alert>
            )}

            <form onSubmit={handleCreateDeed} style={{ display: "grid", gap: "1rem" }}>
              {!artisanId && (
                <Select
                  label="Primary Craft Tradition (initializes Artisan Profile)"
                  value={traditionId}
                  onChange={(e) => setTraditionId(e.target.value)}
                  options={TRADITION_OPTIONS}
                />
              )}

              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "1rem" }}>
                <Select
                  label="Access Scope"
                  value={accessScope}
                  onChange={(e) => setAccessScope(e.target.value as AccessScope)}
                  options={[
                    { label: "PUBLIC — Learner Archive", value: "PUBLIC" },
                    { label: "RESEARCH_ONLY — Approved Researchers", value: "RESEARCH_ONLY" },
                    { label: "RESTRICTED_COMMUNITY — Community Only", value: "RESTRICTED_COMMUNITY" },
                  ]}
                />
                <Select
                  label="Usage Rights"
                  value={usageRights}
                  onChange={(e) => setUsageRights(e.target.value as UsageRights)}
                  options={[
                    { label: "Educational / Non-Commercial", value: "EDUCATIONAL_NON_COMMERCIAL" },
                    { label: "All Rights Reserved", value: "ALL_RIGHTS_RESERVED" },
                    { label: "Custom Terms (Specify Below)", value: "CUSTOM_TERMS" },
                  ]}
                />
              </div>

              <div
                style={{
                  display: "grid",
                  gap: "0.65rem",
                  padding: "1rem",
                  backgroundColor: "var(--bg-parchment)",
                  borderRadius: "var(--radius-sm)",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                <label style={{ display: "flex", gap: "0.6rem", alignItems: "flex-start", fontSize: "0.9rem", cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={allowsAiProcessing}
                    onChange={(e) => setAllowsAiProcessing(e.target.checked)}
                    data-testid="consent-ai-processing-checkbox"
                  />
                  <span>
                    <strong>Permit AI processing &amp; draft extraction</strong> (required to dispatch automated extraction pipelines; candidates always remain unapproved until artisan review).
                  </span>
                </label>

                <label style={{ display: "flex", gap: "0.6rem", alignItems: "flex-start", fontSize: "0.9rem", cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={allowsEvaluationUse}
                    onChange={(e) => setAllowsEvaluationUse(e.target.checked)}
                    data-testid="consent-eval-use-checkbox"
                  />
                  <span>
                    <strong>Permit offline evaluation benchmark use</strong> (optional; allows inclusion in internal quality regression benchmarks).
                  </span>
                </label>

                <label style={{ display: "flex", gap: "0.6rem", alignItems: "flex-start", fontSize: "0.9rem", cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={affirmativeConfirmed}
                    onChange={(e) => setAffirmativeConfirmed(e.target.checked)}
                    required
                    data-testid="consent-affirmative-checkbox"
                  />
                  <span>
                    <strong>I explicitly affirm informed consent</strong> as the authorized knowledge holder for the terms selected above.
                  </span>
                </label>
              </div>

              <div>
                <label style={{ display: "block", fontSize: "0.875rem", fontWeight: 500, marginBottom: "0.35rem" }}>
                  Custom Terms / Workshop Notes (Optional)
                </label>
                <textarea
                  rows={2}
                  value={termsText}
                  onChange={(e) => setTermsText(e.target.value)}
                  placeholder="Optional attribution notes or restrictions..."
                  style={{
                    width: "100%",
                    padding: "0.6rem 0.75rem",
                    borderRadius: "var(--radius-sm)",
                    border: "1px solid var(--border-strong)",
                    backgroundColor: "var(--bg-canvas)",
                    fontFamily: "inherit",
                    fontSize: "0.9rem",
                  }}
                />
              </div>

              <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap" }}>
                <Button type="submit" variant="primary" disabled={isSubmitting || !affirmativeConfirmed}>
                  {isSubmitting ? "Registering Deed..." : "Create Consent Deed"}
                </Button>
                <Button type="button" variant="outline" size="sm" onClick={() => void loadDeeds()} disabled={isLoading}>
                  {isLoading ? "Refreshing..." : "Refresh Deeds"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {canCreateOrRevoke && (
        <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)" }}>
          <CardHeader>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "1rem", flexWrap: "wrap" }}>
              <div>
                <CardTitle style={{ fontFamily: "var(--font-serif)", fontSize: "1.25rem" }}>
                  Your Registered Consent Deeds
                </CardTitle>
                {artisanId && (
                  <p style={{ fontSize: "0.8rem", color: "var(--text-muted)", margin: "0.2rem 0 0 0" }}>
                    Artisan Profile ID: <code>{artisanId}</code>
                  </p>
                )}
              </div>
              <label style={{ display: "flex", alignItems: "center", gap: "0.4rem", fontSize: "0.85rem", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={includeRevoked}
                  onChange={(e) => setIncludeRevoked(e.target.checked)}
                />
                Show revoked
              </label>
            </div>
          </CardHeader>
          <CardContent>
            {isLoading && deeds.length === 0 ? (
              <p style={{ color: "var(--text-muted)", fontSize: "0.9rem" }}>Loading consent deeds...</p>
            ) : deeds.length === 0 ? (
              <p style={{ color: "var(--text-secondary)", fontSize: "0.9rem", margin: 0 }}>
                No active consent deeds found. Register a deed above before uploading media.
              </p>
            ) : (
              <div style={{ display: "grid", gap: "0.85rem" }}>
                {deeds.map((deed) => {
                  const isSelected = selectedDeedId === deed.id;
                  return (
                    <div
                      key={deed.id}
                      style={{
                        padding: "1rem",
                        borderRadius: "var(--radius-sm)",
                        border: isSelected ? "2px solid var(--color-forest)" : "1px solid var(--border-subtle)",
                        backgroundColor: "var(--bg-parchment)",
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "flex-start",
                        gap: "1rem",
                        flexWrap: "wrap",
                      }}
                    >
                      <div style={{ display: "grid", gap: "0.35rem", fontSize: "0.85rem" }}>
                        <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}>
                          <Badge variant={deed.is_revoked ? "crimson" : "forest"} size="sm">
                            {deed.is_revoked ? "REVOKED" : "ACTIVE"}
                          </Badge>
                          <Badge variant="default" size="sm">{deed.access_scope}</Badge>
                          <Badge variant="ochre" size="sm">{deed.usage_rights}</Badge>
                        </div>
                        <div>
                          Deed ID: <code>{deed.id}</code>
                        </div>
                        <div style={{ color: "var(--text-secondary)" }}>
                          AI Processing: <strong>{deed.allows_ai_processing ? "Permitted" : "Denied"}</strong> • Evaluation Use:{" "}
                          <strong>{deed.allows_evaluation_use ? "Permitted" : "Denied"}</strong>
                        </div>
                        {deed.terms_text && (
                          <div style={{ color: "var(--text-muted)" }}>Notes: {deed.terms_text}</div>
                        )}
                      </div>

                      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                        <Button variant="outline" size="sm" onClick={() => void handleCopy(deed.id)}>
                          {copiedId === deed.id ? "Copied" : "Copy ID"}
                        </Button>
                        {!deed.is_revoked && onUseDeedInUploader && (
                          <Button
                            variant="primary"
                            size="sm"
                            onClick={() => onUseDeedInUploader(deed.id, deed.artisan_id)}
                          >
                            {isSelected ? "Selected" : "Use in Uploader"}
                          </Button>
                        )}
                        {!deed.is_revoked && (
                          <Button variant="outline" size="sm" onClick={() => void handleRevoke(deed.id)}>
                            Revoke
                          </Button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
