"use client";

import React, { useState, useEffect, useCallback } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import {
  LessonDetailResponse,
  LessonManualDocumentResponse,
} from "../../../lib/types";
import { apiClient, KaivinaiAPIError } from "../../../lib/api";
import {
  LessonHeader,
  LessonVideoPlayer,
  LessonManualViewer,
  LessonAITutor,
} from "../../../components/lessons";
import { Alert } from "../../../components/ui/Alert";
import { Button } from "../../../components/ui/Button";
import { Card, CardContent } from "../../../components/ui/Card";

export default function StudentLessonPage() {
  const params = useParams();
  const router = useRouter();
  const lessonId = typeof params?.id === "string" ? params.id : "";

  const [lesson, setLesson] = useState<LessonDetailResponse | null>(null);
  const [manualDoc, setManualDoc] = useState<LessonManualDocumentResponse | null>(null);
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [citationNotice, setCitationNotice] = useState<string | null>(null);

  const [isLoadingLesson, setIsLoadingLesson] = useState<boolean>(true);
  const [isLoadingDoc, setIsLoadingDoc] = useState<boolean>(false);
  const [lessonError, setLessonError] = useState<string | null>(null);
  const [docError, setDocError] = useState<string | null>(null);
  const [isNotFoundOrDraft, setIsNotFoundOrDraft] = useState<boolean>(false);

  // Responsive tab view mode for mobile / compact screens
  const [activeTab, setActiveTab] = useState<"overview" | "manual" | "tutor">("overview");

  const loadLesson = useCallback(async () => {
    if (!lessonId) return;

    setIsLoadingLesson(true);
    setLessonError(null);
    setIsNotFoundOrDraft(false);

    try {
      const data = await apiClient.lessons.get(lessonId);
      setLesson(data);

      // If lesson has active manual, load document URL
      if (data.active_manual) {
        loadManualDocument(lessonId);
      }
    } catch (err: unknown) {
      if (err instanceof KaivinaiAPIError) {
        if (err.status === 404) {
          setIsNotFoundOrDraft(true);
          setLessonError(
            "This lesson was not found or is currently in draft status. Only published lessons are accessible to learners."
          );
        } else {
          setLessonError(err.message || "Failed to load lesson details.");
        }
      } else if (err instanceof Error) {
        setLessonError(err.message);
      } else {
        setLessonError("An unexpected error occurred while loading this lesson.");
      }
    } finally {
      setIsLoadingLesson(false);
    }
  }, [lessonId]);

  const loadManualDocument = async (id: string) => {
    setIsLoadingDoc(true);
    setDocError(null);

    try {
      const doc = await apiClient.lessons.getActiveManualDocument(id);
      setManualDoc(doc);
    } catch (err: unknown) {
      if (err instanceof KaivinaiAPIError) {
        if (err.status === 404) {
          setDocError("The craft manual document could not be located in secure storage.");
        } else {
          setDocError(err.message || "Unable to acquire a secure manual document link.");
        }
      } else if (err instanceof Error) {
        setDocError(err.message);
      } else {
        setDocError("Failed to load PDF manual document.");
      }
    } finally {
      setIsLoadingDoc(false);
    }
  };

  useEffect(() => {
    loadLesson();
  }, [loadLesson]);

  // Handle citation click from AI Tutor: navigates to physical PDF page
  const handleSelectPageFromCitation = (pageNumber: number) => {
    const totalPages = lesson?.active_manual?.total_pages || 1;
    const clampedPage = Math.max(1, Math.min(pageNumber, totalPages));

    setCurrentPage(clampedPage);
    setCitationNotice(
      `Navigated to Manual Page ${clampedPage} from verified AI tutor citation.`
    );

    // If on mobile/tablet and student is looking at the AI Tutor tab,
    // switch to the manual tab so they immediately see the cited page
    if (activeTab === "tutor") {
      setActiveTab("manual");
    }
  };

  // Loading Skeleton State
  if (isLoadingLesson) {
    return (
      <div className="app-container" style={{ padding: "2rem 1rem", minHeight: "70vh" }}>
        <div style={{ maxWidth: "1280px", margin: "0 auto" }}>
          {/* Header Skeleton */}
          <div
            style={{
              height: "140px",
              backgroundColor: "var(--bg-surface)",
              borderRadius: "var(--radius-sm)",
              border: "1px solid var(--border-subtle)",
              marginBottom: "1.5rem",
              animation: "pulse 1.5s infinite ease-in-out",
            }}
          />

          {/* 2-Column Grid Skeleton */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))",
              gap: "1.5rem",
            }}
          >
            <div
              style={{
                height: "500px",
                backgroundColor: "var(--bg-surface)",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-subtle)",
                animation: "pulse 1.5s infinite ease-in-out",
              }}
            />
            <div
              style={{
                height: "500px",
                backgroundColor: "var(--bg-surface)",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-subtle)",
                animation: "pulse 1.5s infinite ease-in-out",
              }}
            />
          </div>
        </div>
      </div>
    );
  }

  // Not Found / Unpublished Draft Lesson State
  if (isNotFoundOrDraft || !lesson) {
    return (
      <div className="app-container" style={{ padding: "3rem 1rem", minHeight: "70vh" }}>
        <div style={{ maxWidth: "680px", margin: "0 auto" }}>
          <Card
            style={{
              backgroundColor: "var(--bg-surface)",
              border: "1px solid var(--border-subtle)",
              textAlign: "center",
              padding: "2rem",
            }}
          >
            <CardContent>
              <div
                style={{
                  width: "3.5rem",
                  height: "3.5rem",
                  borderRadius: "50%",
                  backgroundColor: "var(--color-ochre-light)",
                  color: "var(--color-ochre)",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: "1.75rem",
                  margin: "0 auto 1.25rem auto",
                }}
              >
                🔒
              </div>
              <h1
                style={{
                  fontSize: "1.4rem",
                  fontWeight: 700,
                  color: "var(--text-primary)",
                  marginBottom: "0.75rem",
                }}
              >
                Lesson Unavailable or Unpublished
              </h1>
              <p
                style={{
                  fontSize: "0.95rem",
                  color: "var(--text-secondary)",
                  lineHeight: 1.5,
                  marginBottom: "1.75rem",
                }}
              >
                {lessonError ||
                  "This lesson cannot be found or has not been published yet. To ensure fidelity and ethical preservation, draft lessons are kept private to artisans."}
              </p>
              <div
                style={{
                  display: "flex",
                  gap: "1rem",
                  justifyContent: "center",
                  flexWrap: "wrap",
                }}
              >
                <Button variant="primary" onClick={() => router.push("/lessons")}>
                  Browse Published Lessons
                </Button>
                <Button variant="outline" onClick={() => router.push("/explore")}>
                  Explore Craft Archive
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    );
  }

  return (
    <div
      className="app-container"
      style={{
        padding: "1.5rem 1rem 3rem 1rem",
        maxWidth: "1400px",
        margin: "0 auto",
      }}
    >
      {/* 1. Lesson Header */}
      <LessonHeader lesson={lesson} />

      {/* Mobile Tab Navigation Switcher (<1024px) */}
      <div
        className="lesson-mobile-tabs"
        style={{
          display: "flex",
          gap: "0.5rem",
          marginBottom: "1.25rem",
          borderBottom: "1px solid var(--border-subtle)",
          paddingBottom: "0.5rem",
        }}
      >
        <button
          type="button"
          onClick={() => setActiveTab("overview")}
          style={{
            padding: "0.5rem 1rem",
            borderRadius: "var(--radius-sm)",
            border: "none",
            backgroundColor:
              activeTab === "overview" ? "var(--color-terracotta)" : "transparent",
            color: activeTab === "overview" ? "#ffffff" : "var(--text-secondary)",
            fontWeight: 600,
            fontSize: "0.85rem",
            cursor: "pointer",
            transition: "all 0.15s ease",
          }}
        >
          🎬 Video &amp; Overview
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("manual")}
          style={{
            padding: "0.5rem 1rem",
            borderRadius: "var(--radius-sm)",
            border: "none",
            backgroundColor:
              activeTab === "manual" ? "var(--color-terracotta)" : "transparent",
            color: activeTab === "manual" ? "#ffffff" : "var(--text-secondary)",
            fontWeight: 600,
            fontSize: "0.85rem",
            cursor: "pointer",
            transition: "all 0.15s ease",
          }}
        >
          📄 PDF Manual {lesson.active_manual ? `(p. ${currentPage})` : ""}
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("tutor")}
          style={{
            padding: "0.5rem 1rem",
            borderRadius: "var(--radius-sm)",
            border: "none",
            backgroundColor:
              activeTab === "tutor" ? "var(--color-terracotta)" : "transparent",
            color: activeTab === "tutor" ? "#ffffff" : "var(--text-secondary)",
            fontWeight: 600,
            fontSize: "0.85rem",
            cursor: "pointer",
            transition: "all 0.15s ease",
          }}
        >
          ✦ AI Craft Tutor
        </button>
      </div>

      {/* Main Content Layout */}
      <div
        className="lesson-workspace-layout"
        style={{
          display: "grid",
          gridTemplateColumns: "1.15fr 0.85fr",
          gap: "1.5rem",
          alignItems: "start",
        }}
      >
        {/* Left Column: Video & PDF Manual Viewer */}
        <section
          aria-label="Lesson Materials"
          className={`lesson-materials-column ${
            activeTab === "tutor" ? "hidden-on-mobile" : ""
          }`}
          style={{
            display: "flex",
            flexDirection: "column",
            gap: "1.5rem",
          }}
        >
          {/* Video Demonstration */}
          <div className={activeTab === "manual" ? "hidden-on-mobile" : ""}>
            <LessonVideoPlayer
              videoExternalUrl={lesson.video_external_url}
              videoMediaId={lesson.video_media_id}
              title={lesson.title}
            />
          </div>

          {/* PDF Manual Viewer */}
          <div className={activeTab === "overview" ? "hidden-on-mobile" : ""}>
            <LessonManualViewer
              manual={lesson.active_manual}
              documentUrl={manualDoc?.document_url}
              currentPage={currentPage}
              onPageChange={(p) => setCurrentPage(p)}
              isLoading={isLoadingDoc}
              error={docError}
              onRetry={() => loadManualDocument(lesson.id)}
              citationNotice={citationNotice}
              onDismissCitationNotice={() => setCitationNotice(null)}
            />
          </div>
        </section>

        {/* Right Column: Grounded AI Tutor */}
        <section
          aria-label="AI Tutor Guidance"
          className={`lesson-tutor-column ${
            activeTab !== "tutor" ? "hidden-on-mobile" : ""
          }`}
          style={{
            position: "sticky",
            top: "calc(var(--header-height) + 1rem)",
            height: "calc(100vh - var(--header-height) - 2.5rem)",
            minHeight: "600px",
          }}
        >
          <LessonAITutor
            lessonId={lesson.id}
            activeManualVersion={lesson.active_manual?.version_number}
            hasActiveManual={!!lesson.active_manual}
            onSelectPage={handleSelectPageFromCitation}
          />
        </section>
      </div>

      <style jsx global>{`
        @media (max-width: 1024px) {
          .lesson-workspace-layout {
            grid-template-columns: 1fr !important;
          }
          .lesson-tutor-column {
            position: static !important;
            height: auto !important;
          }
          .hidden-on-mobile {
            display: none !important;
          }
          .lesson-mobile-tabs {
            display: flex !important;
          }
        }
        @media (min-width: 1025px) {
          .lesson-mobile-tabs {
            display: none !important;
          }
          .hidden-on-mobile {
            display: block !important;
          }
        }
        @keyframes pulse {
          0%,
          100% {
            opacity: 1;
          }
          50% {
            opacity: 0.55;
          }
        }
        @keyframes spin {
          from {
            transform: rotate(0deg);
          }
          to {
            transform: rotate(360deg);
          }
        }
      `}</style>
    </div>
  );
}
