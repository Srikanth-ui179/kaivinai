"use client";

import React, { useState, useEffect } from "react";
import { LessonManualResponse } from "../../lib/types";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../ui/Card";

export interface LessonManualViewerProps {
  manual?: LessonManualResponse | null;
  documentUrl?: string | null;
  currentPage: number;
  onPageChange: (newPage: number) => void;
  isLoading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  citationNotice?: string | null;
  onDismissCitationNotice?: () => void;
}

export function LessonManualViewer({
  manual,
  documentUrl,
  currentPage,
  onPageChange,
  isLoading = false,
  error = null,
  onRetry,
  citationNotice = null,
  onDismissCitationNotice,
}: LessonManualViewerProps) {
  const [zoomLevel, setZoomLevel] = useState<number>(100);
  const [inputPage, setInputPage] = useState<string>(String(currentPage));

  const totalPages = manual?.total_pages || 1;

  // Sync internal input value with external page changes
  useEffect(() => {
    setInputPage(String(currentPage));
  }, [currentPage]);

  const handlePrevPage = () => {
    if (currentPage > 1) {
      onPageChange(currentPage - 1);
    }
  };

  const handleNextPage = () => {
    if (currentPage < totalPages) {
      onPageChange(currentPage + 1);
    }
  };

  const handlePageInputSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const parsed = parseInt(inputPage, 10);
    if (!isNaN(parsed) && parsed >= 1 && parsed <= totalPages) {
      onPageChange(parsed);
    } else {
      setInputPage(String(currentPage));
    }
  };

  // Zoom adjustments
  const handleZoomIn = () => {
    setZoomLevel((prev) => Math.min(prev + 25, 200));
  };

  const handleZoomOut = () => {
    setZoomLevel((prev) => Math.max(prev - 25, 50));
  };

  // Compute viewer source with page hash anchor
  const viewerSrc = documentUrl
    ? `${documentUrl}#page=${currentPage}&zoom=${zoomLevel}`
    : null;

  return (
    <Card
      style={{
        backgroundColor: "var(--bg-surface)",
        border: "1px solid var(--border-subtle)",
        overflow: "hidden",
        boxShadow: "var(--shadow-sm)",
        display: "flex",
        flexDirection: "column",
        height: "100%",
        minHeight: "600px",
      }}
    >
      {/* Header & Controls Bar */}
      <CardHeader
        style={{
          padding: "0.75rem 1.25rem",
          borderBottom: "1px solid var(--border-subtle)",
          backgroundColor: "var(--bg-parchment)",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "0.6rem",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", flexWrap: "wrap" }}>
          <CardTitle
            style={{
              fontSize: "1.05rem",
              color: "var(--text-primary)",
              fontFamily: "var(--font-serif)",
              margin: 0,
            }}
          >
            Instructional Manual
          </CardTitle>

          {manual && manual.is_active && (
            <Badge variant="forest" size="sm">
              Version {manual.version_number} (Active)
            </Badge>
          )}
        </div>

        {/* Page Navigation & Zoom Toolbar */}
        {manual && !isLoading && !error && (
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: "0.5rem",
              flexWrap: "wrap",
            }}
          >
            {/* Page Navigation */}
            <div
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "0.25rem",
                backgroundColor: "var(--bg-surface)",
                padding: "0.2rem 0.4rem",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <button
                type="button"
                onClick={handlePrevPage}
                disabled={currentPage <= 1}
                aria-label="Previous page"
                style={{
                  background: "none",
                  border: "none",
                  color: currentPage <= 1 ? "var(--text-muted)" : "var(--text-primary)",
                  cursor: currentPage <= 1 ? "not-allowed" : "pointer",
                  padding: "0.2rem 0.5rem",
                  fontSize: "0.95rem",
                  fontWeight: 700,
                  borderRadius: "var(--radius-xs)",
                }}
              >
                ‹
              </button>

              <form onSubmit={handlePageInputSubmit} style={{ display: "inline-flex", alignItems: "center" }}>
                <label htmlFor="manual-page-input" className="visually-hidden">
                  Current Page Number
                </label>
                <input
                  id="manual-page-input"
                  type="text"
                  inputMode="numeric"
                  value={inputPage}
                  onChange={(e) => setInputPage(e.target.value)}
                  onBlur={handlePageInputSubmit}
                  style={{
                    width: "2.75rem",
                    textAlign: "center",
                    fontSize: "0.85rem",
                    fontWeight: 600,
                    padding: "0.15rem 0.25rem",
                    border: "1px solid var(--border-subtle)",
                    borderRadius: "var(--radius-xs)",
                    backgroundColor: "var(--bg-canvas)",
                    color: "var(--text-primary)",
                  }}
                  aria-label={`Page number out of ${totalPages}`}
                />
                <span
                  style={{
                    fontSize: "0.85rem",
                    color: "var(--text-muted)",
                    padding: "0 0.4rem",
                  }}
                >
                  / {totalPages}
                </span>
              </form>

              <button
                type="button"
                onClick={handleNextPage}
                disabled={currentPage >= totalPages}
                aria-label="Next page"
                style={{
                  background: "none",
                  border: "none",
                  color: currentPage >= totalPages ? "var(--text-muted)" : "var(--text-primary)",
                  cursor: currentPage >= totalPages ? "not-allowed" : "pointer",
                  padding: "0.2rem 0.5rem",
                  fontSize: "0.95rem",
                  fontWeight: 700,
                  borderRadius: "var(--radius-xs)",
                }}
              >
                ›
              </button>
            </div>

            {/* Zoom Controls */}
            <div
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "0.25rem",
                backgroundColor: "var(--bg-surface)",
                padding: "0.2rem 0.4rem",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-subtle)",
              }}
            >
              <button
                type="button"
                onClick={handleZoomOut}
                disabled={zoomLevel <= 50}
                aria-label="Zoom out"
                style={{
                  background: "none",
                  border: "none",
                  cursor: zoomLevel <= 50 ? "not-allowed" : "pointer",
                  color: "var(--text-primary)",
                  padding: "0.15rem 0.4rem",
                  fontSize: "0.9rem",
                }}
              >
                −
              </button>
              <span style={{ fontSize: "0.8rem", color: "var(--text-muted)", minWidth: "2.8rem", textAlign: "center" }}>
                {zoomLevel}%
              </span>
              <button
                type="button"
                onClick={handleZoomIn}
                disabled={zoomLevel >= 200}
                aria-label="Zoom in"
                style={{
                  background: "none",
                  border: "none",
                  cursor: zoomLevel >= 200 ? "not-allowed" : "pointer",
                  color: "var(--text-primary)",
                  padding: "0.15rem 0.4rem",
                  fontSize: "0.9rem",
                }}
              >
                +
              </button>
            </div>

            {/* Open External / Download Link */}
            {documentUrl && (
              <a
                href={documentUrl}
                target="_blank"
                rel="noopener noreferrer"
                style={{
                  fontSize: "0.8rem",
                  color: "var(--color-terracotta)",
                  textDecoration: "none",
                  fontWeight: 600,
                  padding: "0.3rem 0.6rem",
                  backgroundColor: "var(--bg-surface)",
                  borderRadius: "var(--radius-sm)",
                  border: "1px solid var(--border-subtle)",
                }}
              >
                Open Tab ↗
              </a>
            )}
          </div>
        )}
      </CardHeader>

      {/* Citation Navigation Notice Banner */}
      {citationNotice && (
        <div
          style={{
            padding: "0.5rem 1rem",
            backgroundColor: "var(--color-terracotta-light)",
            borderBottom: "1px solid var(--border-subtle)",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            fontSize: "0.85rem",
            color: "var(--color-terracotta)",
            fontWeight: 600,
          }}
          role="status"
          aria-live="polite"
        >
          <span>📖 {citationNotice}</span>
          {onDismissCitationNotice && (
            <button
              type="button"
              onClick={onDismissCitationNotice}
              aria-label="Dismiss citation notification"
              style={{
                background: "none",
                border: "none",
                cursor: "pointer",
                color: "var(--color-terracotta)",
                fontWeight: 700,
                fontSize: "1rem",
                padding: "0 0.25rem",
              }}
            >
              ×
            </button>
          )}
        </div>
      )}

      {/* Main Document Body */}
      <CardContent style={{ padding: 0, flex: 1, display: "flex", flexDirection: "column" }}>
        {isLoading ? (
          <div
            style={{
              padding: "4rem 2rem",
              textAlign: "center",
              color: "var(--text-muted)",
              backgroundColor: "var(--bg-canvas)",
              flex: 1,
              display: "flex",
              flexDirection: "column",
              justifyContent: "center",
              alignItems: "center",
            }}
          >
            <div
              style={{
                width: "36px",
                height: "36px",
                border: "3px solid var(--border-subtle)",
                borderTopColor: "var(--color-terracotta)",
                borderRadius: "50%",
                animation: "spin 1s linear infinite",
                marginBottom: "1rem",
              }}
            />
            <p style={{ fontWeight: 600, color: "var(--text-primary)", margin: 0 }}>
              Loading Instructional Manual...
            </p>
            <p style={{ fontSize: "0.85rem", marginTop: "0.3rem" }}>
              Resolving secure document stream from archival vault.
            </p>
          </div>
        ) : error ? (
          <div
            style={{
              padding: "3.5rem 2rem",
              textAlign: "center",
              color: "var(--text-secondary)",
              backgroundColor: "var(--bg-canvas)",
              flex: 1,
              display: "flex",
              flexDirection: "column",
              justifyContent: "center",
              alignItems: "center",
            }}
            role="alert"
          >
            <p style={{ fontWeight: 600, fontSize: "1.05rem", color: "var(--color-crimson)", marginBottom: "0.5rem" }}>
              Unable to Load Instructional Manual
            </p>
            <p style={{ fontSize: "0.85rem", color: "var(--text-muted)", maxWidth: "420px", marginBottom: "1.25rem" }}>
              {error}
            </p>
            {onRetry && (
              <Button variant="outline" size="sm" onClick={onRetry}>
                Retry Document Stream
              </Button>
            )}
          </div>
        ) : !manual || !manual.is_active ? (
          <div
            style={{
              padding: "4rem 2rem",
              textAlign: "center",
              color: "var(--text-muted)",
              backgroundColor: "var(--bg-canvas)",
              flex: 1,
              display: "flex",
              flexDirection: "column",
              justifyContent: "center",
              alignItems: "center",
            }}
          >
            <p style={{ fontWeight: 600, fontSize: "1.1rem", color: "var(--text-primary)", marginBottom: "0.5rem" }}>
              No Published Manual Available
            </p>
            <p style={{ fontSize: "0.9rem", maxWidth: "460px", lineHeight: 1.5, margin: "0 auto" }}>
              The master artisan has not yet activated a published manual for this lesson. You can still ask the AI
              tutor questions once documentation is published.
            </p>
          </div>
        ) : viewerSrc ? (
          <div style={{ flex: 1, width: "100%", height: "100%", minHeight: "550px", position: "relative" }}>
            <iframe
              src={viewerSrc}
              title={`Instructional manual, version ${manual.version_number}, page ${currentPage}`}
              style={{
                width: "100%",
                height: "100%",
                minHeight: "550px",
                border: "none",
                backgroundColor: "#FFFFFF",
              }}
            />
          </div>
        ) : (
          <div
            style={{
              padding: "3.5rem 2rem",
              textAlign: "center",
              color: "var(--text-muted)",
              backgroundColor: "var(--bg-canvas)",
              flex: 1,
              display: "flex",
              flexDirection: "column",
              justifyContent: "center",
              alignItems: "center",
            }}
          >
            <p style={{ fontWeight: 600, color: "var(--text-primary)", marginBottom: "0.5rem" }}>
              Manual Metadata Registered
            </p>
            <p style={{ fontSize: "0.85rem", maxWidth: "420px", marginBottom: "1rem" }}>
              Active Manual Version {manual.version_number} ({manual.total_pages} pages). Secure viewing URL is
              refreshing.
            </p>
            {onRetry && (
              <Button variant="outline" size="sm" onClick={onRetry}>
                Fetch Document
              </Button>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
