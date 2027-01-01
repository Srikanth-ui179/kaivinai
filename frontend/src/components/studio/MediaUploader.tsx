"use client";

import React, { useEffect, useRef, useState } from "react";
import { apiClient, KaivinaiAPIError } from "../../lib/api";
import { DirectUploadResponse, IngestionJobResponse } from "../../lib/types";
import { Alert, Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Select } from "../ui";

function formatUploadError(err: KaivinaiAPIError): string {
  switch (err.code) {
    case "CONSENT_DEED_REQUIRED":
      return "A verified Consent Deed UUID is required before uploading media. Please enter an active Consent Deed Reference ID above, or contact a curator during workshop onboarding to register your deed.";
    case "CONSENT_DEED_NOT_FOUND":
      return `${err.message} Verify that the Consent Deed Reference ID UUID is registered and active.`;
    case "CONSENT_REVOKED":
      return "The supplied Consent Deed has been revoked and cannot be used for new uploads. Please provide a valid, active Consent Deed Reference ID.";
    case "UNAUTHORIZED_CONSENT_DEED":
      return "The supplied Consent Deed does not belong to this contributing artisan account. Verify your Artisan ID and Consent Deed Reference ID.";
    case "CONSENT_USAGE_RESTRICTION":
      return "The linked Consent Deed does not permit automated AI extraction processing. A curator must verify a deed authorizing AI processing before dispatching the pipeline.";
    case "MEDIA_OWNERSHIP_VIOLATION":
      return "You can only dispatch extraction pipelines for media assets owned by your artisan account.";
    case "UNAUTHORIZED_ARTISAN":
    case "FORBIDDEN":
    case "INSUFFICIENT_PERMISSIONS":
      return "Your account does not have Artisan or Curator contributor permissions for this action. New Google accounts default to Learner access.";
    default:
      if (err.status === 401) {
        return "Your session has expired or is missing. Please sign in again via Artisan Portal before uploading.";
      }
      if (err.status === 403) {
        return err.message || "Permission denied. An Artisan or Curator role and valid Consent Deed are required to upload media.";
      }
      return err.message;
  }
}

export interface MediaUploaderProps {
  currentArtisanId?: string;
  selectedConsentDeedId?: string;
  onAssetRegistered?: (asset: DirectUploadResponse) => void;
}

const TRADITION_OPTIONS = [
  { label: "Sikalnayakanpet Kalamkari (சீகநாயக்கன்பேட்டை)", value: "0192a000-0000-7000-8000-000000000004" },
  { label: "Thanjavur Traditional Craft (தஞ்சாவூர் கலை)", value: "0192a000-0000-7000-8000-000000000001" },
  { label: "Swamimalai Bronze Casting (சுவாமிமலை)", value: "0192a000-0000-7000-8000-000000000002" },
  { label: "Traditional Wood Carving (மரச் சிற்பங்கள்)", value: "0192a000-0000-7000-8000-000000000003" },
  { label: "Kanchipuram Silk Weaving (காஞ்சிபுரம் பட்டு)", value: "0192a000-0000-7000-8000-000000000005" },
];

const ALLOWED_MIME_TYPES = [
  "video/mp4",
  "video/webm",
  "audio/mpeg",
  "audio/wav",
  "audio/mp3",
  "image/jpeg",
  "image/png",
  "application/pdf",
];

const MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024; // 50MB (Supabase Free limit)

const UUID_REGEX = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function MediaUploader({
  currentArtisanId,
  selectedConsentDeedId,
  onAssetRegistered,
}: MediaUploaderProps) {
  const [file, setFile] = useState<File | null>(null);
  const [artisanId, setArtisanId] = useState(currentArtisanId || "");
  const [traditionId, setTraditionId] = useState(TRADITION_OPTIONS[0].value);
  const [consentDeedId, setConsentDeedId] = useState(selectedConsentDeedId || "");
  const [consentConfirmed, setConsentConfirmed] = useState(false);

  const [isUploading, setIsUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<string | null>(null);
  const [registeredAsset, setRegisteredAsset] = useState<DirectUploadResponse | null>(null);
  const [dispatchedJob, setDispatchedJob] = useState<IngestionJobResponse | null>(null);
  const [jobStatus, setJobStatus] = useState<string | null>(null);
  const [isDispatching, setIsDispatching] = useState(false);

  const [error, setError] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);
  const isMountedRef = useRef(true);
  const pollTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
      if (pollTimerRef.current) {
        clearTimeout(pollTimerRef.current);
        pollTimerRef.current = null;
      }
    };
  }, []);

  // Sync artisanId when currentArtisanId prop updates from session
  useEffect(() => {
    if (currentArtisanId) {
      setArtisanId(currentArtisanId);
    }
  }, [currentArtisanId]);

  // Sync consentDeedId when selected via ConsentDeedManager
  useEffect(() => {
    if (selectedConsentDeedId) {
      setConsentDeedId(selectedConsentDeedId);
    }
  }, [selectedConsentDeedId]);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setError(null);
    setCorrelationId(null);
    if (!e.target.files || e.target.files.length === 0) {
      setFile(null);
      return;
    }

    const selected = e.target.files[0];
    if (selected.size > MAX_FILE_SIZE_BYTES) {
      setError(`File size (${(selected.size / (1024 * 1024)).toFixed(1)}MB) exceeds maximum limit of 50MB.`);
      setFile(null);
      return;
    }

    if (!ALLOWED_MIME_TYPES.includes(selected.type) && !selected.name.match(/\.(mp4|webm|mp3|wav|jpg|jpeg|png)$/i)) {
      setError(`Unsupported file type '${selected.type}'. Supported formats: MP4, WebM, MP3, WAV, JPEG, PNG.`);
      setFile(null);
      return;
    }

    setFile(selected);
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError("Please select a master media file to upload.");
      return;
    }
    if (!consentConfirmed) {
      setError("You must confirm the craft rights and consent affirmation before submitting material.");
      return;
    }

    const trimmedArtisan = artisanId.trim();
    if (trimmedArtisan && !UUID_REGEX.test(trimmedArtisan)) {
      setError("Contributing Artisan ID must be a valid UUID, or left blank for automatic account resolution.");
      return;
    }

    const trimmedTradition = traditionId.trim();
    if (!trimmedTradition || !UUID_REGEX.test(trimmedTradition)) {
      setError("Please select a valid craft tradition identifier.");
      return;
    }

    const trimmedConsent = consentDeedId.trim();
    if (trimmedConsent && !UUID_REGEX.test(trimmedConsent)) {
      setError("Consent Deed Reference ID must be a valid UUID, or left blank if not yet registered.");
      return;
    }

    setIsUploading(true);
    setError(null);
    setCorrelationId(null);
    setUploadProgress("Preparing client validation & dispatching binary stream to gateway...");

    try {
      const formData = new FormData();
      formData.append("file", file);
      if (trimmedArtisan) {
        formData.append("artisan_id", trimmedArtisan);
      }
      formData.append("tradition_id", trimmedTradition);
      if (trimmedConsent) {
        formData.append("consent_deed_id", trimmedConsent);
      }

      const clientGeneratedKey = `up_${Date.now()}_${Math.random().toString(36).substring(2, 9)}`;

      const res = await apiClient.ingest.directUpload(formData, {
        idempotencyKey: clientGeneratedKey,
      });

      setRegisteredAsset(res);
      setUploadProgress(null);
      if (onAssetRegistered) {
        onAssetRegistered(res);
      }
    } catch (err) {
      setUploadProgress(null);
      if (err instanceof KaivinaiAPIError) {
        setError(formatUploadError(err));
        setCorrelationId(err.correlationId || null);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Vault upload failed. Please verify media format and connection.");
      }
    } finally {
      setIsUploading(false);
    }
  };

  const handleDispatchPipeline = async () => {
    if (!registeredAsset) return;

    setIsDispatching(true);
    setError(null);
    setCorrelationId(null);
    try {
      const mediaAssetId = registeredAsset.media_asset_id || registeredAsset.asset_id || "";
      const job = await apiClient.ingest.dispatch({
        media_asset_id: mediaAssetId,
      });

      setDispatchedJob(job);
      setJobStatus("ENQUEUED");

      // Poll job status until resolution
      pollJobStatus(job.job_id);
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setError(formatUploadError(err));
        setCorrelationId(err.correlationId || null);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Pipeline dispatch failed. Verify consent deed verification.");
      }
    } finally {
      setIsDispatching(false);
    }
  };

  const pollJobStatus = async (jobId: string) => {
    if (!isMountedRef.current) return;
    try {
      const res = await apiClient.jobs.getJobStatus(jobId);
      if (!isMountedRef.current) return;
      setJobStatus(res.status);

      if (res.status === "PENDING" || res.status === "IN_PROGRESS") {
        pollTimerRef.current = setTimeout(() => {
          void pollJobStatus(jobId);
        }, 2500);
      }
    } catch {
      // In testing environments or offline, keep current status
    }
  };

  return (
    <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)" }}>
      <CardHeader>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
          <CardTitle style={{ fontFamily: "var(--font-serif)", fontSize: "1.35rem" }}>
            Workshop Demonstration Intake Vault
          </CardTitle>
          <Badge variant="terracotta" size="sm">
            Phase 12 Governed
          </Badge>
        </div>
        <p style={{ fontSize: "0.9rem", color: "var(--text-secondary)", marginTop: "0.25rem", margin: 0, lineHeight: 1.6 }}>
          Direct binary intake for master craft recordings. Every upload is cryptographically hashed,
          attributed to your artisan identity, and bound to verified consent deeds.
        </p>
      </CardHeader>

      <CardContent>
        {error && (
          <Alert variant="error" title="Intake Notice" correlationId={correlationId || undefined} style={{ marginBottom: "1.5rem" }}>
            {error}
          </Alert>
        )}

        {!registeredAsset ? (
          <form onSubmit={handleUpload}>
            <div style={{ display: "flex", flexDirection: "column", gap: "1.5rem" }}>
              {/* Media File Selection Dropzone */}
              <div>
                <label
                  htmlFor="media-file-input"
                  style={{
                    display: "block",
                    fontSize: "0.875rem",
                    fontWeight: 600,
                    color: "var(--text-primary)",
                    marginBottom: "0.4rem",
                  }}
                >
                  Master Workshop Recording (Video / Audio / Visual)
                </label>
                <div
                  style={{
                    border: "2px dashed var(--border-strong)",
                    borderRadius: "var(--radius-sm)",
                    padding: "1.75rem",
                    textAlign: "center",
                    backgroundColor: "var(--bg-parchment)",
                    transition: "border-color 0.15s ease",
                  }}
                >
                  <input
                    id="media-file-input"
                    type="file"
                    onChange={handleFileChange}
                    accept="video/mp4,video/webm,audio/mpeg,audio/wav,audio/mp3,image/jpeg,image/png"
                    disabled={isUploading}
                    style={{
                      width: "100%",
                      fontSize: "0.9rem",
                      cursor: "pointer",
                      color: "var(--text-primary)",
                      backgroundColor: "transparent",
                    }}
                    aria-required="true"
                  />
                  <span style={{ fontSize: "0.78rem", color: "var(--text-muted)", marginTop: "0.5rem", display: "block" }}>
                    Supported formats: MP4, WebM, MP3, WAV, JPEG, PNG (Max 50 MB).
                  </span>
                  {file && (
                    <div
                      id="selected-file-badge"
                      style={{
                        marginTop: "0.75rem",
                        padding: "0.5rem 0.85rem",
                        backgroundColor: "var(--input-bg, #FFFFFF)",
                        borderRadius: "var(--radius-sm)",
                        border: "1px solid var(--color-forest)",
                        display: "inline-flex",
                        alignItems: "center",
                        gap: "0.5rem",
                        fontSize: "0.85rem",
                        color: "var(--text-primary)",
                      }}
                    >
                      <span style={{ color: "var(--color-forest)", fontWeight: 600 }}>✓ Selected:</span>
                      <strong style={{ wordBreak: "break-all" }}>{file.name}</strong>
                      <span style={{ color: "var(--text-muted)", fontSize: "0.75rem" }}>
                        ({(file.size / (1024 * 1024)).toFixed(2)} MB)
                      </span>
                    </div>
                  )}
                </div>
              </div>

              {/* Artisan & Tradition Identifiers */}
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: "1.25rem" }}>
                <Input
                  label="Contributing Artisan ID (Optional - Auto-Resolved)"
                  id="artisan-id-input"
                  value={artisanId}
                  onChange={(e) => setArtisanId(e.target.value)}
                  placeholder="Auto-resolved from your authenticated session..."
                  disabled={isUploading}
                />

                <Select
                  label="Craft Tradition"
                  id="tradition-id-select"
                  options={TRADITION_OPTIONS}
                  value={traditionId}
                  onChange={(e) => setTraditionId(e.target.value)}
                  disabled={isUploading}
                />

                <Input
                  label="Consent Deed Reference ID (UUID)"
                  id="consent-deed-id-input"
                  value={consentDeedId}
                  onChange={(e) => setConsentDeedId(e.target.value)}
                  placeholder="Active registered Consent Deed UUID..."
                  disabled={isUploading}
                />
              </div>

              {/* Informative Consent Note */}
              <div
                style={{
                  backgroundColor: "var(--bg-parchment)",
                  padding: "1rem 1.25rem",
                  borderRadius: "var(--radius-sm)",
                  border: "1px solid var(--border-subtle)",
                  fontSize: "0.85rem",
                  lineHeight: 1.6,
                  color: "var(--text-secondary)",
                }}
              >
                ℹ️ <strong>Consent Deed Notice (Phase 12 Invariant):</strong> In accordance with Tamil craft heritage preservation policy, formal consent deeds are executed with master artisans during workshop onboarding. If your workshop has an active registered Consent Deed UUID, enter it above. Submitting without a verified deed permitting AI processing will register the master recording in the vault, but will restrict automated AI extraction dispatch until verified by a curator. Checking the declaration below affirms artisan attribution and authenticity; it does not create, approve, or substitute for a legally executed consent deed.
              </div>

              {/* Explicit Consent Deed Affirmation */}
              <div
                style={{
                  backgroundColor: "var(--bg-parchment)",
                  padding: "1.25rem",
                  borderRadius: "var(--radius-sm)",
                  border: "1px solid var(--border-strong)",
                }}
              >
                <label style={{ display: "flex", gap: "0.85rem", alignItems: "flex-start", cursor: "pointer" }}>
                  <input
                    id="consent-confirm"
                    type="checkbox"
                    checked={consentConfirmed}
                    onChange={(e) => setConsentConfirmed(e.target.checked)}
                    style={{ marginTop: "0.25rem", width: "18px", height: "18px", accentColor: "var(--color-terracotta)" }}
                    disabled={isUploading}
                    aria-required="true"
                  />
                  <div style={{ fontSize: "0.875rem", color: "var(--text-primary)", lineHeight: 1.6 }}>
                    <strong>Artisan Consent & Rights Declaration:</strong>
                    <br />
                    I confirm that this recording represents authentic craft practice contributed under verified artisan authority. This media is authorized strictly for cultural preservation and educational learning under Phase 12 Security & Governance. I acknowledge that this declaration does <em>not</em> create, approve, or replace a formal consent deed, and that automated AI extraction remains subject to backend consent deed verification.
                  </div>
                </label>
              </div>

              {/* Progress message */}
              {uploadProgress && (
                <div style={{ fontSize: "0.85rem", color: "var(--color-terracotta)", fontWeight: 500 }}>
                  ⏳ {uploadProgress}
                </div>
              )}

              {/* Submit Button */}
              <div style={{ display: "flex", justifyContent: "flex-end" }}>
                <Button
                  type="submit"
                  variant="primary"
                  size="md"
                  disabled={!file || !consentConfirmed || isUploading}
                >
                  {isUploading ? "Uploading to Vault..." : "Register & Upload to Vault"}
                </Button>
              </div>
            </div>
          </form>
        ) : (
          /* Registered Asset Confirmation & Pipeline Dispatch */
          <div style={{ display: "flex", flexDirection: "column", gap: "1.5rem" }}>
            <div
              style={{
                backgroundColor: "var(--color-forest-light)",
                border: "1px solid var(--color-forest)",
                padding: "1.5rem",
                borderRadius: "var(--radius-sm)",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.75rem" }}>
                <span style={{ fontSize: "1.25rem" }}>✓</span>
                <strong style={{ color: "var(--color-forest)", fontSize: "1.05rem" }}>
                  Media Asset Registered & Verified in Vault
                </strong>
              </div>

              <div style={{ fontSize: "0.875rem", color: "var(--text-primary)", display: "grid", gap: "0.4rem" }}>
                <div><strong>Asset ID:</strong> <code>{registeredAsset.media_asset_id || registeredAsset.asset_id}</code></div>
                <div><strong>SHA-256 Checksum:</strong> <code>{registeredAsset.sha256_checksum.slice(0, 24)}...</code></div>
                <div><strong>Size:</strong> {(registeredAsset.file_size_bytes / (1024 * 1024)).toFixed(2)} MB</div>
                <div><strong>Registered At:</strong> {registeredAsset.created_at}</div>
              </div>
            </div>

            {/* Asynchronous Ingestion Pipeline Dispatch */}
            <div style={{ borderTop: "1px solid var(--border-subtle)", paddingTop: "1.25rem" }}>
              <h4 style={{ fontSize: "1.1rem", marginBottom: "0.35rem", fontFamily: "var(--font-serif)" }}>
                Technique Extraction & Audio Processing
              </h4>
              <p style={{ fontSize: "0.875rem", color: "var(--text-secondary)", marginBottom: "1.25rem", lineHeight: 1.6 }}>
                Process media to prepare draft technique descriptions and timestamps.
                All draft techniques remain in <code>CANDIDATE</code> status until your formal review and approval.
              </p>

              {!dispatchedJob ? (
                <Button
                  variant="secondary"
                  onClick={handleDispatchPipeline}
                  disabled={isDispatching}
                >
                  {isDispatching ? "Enqueuing Pipeline..." : "Dispatch Extraction Pipeline (pipe_v2.0)"}
                </Button>
              ) : (
                <div
                  style={{
                    backgroundColor: "var(--bg-parchment)",
                    padding: "1.25rem",
                    borderRadius: "var(--radius-sm)",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    flexWrap: "wrap",
                    gap: "0.75rem",
                    border: "1px solid var(--border-subtle)",
                  }}
                >
                  <div>
                    <span style={{ fontSize: "0.825rem", color: "var(--text-muted)", display: "block" }}>
                      Job ID: <code>{dispatchedJob.job_id}</code>
                    </span>
                    <strong style={{ fontSize: "0.95rem" }}>
                      Ingestion Run: <code>{dispatchedJob.ingestion_run_id}</code>
                    </strong>
                  </div>

                  <Badge
                    variant={
                      jobStatus === "COMPLETED"
                        ? "forest"
                        : jobStatus === "FAILED"
                        ? "crimson"
                        : "ochre"
                    }
                    size="md"
                  >
                    Status: {jobStatus || "ENQUEUED"}
                  </Badge>
                </div>
              )}
            </div>

            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setRegisteredAsset(null);
                setFile(null);
                setDispatchedJob(null);
                setJobStatus(null);
              }}
              style={{ alignSelf: "flex-start", marginTop: "0.5rem" }}
            >
              Upload Another Recording
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
