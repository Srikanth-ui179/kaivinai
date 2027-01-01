"use client";

import React, { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { apiClient, KaivinaiAPIError } from "../../lib/api";
import {
  LessonSummaryResponse,
  LessonManualResponse,
  LessonDetailResponse,
  LessonManualIngestionResponse,
} from "../../lib/types";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
  Select,
} from "../ui";

export interface ArtisanLessonManagerProps {
  currentArtisanId?: string;
  onLessonCreated?: (lesson: LessonDetailResponse) => void;
  onLessonPublished?: (lesson: LessonDetailResponse) => void;
}

export const CANONICAL_TRADITIONS = [
  { label: "Sikalnayakanpet Kalamkari (சீகநாயக்கன்பேட்டை)", value: "0192a000-0000-7000-8000-000000000004" },
  { label: "Thanjavur Traditional Craft (தஞ்சாவூர் கலை)", value: "0192a000-0000-7000-8000-000000000001" },
  { label: "Swamimalai Bronze Casting (சுவாமிமலை)", value: "0192a000-0000-7000-8000-000000000002" },
  { label: "Traditional Wood Carving (மரச் சிற்பங்கள்)", value: "0192a000-0000-7000-8000-000000000003" },
  { label: "Kanchipuram Silk Weaving (காஞ்சிபுரம் பட்டு)", value: "0192a000-0000-7000-8000-000000000005" },
];

const DIFFICULTY_OPTIONS = [
  { label: "Beginner — Fundamental Foundations", value: "BEGINNER" },
  { label: "Intermediate — Traditional Techniques", value: "INTERMEDIATE" },
  { label: "Advanced — Master Artisan Craft", value: "ADVANCED" },
];

const UUID_REGEX = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const MAX_PDF_SIZE_BYTES = 50 * 1024 * 1024; // 50MB (Supabase Free limit)

export function ArtisanLessonManager({
  currentArtisanId,
  onLessonCreated,
  onLessonPublished,
}: ArtisanLessonManagerProps) {
  // Navigation mode
  const [view, setView] = useState<"list" | "create" | "manuals">("list");
  const [selectedLesson, setSelectedLesson] = useState<LessonSummaryResponse | null>(null);

  // Lesson List State
  const [lessons, setLessons] = useState<LessonSummaryResponse[]>([]);
  const [isLoadingLessons, setIsLoadingLessons] = useState<boolean>(true);
  const [lessonsError, setLessonsError] = useState<string | null>(null);

  // Create Form State
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [traditionId, setTraditionId] = useState(CANONICAL_TRADITIONS[0].value);
  const [difficultyLevel, setDifficultyLevel] = useState<"BEGINNER" | "INTERMEDIATE" | "ADVANCED">("BEGINNER");
  const [videoSourceType, setVideoSourceType] = useState<"external" | "vault">("external");
  const [videoExternalUrl, setVideoExternalUrl] = useState("");
  const [videoMediaId, setVideoMediaId] = useState("");
  const [isSubmittingLesson, setIsSubmittingLesson] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [createSuccess, setCreateSuccess] = useState<string | null>(null);

  // Publish State
  const [publishingId, setPublishingId] = useState<string | null>(null);
  const [publishMessage, setPublishMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Manual Management State
  const [manuals, setManuals] = useState<LessonManualResponse[]>([]);
  const [isLoadingManuals, setIsLoadingManuals] = useState(false);
  const [manualsError, setManualsError] = useState<string | null>(null);
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [consentDeedId, setConsentDeedId] = useState("");
  const [affirmativeConsent, setAffirmativeConsent] = useState(false);
  const [isUploadingManual, setIsUploadingManual] = useState(false);
  const [manualProgress, setManualProgress] = useState<string | null>(null);
  const [manualUploadResult, setManualUploadResult] = useState<LessonManualIngestionResponse | null>(null);
  const [manualUploadError, setManualUploadError] = useState<string | null>(null);

  // Load Lessons
  const loadLessons = useCallback(async () => {
    setIsLoadingLessons(true);
    setLessonsError(null);
    try {
      const data = await apiClient.lessons.listMine({ limit: 100 });
      setLessons(data || []);
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setLessonsError(err.message);
      } else if (err instanceof Error) {
        setLessonsError(err.message);
      } else {
        setLessonsError("Failed to load your craft lessons.");
      }
    } finally {
      setIsLoadingLessons(false);
    }
  }, []);

  useEffect(() => {
    loadLessons();
  }, [loadLessons]);

  // Load Manuals for selected lesson
  const loadManuals = useCallback(async (lessonId: string) => {
    setIsLoadingManuals(true);
    setManualsError(null);
    try {
      const data = await apiClient.lessons.listManuals(lessonId);
      setManuals(data || []);
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setManualsError(err.message);
      } else if (err instanceof Error) {
        setManualsError(err.message);
      } else {
        setManualsError("Failed to load manual versions.");
      }
    } finally {
      setIsLoadingManuals(false);
    }
  }, []);

  const handleSelectLessonForManuals = (lesson: LessonSummaryResponse) => {
    setSelectedLesson(lesson);
    setManualUploadResult(null);
    setManualUploadError(null);
    setPdfFile(null);
    setAffirmativeConsent(false);
    setView("manuals");
    loadManuals(lesson.id);
  };

  // Create Lesson
  const handleCreateLesson = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreateError(null);
    setCreateSuccess(null);

    const trimmedTitle = title.trim();
    if (trimmedTitle.length < 3) {
      setCreateError("Lesson title must be at least 3 characters long.");
      return;
    }
    if (trimmedTitle.length > 200) {
      setCreateError("Lesson title cannot exceed 200 characters.");
      return;
    }

    if (!traditionId || !UUID_REGEX.test(traditionId)) {
      setCreateError("Please select a valid craft tradition.");
      return;
    }

    let extUrl: string | null = null;
    let mediaId: string | null = null;

    if (videoSourceType === "external") {
      const trimmedUrl = videoExternalUrl.trim();
      if (trimmedUrl) {
        if (!trimmedUrl.startsWith("http://") && !trimmedUrl.startsWith("https://")) {
          setCreateError("External video URL must begin with http:// or https:// (e.g. YouTube, Vimeo, direct MP4).");
          return;
        }
        extUrl = trimmedUrl;
      }
    } else {
      const trimmedId = videoMediaId.trim();
      if (trimmedId) {
        if (!UUID_REGEX.test(trimmedId)) {
          setCreateError("Vault video media ID must be a valid UUID.");
          return;
        }
        mediaId = trimmedId;
      }
    }

    setIsSubmittingLesson(true);
    try {
      const created = await apiClient.lessons.create({
        title: trimmedTitle,
        description: description.trim() || undefined,
        tradition_id: traditionId,
        difficulty_level: difficultyLevel,
        video_external_url: extUrl,
        video_media_id: mediaId,
      });

      setCreateSuccess(`Lesson '${created.title}' created successfully in DRAFT status!`);
      // Reset form
      setTitle("");
      setDescription("");
      setVideoExternalUrl("");
      setVideoMediaId("");
      await loadLessons();
      if (onLessonCreated) onLessonCreated(created);

      // Transition to manual management for the new lesson
      const createdSummary: LessonSummaryResponse = {
        id: created.id,
        title: created.title,
        slug: created.slug,
        description: created.description,
        difficulty_level: created.difficulty_level,
        status: created.status,
        artisan_id: created.artisan_id,
        tradition_id: created.tradition_id,
        has_active_manual: false,
        created_at: created.created_at,
      };
      setSelectedLesson(createdSummary);
      setView("manuals");
      loadManuals(created.id);
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setCreateError(err.message);
      } else if (err instanceof Error) {
        setCreateError(err.message);
      } else {
        setCreateError("Failed to create lesson. Please check your network and credentials.");
      }
    } finally {
      setIsSubmittingLesson(false);
    }
  };

  // Publish Lesson
  const handlePublishLesson = async (lessonId: string) => {
    setPublishingId(lessonId);
    setPublishMessage(null);
    try {
      const published = await apiClient.lessons.publish(lessonId);
      setPublishMessage({
        type: "success",
        text: `Lesson '${published.title}' is now PUBLISHED and live in the student catalog!`,
      });
      await loadLessons();
      if (selectedLesson && selectedLesson.id === lessonId) {
        setSelectedLesson((prev) => (prev ? { ...prev, status: "PUBLISHED" } : null));
      }
      if (onLessonPublished) onLessonPublished(published);
    } catch (err) {
      let msg = "Publication failed.";
      if (err instanceof KaivinaiAPIError) {
        if (err.code === "MISSING_VIDEO_SOURCE") {
          msg = "Publication blocked: A demonstration video (external URL or vault recording) is required before a lesson can be published.";
        } else if (err.code === "MISSING_ACTIVE_MANUAL") {
          msg = "Publication blocked: An instructional manual PDF must be uploaded and successfully processed before this lesson can be published.";
        } else if (err.code === "MANUAL_PROCESSING") {
          msg = "Publication blocked: Craft manual is still processing. Please wait for ingestion to complete before publishing.";
        } else if (err.code === "MANUAL_FAILED") {
          msg = "Publication blocked: Craft manual processing failed. Please upload a valid text PDF manual before publishing.";
        } else if (err.code === "MANUAL_SCANNED_ONLY") {
          msg = "Publication blocked: The uploaded manual contains only scanned images with no extractable text. A text-searchable manual is required for AI tutoring.";
        } else if (err.code === "MANUAL_NO_USABLE_CHUNKS") {
          msg = "Publication blocked: The manual has no usable text chunks for AI tutoring.";
        } else {
          msg = err.message;
        }
      } else if (err instanceof Error) {
        msg = err.message;
      }
      setPublishMessage({ type: "error", text: msg });
    } finally {
      setPublishingId(null);
    }
  };

  // PDF Manual File Selection
  const handlePdfChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setManualUploadError(null);
    setManualUploadResult(null);
    if (!e.target.files || e.target.files.length === 0) {
      setPdfFile(null);
      return;
    }
    const file = e.target.files[0];
    if (file.size > MAX_PDF_SIZE_BYTES) {
      setManualUploadError(`PDF file size (${(file.size / (1024 * 1024)).toFixed(1)}MB) exceeds 50MB limit.`);
      setPdfFile(null);
      return;
    }
    if (file.type !== "application/pdf" && !file.name.toLowerCase().endsWith(".pdf")) {
      setManualUploadError("Only authentic PDF documents (.pdf) are supported for lesson workshop manuals.");
      setPdfFile(null);
      return;
    }
    setPdfFile(file);
  };

  // Upload and Ingest PDF Manual
  const handleUploadManual = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedLesson) return;
    if (!pdfFile) {
      setManualUploadError("Please select a workshop manual PDF file to upload.");
      return;
    }
    if (!affirmativeConsent) {
      setManualUploadError("You must affirm sovereign consent for manual chunking and grounded retrieval.");
      return;
    }

    const trimmedConsent = consentDeedId.trim();
    if (trimmedConsent && !UUID_REGEX.test(trimmedConsent)) {
      setManualUploadError("Consent Deed Reference ID must be a valid UUID, or left blank if using an active registered deed.");
      return;
    }

    setIsUploadingManual(true);
    setManualUploadError(null);
    setManualUploadResult(null);
    setManualProgress("Step 1/3: Encrypting & uploading PDF to secure master vault...");

    try {
      // 1. Direct upload PDF binary stream to master media vault
      const formData = new FormData();
      formData.append("file", pdfFile);
      if (currentArtisanId) {
        formData.append("artisan_id", currentArtisanId);
      }
      formData.append("tradition_id", selectedLesson.tradition_id);
      if (trimmedConsent) {
        formData.append("consent_deed_id", trimmedConsent);
      }

      const idempotencyKey = `manual_${selectedLesson.id}_${Date.now()}`;
      const uploadRes = await apiClient.ingest.directUpload(formData, { idempotencyKey });
      const mediaAssetId = uploadRes.media_asset_id || uploadRes.asset_id;

      if (!mediaAssetId) {
        throw new Error("Vault did not return a registered media asset identifier.");
      }

      // 2. Ingest into lesson manual pipeline (extraction, page-aware chunking, embeddings, atomic activation)
      setManualProgress("Step 2/3: Extracting page text, generating 1024-d embeddings & chunking...");
      const ingestRes = await apiClient.lessons.ingestManual(selectedLesson.id, {
        media_asset_id: mediaAssetId,
      });

      setManualProgress("Step 3/3: Finalizing version activation & database indexing...");
      setManualUploadResult(ingestRes);

      if (ingestRes.status === "FAILED") {
        setManualUploadError(
          `Manual ingestion failed: ${ingestRes.error || "Unable to parse text from document."} (Code: ${ingestRes.error_code || "UNKNOWN"})`
        );
      }

      // Reset file input and refresh
      setPdfFile(null);
      setAffirmativeConsent(false);
      await loadManuals(selectedLesson.id);
      await loadLessons();
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        if (err.code === "CONSENT_DEED_REQUIRED") {
          setManualUploadError(
            "A verified Consent Deed UUID is required before uploading a manual PDF. Enter your active Consent Deed Reference ID above or contact a curator during workshop onboarding."
          );
        } else if (err.code === "CONSENT_REVOKED") {
          setManualUploadError(
            "The supplied Consent Deed has been revoked and cannot be used for manual uploads."
          );
        } else if (err.code === "UNAUTHORIZED_ARTISAN") {
          setManualUploadError(
            "Your account is not authorized as an Artisan for this lesson or upload."
          );
        } else {
          setManualUploadError(err.message);
        }
      } else if (err instanceof Error) {
        setManualUploadError(err.message);
      } else {
        setManualUploadError("Manual upload failed. Please verify the PDF format and network connection.");
      }
    } finally {
      setIsUploadingManual(false);
      setManualProgress(null);
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "2rem" }}>
      {/* Top Banner & Mode Toggle */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "1rem",
          paddingBottom: "1.25rem",
          borderBottom: "1px solid var(--border-subtle)",
        }}
      >
        <div>
          <h2
            style={{
              fontFamily: "var(--font-serif)",
              fontSize: "1.75rem",
              fontWeight: 600,
              color: "var(--text-primary)",
              margin: 0,
            }}
          >
            Artisan Lesson Workspace
          </h2>
          <p style={{ color: "var(--text-secondary)", fontSize: "0.95rem", margin: "0.35rem 0 0 0" }}>
            Author structured visual craft lessons, bind authentic workshop manuals, and inspect grounded AI tutoring.
          </p>
        </div>

        <div style={{ display: "flex", gap: "0.75rem", alignItems: "center" }}>
          {view !== "list" && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setView("list");
                setSelectedLesson(null);
                setPublishMessage(null);
              }}
            >
              ← Back to My Lessons
            </Button>
          )}
          {view === "list" && (
            <>
              <Button variant="outline" size="sm" onClick={loadLessons} disabled={isLoadingLessons}>
                {isLoadingLessons ? "Refreshing..." : "↻ Refresh"}
              </Button>
              <Button variant="primary" size="sm" onClick={() => setView("create")}>
                + Create New Lesson
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Global Notification Banner */}
      {publishMessage && (
        <Alert
          variant={publishMessage.type === "success" ? "success" : "error"}
          title={publishMessage.type === "success" ? "Publication Complete" : "Publication Action Blocked"}
        >
          {publishMessage.text}
        </Alert>
      )}

      {/* ========================================================================= */}
      {/* VIEW 1: MY CRAFT LESSONS LIST */}
      {/* ========================================================================= */}
      {view === "list" && (
        <div>
          {lessonsError && (
            <Alert variant="error" title="Error Loading Lessons" style={{ marginBottom: "1.5rem" }}>
              {lessonsError}
            </Alert>
          )}

          {isLoadingLessons ? (
            <div style={{ textAlign: "center", padding: "3rem", color: "var(--text-muted)" }}>
              <div style={{ fontSize: "1.75rem", marginBottom: "0.5rem" }}>⏳</div>
              <p>Loading your workshop lessons archive...</p>
            </div>
          ) : lessons.length === 0 ? (
            <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px dashed var(--border-strong)", textAlign: "center", padding: "3rem 1.5rem" }}>
              <CardContent>
                <div style={{ fontSize: "2.5rem", marginBottom: "1rem" }}>📖</div>
                <h3 style={{ fontFamily: "var(--font-serif)", fontSize: "1.4rem", color: "var(--text-primary)", marginBottom: "0.5rem" }}>
                  No Craft Lessons Created Yet
                </h3>
                <p style={{ color: "var(--text-secondary)", fontSize: "0.95rem", maxWidth: "520px", margin: "0 auto 1.5rem auto", lineHeight: 1.6 }}>
                  Create your first master craft lesson. Combine video demonstrations with page-aware workshop manuals so students can explore techniques and ask the AI Tutor questions grounded in your authentic text.
                </p>
                <Button variant="primary" onClick={() => setView("create")}>
                  Start Your First Lesson →
                </Button>
              </CardContent>
            </Card>
          ) : (
            <div style={{ display: "grid", gridTemplateColumns: "1fr", gap: "1.25rem" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.25rem" }}>
                <span style={{ fontSize: "0.9rem", color: "var(--text-muted)" }}>
                  Showing <strong>{lessons.length}</strong> {lessons.length === 1 ? "lesson" : "lessons"} in your portfolio
                </span>
              </div>

              {lessons.map((lesson) => {
                const isPublished = lesson.status === "PUBLISHED";
                const isPublishingThis = publishingId === lesson.id;

                return (
                  <Card
                    key={lesson.id}
                    style={{
                      backgroundColor: "var(--bg-surface)",
                      border: `1px solid ${isPublished ? "var(--border-subtle)" : "var(--color-terracotta-light, #F5ECE8)"}`,
                      transition: "box-shadow 0.15s ease",
                    }}
                  >
                    <CardContent style={{ padding: "1.5rem" }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "1rem" }}>
                        {/* Title and metadata */}
                        <div style={{ flex: "1 1 380px" }}>
                          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap", marginBottom: "0.4rem" }}>
                            <Badge variant={isPublished ? "forest" : "ochre"} size="sm">
                              {lesson.status}
                            </Badge>
                            <Badge variant="default" size="sm">
                              {lesson.difficulty_level}
                            </Badge>
                            {lesson.has_active_manual ? (
                              <Badge variant="forest" size="sm">
                                📑 Manual Active
                              </Badge>
                            ) : (
                              <Badge variant="default" size="sm" style={{ opacity: 0.7 }}>
                                No Manual
                              </Badge>
                            )}
                          </div>

                          <h3
                            style={{
                              fontFamily: "var(--font-serif)",
                              fontSize: "1.35rem",
                              fontWeight: 600,
                              color: "var(--text-primary)",
                              margin: "0 0 0.35rem 0",
                            }}
                          >
                            {lesson.title}
                          </h3>

                          {lesson.description && (
                            <p
                              style={{
                                color: "var(--text-secondary)",
                                fontSize: "0.9rem",
                                lineHeight: 1.5,
                                margin: "0 0 0.75rem 0",
                                display: "-webkit-box",
                                WebkitLineClamp: 2,
                                WebkitBoxOrient: "vertical",
                                overflow: "hidden",
                              }}
                            >
                              {lesson.description}
                            </p>
                          )}

                          <div style={{ fontSize: "0.85rem", color: "var(--text-secondary)", display: "flex", gap: "1rem", flexWrap: "wrap", alignItems: "center" }}>
                            <span>Tradition: <strong>{CANONICAL_TRADITIONS.find((t) => t.value === lesson.tradition_id)?.label.split(" (")[0] || "Traditional Craft"}</strong></span>
                          </div>
                        </div>

                        {/* Action buttons */}
                        <div style={{ display: "flex", gap: "0.6rem", alignItems: "center", flexWrap: "wrap" }}>
                          {/* Student Preview */}
                          <Link href={`/lessons/${lesson.id}`} target="_blank" style={{ textDecoration: "none" }}>
                            <Button variant="outline" size="sm" title="Preview student lesson experience in a new tab">
                              👁 Preview as Learner ↗
                            </Button>
                          </Link>

                          {/* Manual Management */}
                          <Button
                            variant="secondary"
                            size="sm"
                            onClick={() => handleSelectLessonForManuals(lesson)}
                          >
                            📑 Manage Manuals
                          </Button>

                          {/* Publish Button */}
                          {!isPublished && (
                            <Button
                              variant="primary"
                              size="sm"
                              disabled={isPublishingThis}
                              onClick={() => handlePublishLesson(lesson.id)}
                            >
                              {isPublishingThis ? "Publishing..." : "✓ Publish Lesson"}
                            </Button>
                          )}
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* ========================================================================= */}
      {/* VIEW 2: CREATE NEW LESSON FORM */}
      {/* ========================================================================= */}
      {view === "create" && (
        <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-strong)" }}>
          <CardHeader>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div>
                <Badge variant="terracotta" size="sm" style={{ marginBottom: "0.5rem" }}>
                  Draft Creation
                </Badge>
                <CardTitle style={{ fontFamily: "var(--font-serif)", fontSize: "1.5rem" }}>
                  Create Master Craft Lesson
                </CardTitle>
                <p style={{ color: "var(--text-secondary)", fontSize: "0.9rem", margin: "0.25rem 0 0 0" }}>
                  Configure your lesson metadata and select a video demonstration source. You will be able to upload workshop manuals and preview the complete learner experience before publishing.
                </p>
              </div>
            </div>
          </CardHeader>

          <CardContent style={{ padding: "1.75rem" }}>
            {createError && (
              <Alert variant="error" title="Submission Error" style={{ marginBottom: "1.5rem" }}>
                {createError}
              </Alert>
            )}
            {createSuccess && (
              <Alert variant="success" title="Success" style={{ marginBottom: "1.5rem" }}>
                {createSuccess}
              </Alert>
            )}

            <form onSubmit={handleCreateLesson} style={{ display: "flex", flexDirection: "column", gap: "1.5rem" }}>
              {/* Title */}
              <Input
                label="Lesson Title *"
                placeholder="e.g. Traditional Swamimalai Lost-Wax Bronze Cire-Perdue Core Shaping"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                helperText="Give your lesson a precise, craft-honoring descriptive title (3 to 200 characters)."
                required
              />

              {/* Description */}
              <div style={{ display: "flex", flexDirection: "column", gap: "0.35rem" }}>
                <label style={{ fontSize: "0.875rem", fontWeight: 600, color: "var(--text-primary)" }}>
                  Lesson Description &amp; Technical Scope
                </label>
                <textarea
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Describe the workshop steps, tools, materials, and living cultural knowledge covered in this demonstration..."
                  rows={4}
                  style={{
                    padding: "0.75rem 0.85rem",
                    fontSize: "0.95rem",
                    fontFamily: "inherit",
                    borderRadius: "var(--radius-sm)",
                    border: "1px solid var(--border-strong)",
                    backgroundColor: "var(--input-bg, #FFFFFF)",
                    color: "var(--input-text, var(--text-primary))",
                    outline: "none",
                    resize: "vertical",
                  }}
                />
                <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                  Optional context for learners outlining techniques and historical lineage.
                </span>
              </div>

              {/* Tradition and Difficulty */}
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "1.25rem" }}>
                <Select
                  label="Living Craft Tradition *"
                  options={CANONICAL_TRADITIONS}
                  value={traditionId}
                  onChange={(e) => setTraditionId(e.target.value)}
                />

                <Select
                  label="Difficulty Tier *"
                  options={DIFFICULTY_OPTIONS}
                  value={difficultyLevel}
                  onChange={(e) => setDifficultyLevel(e.target.value as "BEGINNER" | "INTERMEDIATE" | "ADVANCED")}
                />
              </div>

              {/* Video Source Configuration */}
              <div
                style={{
                  padding: "1.25rem",
                  backgroundColor: "var(--bg-parchment)",
                  borderRadius: "var(--radius-sm)",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                <label style={{ fontSize: "0.95rem", fontWeight: 700, color: "var(--text-primary)", display: "block", marginBottom: "0.5rem" }}>
                  Demonstration Video Source
                </label>
                <p style={{ fontSize: "0.85rem", color: "var(--text-secondary)", margin: "0 0 1rem 0" }}>
                  Every published lesson requires an authoritative video stream. You can provide an external video link (e.g. YouTube, Vimeo, direct MP4) or link a vault media asset uploaded in Tab 1.
                </p>

                <div style={{ display: "flex", gap: "1.5rem", marginBottom: "1rem" }}>
                  <label style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem", fontSize: "0.9rem", cursor: "pointer" }}>
                    <input
                      type="radio"
                      name="videoSourceType"
                      checked={videoSourceType === "external"}
                      onChange={() => setVideoSourceType("external")}
                    />
                    <span>External Video Stream (YouTube / Vimeo / MP4 URL)</span>
                  </label>

                  <label style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem", fontSize: "0.9rem", cursor: "pointer" }}>
                    <input
                      type="radio"
                      name="videoSourceType"
                      checked={videoSourceType === "vault"}
                      onChange={() => setVideoSourceType("vault")}
                    />
                    <span>Vault Master Media Asset (Direct Uploaded)</span>
                  </label>
                </div>

                {videoSourceType === "external" ? (
                  <Input
                    label="External Video Stream URL"
                    placeholder="https://www.youtube.com/watch?v=... or https://vimeo.com/... or https://domain/video.mp4"
                    value={videoExternalUrl}
                    onChange={(e) => setVideoExternalUrl(e.target.value)}
                    helperText="Supported hosts: YouTube (watch or short youtu.be), Vimeo, or direct MP4/WebM HTTPS video streams."
                  />
                ) : (
                  <Input
                    label="Vault Media Asset ID (UUID)"
                    placeholder="e.g. 0192a000-0000-7000-8000-000000000010"
                    value={videoMediaId}
                    onChange={(e) => setVideoMediaId(e.target.value)}
                    helperText="Enter the UUID returned after uploading master recording in Tab 1 (Upload Workshop Recording)."
                  />
                )}
              </div>

              {/* Form Controls */}
              <div style={{ display: "flex", gap: "1rem", justifyContent: "flex-end", marginTop: "1rem" }}>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setView("list")}
                  disabled={isSubmittingLesson}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  disabled={isSubmittingLesson}
                >
                  {isSubmittingLesson ? "Creating Lesson Draft..." : "Create Draft Lesson →"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {/* ========================================================================= */}
      {/* VIEW 3: MANAGE MANUALS & VERSION HISTORY */}
      {/* ========================================================================= */}
      {view === "manuals" && selectedLesson && (
        <div style={{ display: "flex", flexDirection: "column", gap: "2rem" }}>
          {/* Selected Lesson Status Header */}
          <Card style={{ backgroundColor: "var(--bg-parchment)", border: "1px solid var(--border-subtle)" }}>
            <CardContent style={{ padding: "1.5rem", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1rem" }}>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.4rem" }}>
                  <Badge variant={selectedLesson.status === "PUBLISHED" ? "forest" : "ochre"} size="sm">
                    {selectedLesson.status}
                  </Badge>
                  <Badge variant="default" size="sm">
                    {selectedLesson.difficulty_level}
                  </Badge>
                </div>
                <h3 style={{ fontFamily: "var(--font-serif)", fontSize: "1.4rem", margin: "0 0 0.25rem 0", color: "var(--text-primary)" }}>
                  {selectedLesson.title}
                </h3>
                <span style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
                  Lesson ID: <code>{selectedLesson.id}</code>
                </span>
              </div>

              <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap" }}>
                <Link href={`/lessons/${selectedLesson.id}`} target="_blank" style={{ textDecoration: "none" }}>
                  <Button variant="outline" size="sm">
                    👁 Preview Learner View ↗
                  </Button>
                </Link>

                {selectedLesson.status === "DRAFT" && (
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={publishingId === selectedLesson.id}
                    onClick={() => handlePublishLesson(selectedLesson.id)}
                  >
                    {publishingId === selectedLesson.id ? "Publishing..." : "✓ Publish Lesson"}
                  </Button>
                )}
              </div>
            </CardContent>
          </Card>

          {/* Upload New Manual Version Box */}
          <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-strong)" }}>
            <CardHeader>
              <CardTitle style={{ fontFamily: "var(--font-serif)", fontSize: "1.35rem" }}>
                Upload Workshop Instructional Manual (PDF)
              </CardTitle>
              <p style={{ color: "var(--text-secondary)", fontSize: "0.9rem", margin: "0.25rem 0 0 0" }}>
                Upload authentic PDF lecture notes, workshop treatises, or technique blueprints. Kaivinai automatically extracts text, performs page-aware chunking, generates 1024-dimensional embeddings, and activates the manual for grounded student Q&amp;A.
              </p>
            </CardHeader>

            <CardContent style={{ padding: "1.5rem" }}>
              {manualUploadError && (
                <Alert variant="error" title="Ingestion Failed" style={{ marginBottom: "1.25rem" }}>
                  {manualUploadError}
                </Alert>
              )}

              {manualUploadResult && (
                <Alert
                  variant={manualUploadResult.status === "FAILED" ? "error" : "success"}
                  title={manualUploadResult.status === "FAILED" ? "Manual Ingestion Error" : "Manual Activated Successfully"}
                  style={{ marginBottom: "1.25rem" }}
                >
                  {manualUploadResult.status === "FAILED" ? (
                    <div>
                      {manualUploadResult.error || "Unable to extract text from document."}
                      {manualUploadResult.is_scanned_only && (
                        <div style={{ marginTop: "0.4rem", fontWeight: 600 }}>
                          Document contains image scans without an embedded text layer.
                        </div>
                      )}
                    </div>
                  ) : (
                    <div>
                      Manual <strong>v{manualUploadResult.version_number}</strong> is now the active manual for this lesson!
                      Extracted <strong>{manualUploadResult.total_chunks} chunks</strong> across <strong>{manualUploadResult.total_pages} pages</strong> ({manualUploadResult.total_characters.toLocaleString()} characters).
                    </div>
                  )}
                </Alert>
              )}

              <form onSubmit={handleUploadManual} style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
                {/* File picker */}
                <div style={{ display: "flex", flexDirection: "column", gap: "0.4rem" }}>
                  <label style={{ fontSize: "0.875rem", fontWeight: 600, color: "var(--text-primary)" }}>
                    Select Workshop Manual PDF (Max 50MB) *
                  </label>
                  <input
                    type="file"
                    accept="application/pdf,.pdf"
                    onChange={handlePdfChange}
                    disabled={isUploadingManual}
                    style={{
                      padding: "0.75rem",
                      border: "1px dashed var(--border-strong)",
                      borderRadius: "var(--radius-sm)",
                      backgroundColor: "var(--bg-canvas)",
                      fontSize: "0.9rem",
                      cursor: "pointer",
                    }}
                  />
                  {pdfFile && (
                    <span style={{ fontSize: "0.85rem", color: "var(--color-forest)", fontWeight: 600 }}>
                      Selected: {pdfFile.name} ({(pdfFile.size / (1024 * 1024)).toFixed(2)} MB)
                    </span>
                  )}
                </div>

                {/* Optional Consent Deed Reference */}
                <Input
                  label="Consent Deed Reference ID (UUID)"
                  id="manual-consent-deed-id-input"
                  value={consentDeedId}
                  onChange={(e) => setConsentDeedId(e.target.value)}
                  placeholder="Active registered Consent Deed UUID..."
                  helperText="Provide your workshop's registered Consent Deed UUID if required for PDF upload and AI tutoring."
                  disabled={isUploadingManual}
                />

                {/* Consent Checkbox */}
                <div
                  style={{
                    padding: "1rem",
                    backgroundColor: "var(--bg-parchment)",
                    borderRadius: "var(--radius-sm)",
                    border: "1px solid var(--border-subtle)",
                  }}
                >
                  <label style={{ display: "flex", gap: "0.75rem", alignItems: "flex-start", cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={affirmativeConsent}
                      onChange={(e) => setAffirmativeConsent(e.target.checked)}
                      disabled={isUploadingManual}
                      style={{ marginTop: "0.2rem", width: "18px", height: "18px" }}
                    />
                    <span style={{ fontSize: "0.875rem", color: "var(--text-primary)", lineHeight: 1.5 }}>
                      <strong>Artisan Permission &amp; Learning Consent:</strong> I confirm that I have permission to share this workshop manual, and I authorize its processing for student learning and grounded AI tutoring under Kaivinai cultural standards.
                    </span>
                  </label>
                </div>

                {/* Progress banner */}
                {isUploadingManual && manualProgress && (
                  <div
                    style={{
                      padding: "0.85rem 1rem",
                      backgroundColor: "var(--color-ochre-light, #FAF4EB)",
                      borderRadius: "var(--radius-sm)",
                      border: "1px solid var(--color-ochre)",
                      color: "var(--color-ochre-hover, #A07028)",
                      fontSize: "0.9rem",
                      display: "flex",
                      alignItems: "center",
                      gap: "0.6rem",
                    }}
                  >
                    <span>🔄</span>
                    <strong>{manualProgress}</strong>
                  </div>
                )}

                {/* Submit button */}
                <div style={{ display: "flex", justifyContent: "flex-end" }}>
                  <Button
                    type="submit"
                    variant="primary"
                    disabled={isUploadingManual || !pdfFile || !affirmativeConsent}
                  >
                    {isUploadingManual ? "Processing & Activating..." : "Upload & Ingest Manual →"}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>

          {/* Active Manual Status & History */}
          <div>
            {manuals.filter((m) => m.is_active).map((activeM) => (
              <Card
                key={activeM.id}
                style={{
                  backgroundColor: "var(--bg-surface)",
                  border: "1px solid var(--color-forest)",
                  marginBottom: "1rem",
                }}
              >
                <CardContent style={{ padding: "1.25rem 1.5rem" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1rem" }}>
                    <div>
                      <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.35rem" }}>
                        <Badge variant="forest" size="sm">
                          ✓ Active Manual (v{activeM.version_number})
                        </Badge>
                        <span style={{ fontSize: "0.9rem", fontWeight: 600, color: "var(--color-forest)" }}>
                          Ready for Student Learning &amp; AI Tutoring
                        </span>
                      </div>
                      <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--text-secondary)" }}>
                        Includes <strong>{activeM.total_pages} pages</strong> and <strong>{activeM.total_chunks} verified text sections</strong> indexed for citation-grounded student questions.
                      </p>
                    </div>

                    <div style={{ display: "flex", gap: "0.6rem", alignItems: "center" }}>
                      <Link href={`/lessons/${selectedLesson.id}`} target="_blank" style={{ textDecoration: "none" }}>
                        <Button variant="outline" size="sm">
                          👁 Preview Learner View ↗
                        </Button>
                      </Link>
                      {selectedLesson.status === "DRAFT" && (
                        <Button
                          variant="primary"
                          size="sm"
                          disabled={publishingId === selectedLesson.id}
                          onClick={() => handlePublishLesson(selectedLesson.id)}
                        >
                          {publishingId === selectedLesson.id ? "Publishing..." : "✓ Publish Lesson"}
                        </Button>
                      )}
                    </div>
                  </div>
                </CardContent>
              </Card>
            ))}

            {/* Collapsed Version History */}
            {manuals.length > 0 && (
              <details style={{ marginTop: "0.75rem", cursor: "pointer" }}>
                <summary style={{ fontSize: "0.85rem", color: "var(--text-muted)", fontWeight: 500 }}>
                  View version archive ({manuals.length} {manuals.length === 1 ? "version" : "versions"} recorded)
                </summary>
                <div style={{ marginTop: "0.75rem", display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                  {manuals.map((m) => (
                    <div
                      key={m.id}
                      style={{
                        padding: "0.75rem 1rem",
                        backgroundColor: "var(--bg-surface)",
                        border: "1px solid var(--border-subtle)",
                        borderRadius: "var(--radius-sm)",
                        fontSize: "0.825rem",
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        color: "var(--text-secondary)",
                      }}
                    >
                      <span>
                        <strong>v{m.version_number}</strong> — {m.status} {m.is_active && "(Current Active)"} • {m.total_pages} pages • {m.total_chunks} chunks
                      </span>
                      {m.processing_error && (
                        <span style={{ color: "var(--color-crimson)" }}>
                          Error: {m.processing_error}
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              </details>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
