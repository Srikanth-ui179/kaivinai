"use client";

import React, { useEffect, useRef, useState } from "react";
import { EvidenceStreamResponse } from "../../lib/types";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../ui/Card";

export interface EvidencePlayerProps {
  evidence: EvidenceStreamResponse;
  transcriptExcerpt?: string | null;
  artisanName?: string | null;
  traditionName?: string | null;
}

export function EvidencePlayer({
  evidence,
  transcriptExcerpt,
  artisanName,
  traditionName,
}: EvidencePlayerProps) {
  const mediaRef = useRef<HTMLVideoElement | HTMLAudioElement | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [isLoopingSegment, setIsLoopingSegment] = useState(false);

  const startSec = evidence.start_ms != null ? evidence.start_ms / 1000 : null;
  const endSec = evidence.end_ms != null ? evidence.end_ms / 1000 : null;

  // Jump to start code on initial load if available
  useEffect(() => {
    if (mediaRef.current && startSec != null) {
      mediaRef.current.currentTime = startSec;
    }
  }, [evidence.presigned_url, startSec]);

  // Handle segment looping
  const handleTimeUpdate = () => {
    if (!mediaRef.current) return;
    const curr = mediaRef.current.currentTime;
    setCurrentTime(curr);

    if (isLoopingSegment && endSec != null && curr >= endSec) {
      mediaRef.current.currentTime = startSec ?? 0;
      mediaRef.current.play();
    }
  };

  const handleLoadedMetadata = () => {
    if (mediaRef.current) {
      setDuration(mediaRef.current.duration);
      if (startSec != null) {
        mediaRef.current.currentTime = startSec;
      }
    }
  };

  const seekToSegment = () => {
    if (mediaRef.current && startSec != null) {
      mediaRef.current.currentTime = startSec;
      mediaRef.current.play();
      setIsPlaying(true);
    }
  };

  const formatTime = (secs: number) => {
    const mins = Math.floor(secs / 60);
    const remainingSecs = Math.floor(secs % 60);
    return `${mins.toString().padStart(2, "0")}:${remainingSecs.toString().padStart(2, "0")}`;
  };

  const hasBoundingBox =
    evidence.box_x != null &&
    evidence.box_y != null &&
    evidence.box_w != null &&
    evidence.box_h != null;

  const isVideo = evidence.media_type.toUpperCase().includes("VIDEO");
  const isAudio = evidence.media_type.toUpperCase().includes("AUDIO");
  const isImage = evidence.media_type.toUpperCase().includes("IMAGE");

  return (
    <div style={{ display: "grid", gridTemplateColumns: "1fr", gap: "2rem" }}>
      {/* Player Viewport Card */}
      <Card style={{ overflow: "hidden", backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)" }}>
        <CardHeader
          style={{
            backgroundColor: "var(--color-ink)",
            color: "#FFFFFF",
            padding: "0.85rem 1.35rem",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "0.5rem",
          }}
        >
          <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}>
            <Badge variant="terracotta" size="sm">
              {evidence.media_type}
            </Badge>
            <span style={{ fontSize: "0.825rem", color: "#E2E8F0", fontFamily: "var(--font-sans)" }}>
              Opaque Ref: <code>{evidence.evidence_ref.slice(0, 16)}...</code>
            </span>
          </div>

          {startSec != null && endSec != null && (
            <Badge variant="ochre" size="sm">
              Segment: {formatTime(startSec)} - {formatTime(endSec)}
            </Badge>
          )}
        </CardHeader>

        {/* Media Canvas Container */}
        <div
          style={{
            position: "relative",
            width: "100%",
            backgroundColor: "#171513",
            minHeight: isAudio ? "120px" : "380px",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          {isVideo && (
            <video
              ref={mediaRef as React.RefObject<HTMLVideoElement>}
              src={evidence.presigned_url}
              controls
              onTimeUpdate={handleTimeUpdate}
              onLoadedMetadata={handleLoadedMetadata}
              onPlay={() => setIsPlaying(true)}
              onPause={() => setIsPlaying(false)}
              style={{ width: "100%", maxHeight: "560px", display: "block" }}
              aria-label="Verified artisan demonstration video"
            >
              Your browser does not support HTML5 video streaming.
            </video>
          )}

          {isAudio && (
            <div style={{ width: "100%", padding: "2.5rem 2rem", textAlign: "center" }}>
              <div style={{ marginBottom: "1rem", color: "#F7F2E8", fontSize: "0.95rem" }}>
                🎙️ Master Artisan Audio Testimony & Spoken Formula
              </div>
              <audio
                ref={mediaRef as React.RefObject<HTMLAudioElement>}
                src={evidence.presigned_url}
                controls
                onTimeUpdate={handleTimeUpdate}
                onLoadedMetadata={handleLoadedMetadata}
                onPlay={() => setIsPlaying(true)}
                onPause={() => setIsPlaying(false)}
                style={{ width: "100%", maxWidth: "600px" }}
                aria-label="Verified artisan audio recording"
              >
                Your browser does not support HTML5 audio playback.
              </audio>
            </div>
          )}

          {isImage && (
            <div style={{ position: "relative", width: "100%", textAlign: "center", padding: "1rem" }}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={evidence.presigned_url}
                alt="Documented craft master visual keyframe"
                style={{ maxWidth: "100%", maxHeight: "540px", objectFit: "contain" }}
              />
            </div>
          )}

          {/* Spatial Bounding Box SVG Overlay */}
          {hasBoundingBox && (isVideo || isImage) && (
            <svg
              viewBox="0 0 100 100"
              preserveAspectRatio="none"
              style={{
                position: "absolute",
                top: 0,
                left: 0,
                width: "100%",
                height: "100%",
                pointerEvents: "none",
              }}
              aria-hidden="true"
            >
              <rect
                x={`${(evidence.box_x ?? 0) * 100}%`}
                y={`${(evidence.box_y ?? 0) * 100}%`}
                width={`${(evidence.box_w ?? 0) * 100}%`}
                height={`${(evidence.box_h ?? 0) * 100}%`}
                fill="rgba(185, 78, 53, 0.25)"
                stroke="var(--color-terracotta)"
                strokeWidth="0.8"
                strokeDasharray="2,2"
              />
              <text
                x={`${(evidence.box_x ?? 0) * 100 + 1}%`}
                y={`${(evidence.box_y ?? 0) * 100 + 4}%`}
                fill="#ffffff"
                fontSize="3"
                fontFamily="sans-serif"
                fontWeight="bold"
              >
                Tactile Focus
              </text>
            </svg>
          )}
        </div>

        {/* Player Navigation & Loop Controls */}
        {(isVideo || isAudio) && (
          <div
            style={{
              padding: "1rem 1.25rem",
              backgroundColor: "var(--bg-parchment)",
              borderTop: "1px solid var(--border-subtle)",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: "0.75rem",
            }}
          >
            <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}>
              {startSec != null && (
                <Button variant="secondary" size="sm" onClick={seekToSegment}>
                  ▶ Jump to Verified Anchor ({formatTime(startSec)})
                </Button>
              )}

              {startSec != null && endSec != null && (
                <Button
                  variant={isLoopingSegment ? "primary" : "outline"}
                  size="sm"
                  onClick={() => setIsLoopingSegment(!isLoopingSegment)}
                  aria-pressed={isLoopingSegment}
                >
                  🔁 {isLoopingSegment ? "Looping Active" : "Loop Segment"}
                </Button>
              )}
            </div>

            <div style={{ fontSize: "0.85rem", color: "var(--text-secondary)" }}>
              Position: <strong>{formatTime(currentTime)}</strong> / {formatTime(duration)}
            </div>
          </div>
        )}
      </Card>

      {/* Attribution, Consent Rights & Verified Transcript Dock */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: "1.75rem" }}>
        {/* Attribution & Rights Card */}
        <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)" }}>
          <CardHeader>
            <CardTitle style={{ fontSize: "1.15rem", fontFamily: "var(--font-serif)" }}>
              Evidence Rights & Vault Provenance
            </CardTitle>
          </CardHeader>
          <CardContent style={{ fontSize: "0.9rem" }}>
            <div style={{ marginBottom: "0.85rem" }}>
              <span style={{ color: "var(--text-muted)", display: "block", fontSize: "0.78rem" }}>Craft Tradition</span>
              <strong style={{ color: "var(--text-primary)" }}>{traditionName || "Recorded Tradition Provenance"}</strong>
            </div>

            <div style={{ marginBottom: "0.85rem" }}>
              <span style={{ color: "var(--text-muted)", display: "block", fontSize: "0.78rem" }}>Contributing Artisan</span>
              <strong style={{ color: "var(--text-primary)" }}>{artisanName || "Verified Living Artisan Contributor"}</strong>
            </div>

            <div style={{ marginBottom: "0.85rem" }}>
              <span style={{ color: "var(--text-muted)", display: "block", fontSize: "0.78rem" }}>Consent Delivery Scope</span>
              <Badge variant="forest" size="sm">
                {evidence.delivery_rights && typeof evidence.delivery_rights === "object"
                  ? String((evidence.delivery_rights as Record<string, unknown>).scope || "Educational Stream Authorized")
                  : "Educational Stream Authorized"}
              </Badge>
            </div>

            <div
              style={{
                backgroundColor: "var(--bg-parchment)",
                padding: "0.75rem 0.9rem",
                borderRadius: "var(--radius-sm)",
                fontSize: "0.8rem",
                color: "var(--text-secondary)",
                border: "1px solid var(--border-subtle)",
                lineHeight: 1.5,
              }}
            >
              🔒 <strong>Vault Invariant:</strong> Stream URL generated via time-limited pre-signed access (expires in {evidence.expires_in_seconds}s). Internal S3 master keys remain cryptographically isolated.
            </div>
          </CardContent>
        </Card>

        {/* Synchronized Verified Transcript Card */}
        <Card style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)" }}>
          <CardHeader>
            <CardTitle style={{ fontSize: "1.15rem", fontFamily: "var(--font-serif)" }}>
              Verified Audio-Visual Transcript
            </CardTitle>
          </CardHeader>
          <CardContent>
            {transcriptExcerpt ? (
              <blockquote
                style={{
                  borderLeft: "3px solid var(--color-terracotta)",
                  padding: "0.85rem 1.15rem",
                  margin: "0.5rem 0",
                  fontStyle: "italic",
                  lineHeight: 1.6,
                  color: "var(--text-primary)",
                  backgroundColor: "var(--bg-parchment)",
                  borderRadius: "0 var(--radius-sm) var(--radius-sm) 0",
                }}
              >
                &ldquo;{transcriptExcerpt}&rdquo;
              </blockquote>
            ) : (
              <p style={{ color: "var(--text-secondary)", fontSize: "0.9rem", fontStyle: "italic", lineHeight: 1.6 }}>
                No accompanying text transcript was provided for this evidence reference. The media player streams the authoritative primary recording directly from the vault.
              </p>
            )}

            {hasBoundingBox && (
              <div style={{ marginTop: "1rem" }}>
                <Badge variant="terracotta" size="sm">
                  Spatial Coordinate Overlay Active
                </Badge>
                <p style={{ fontSize: "0.8rem", color: "var(--text-muted)", marginTop: "0.3rem" }}>
                  Bounding box coordinates: ({evidence.box_x?.toFixed(2)}, {evidence.box_y?.toFixed(2)}) width {evidence.box_w?.toFixed(2)}, height {evidence.box_h?.toFixed(2)}
                </p>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
