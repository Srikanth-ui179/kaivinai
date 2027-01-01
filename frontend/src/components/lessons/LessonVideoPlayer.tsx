"use client";

import React, { useMemo } from "react";
import { Badge } from "../ui/Badge";
import { Card, CardContent, CardHeader, CardTitle } from "../ui/Card";

export interface LessonVideoPlayerProps {
  videoExternalUrl?: string | null;
  videoMediaId?: string | null;
  title: string;
}

export type SafeVideoSource =
  | { type: "youtube"; embedUrl: string }
  | { type: "vimeo"; embedUrl: string }
  | { type: "direct"; streamUrl: string }
  | { type: "vault"; mediaId: string }
  | { type: "invalid"; error: string }
  | { type: "empty" };

export function resolveSafeVideoSource(
  externalUrl?: string | null,
  mediaId?: string | null
): SafeVideoSource {
  if (externalUrl && externalUrl.trim()) {
    const raw = externalUrl.trim();

    // 1. Strict scheme validation: ONLY https:
    let parsed: URL;
    try {
      parsed = new URL(raw);
    } catch {
      return { type: "invalid", error: "Malformed video URL scheme." };
    }

    if (parsed.protocol !== "https:") {
      return {
        type: "invalid",
        error: "Unsafe protocol. Only secure HTTPS video sources are permitted.",
      };
    }

    const host = parsed.hostname.toLowerCase();

    // 2. YouTube Parsing
    if (
      host === "www.youtube.com" ||
      host === "youtube.com" ||
      host === "m.youtube.com" ||
      host === "www.youtube-nocookie.com"
    ) {
      let videoId = parsed.searchParams.get("v");
      if (!videoId && parsed.pathname.startsWith("/embed/")) {
        videoId = parsed.pathname.split("/embed/")[1]?.split("/")[0] || null;
      }
      if (videoId && /^[a-zA-Z0-9_-]{11}$/.test(videoId)) {
        return {
          type: "youtube",
          embedUrl: `https://www.youtube-nocookie.com/embed/${videoId}?rel=0&modestbranding=1`,
        };
      }
      return { type: "invalid", error: "Invalid YouTube video identifier." };
    }

    if (host === "youtu.be") {
      const videoId = parsed.pathname.slice(1).split("/")[0]?.split("?")[0];
      if (videoId && /^[a-zA-Z0-9_-]{11}$/.test(videoId)) {
        return {
          type: "youtube",
          embedUrl: `https://www.youtube-nocookie.com/embed/${videoId}?rel=0&modestbranding=1`,
        };
      }
      return { type: "invalid", error: "Invalid YouTube short-link video identifier." };
    }

    // 3. Vimeo Parsing
    if (host === "vimeo.com" || host === "www.vimeo.com" || host === "player.vimeo.com") {
      const segments = parsed.pathname.split("/").filter(Boolean);
      const videoId = segments[segments.length - 1];
      if (videoId && /^\d+$/.test(videoId)) {
        return {
          type: "vimeo",
          embedUrl: `https://player.vimeo.com/video/${videoId}?dnt=1&app_id=122963`,
        };
      }
      return { type: "invalid", error: "Invalid Vimeo video identifier." };
    }

    // 4. Direct MP4 / WebM video files over approved HTTPS
    if (parsed.pathname.endsWith(".mp4") || parsed.pathname.endsWith(".webm")) {
      return { type: "direct", streamUrl: raw };
    }

    return {
      type: "invalid",
      error: `Unsupported video host '${host}'. Approved hosts include YouTube, Vimeo, or direct MP4/WebM files.`,
    };
  }

  if (mediaId && mediaId.trim()) {
    return { type: "vault", mediaId: mediaId.trim() };
  }

  return { type: "empty" };
}

export function LessonVideoPlayer({
  videoExternalUrl,
  videoMediaId,
  title,
}: LessonVideoPlayerProps) {
  const source = useMemo(
    () => resolveSafeVideoSource(videoExternalUrl, videoMediaId),
    [videoExternalUrl, videoMediaId]
  );

  return (
    <Card
      style={{
        backgroundColor: "var(--bg-surface)",
        border: "1px solid var(--border-subtle)",
        overflow: "hidden",
        boxShadow: "var(--shadow-sm)",
      }}
    >
      <CardHeader
        style={{
          padding: "0.85rem 1.25rem",
          borderBottom: "1px solid var(--border-subtle)",
          backgroundColor: "var(--bg-parchment)",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "0.5rem",
        }}
      >
        <CardTitle
          style={{
            fontSize: "1.05rem",
            color: "var(--text-primary)",
            fontFamily: "var(--font-serif)",
            display: "flex",
            alignItems: "center",
            gap: "0.5rem",
            margin: 0,
          }}
        >
          <span>Craft Demonstration Video</span>
        </CardTitle>
        <Badge variant={source.type === "empty" || source.type === "invalid" ? "slate" : "terracotta"} size="sm">
          {source.type === "youtube"
            ? "YouTube"
            : source.type === "vimeo"
              ? "Vimeo"
              : source.type === "direct"
                ? "Direct Stream"
                : source.type === "vault"
                  ? "Archival Vault"
                  : "Unavailable"}
        </Badge>
      </CardHeader>

      <CardContent style={{ padding: 0 }}>
        {source.type === "youtube" || source.type === "vimeo" ? (
          <div
            style={{
              position: "relative",
              width: "100%",
              paddingBottom: "56.25%", // 16:9 Aspect Ratio
              backgroundColor: "#000000",
            }}
          >
            <iframe
              src={source.embedUrl}
              title={`Demonstration video: ${title}`}
              style={{
                position: "absolute",
                top: 0,
                left: 0,
                width: "100%",
                height: "100%",
                border: "none",
              }}
              allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
              allowFullScreen
            />
          </div>
        ) : source.type === "direct" ? (
          <div
            style={{
              position: "relative",
              width: "100%",
              paddingBottom: "56.25%",
              backgroundColor: "#000000",
            }}
          >
            <video
              controls
              style={{
                position: "absolute",
                top: 0,
                left: 0,
                width: "100%",
                height: "100%",
              }}
              aria-label={`Video demonstration: ${title}`}
            >
              <source src={source.streamUrl} type="video/mp4" />
              Your browser does not support the video tag.
            </video>
          </div>
        ) : source.type === "vault" ? (
          <div
            style={{
              padding: "3rem 1.5rem",
              textAlign: "center",
              backgroundColor: "var(--bg-canvas)",
              color: "var(--text-secondary)",
            }}
          >
            <p style={{ fontWeight: 600, fontSize: "1.05rem", color: "var(--text-primary)", marginBottom: "0.5rem" }}>
              Vault Media Asset Registered
            </p>
            <p style={{ fontSize: "0.85rem", color: "var(--text-muted)", maxWidth: "480px", margin: "0 auto" }}>
              Demonstration video is archived under media asset identity{" "}
              <code style={{ fontFamily: "monospace" }}>{source.mediaId.slice(0, 8)}...</code>.
            </p>
          </div>
        ) : source.type === "invalid" ? (
          <div
            style={{
              padding: "2.5rem 1.5rem",
              textAlign: "center",
              backgroundColor: "var(--bg-canvas)",
              color: "var(--color-crimson)",
            }}
            role="alert"
          >
            <p style={{ fontWeight: 600, fontSize: "1rem", marginBottom: "0.4rem" }}>
              Unable to Embed External Video
            </p>
            <p style={{ fontSize: "0.85rem", color: "var(--text-muted)", maxWidth: "500px", margin: "0 auto" }}>
              {source.error}
            </p>
          </div>
        ) : (
          <div
            style={{
              padding: "3.5rem 1.5rem",
              textAlign: "center",
              backgroundColor: "var(--bg-canvas)",
              color: "var(--text-muted)",
            }}
          >
            <p style={{ fontWeight: 600, fontSize: "1.05rem", color: "var(--text-primary)", marginBottom: "0.4rem" }}>
              No Demonstration Video Attached
            </p>
            <p style={{ fontSize: "0.85rem", maxWidth: "480px", margin: "0 auto" }}>
              This craft lesson is supported by the accompanying instructional manual and grounded AI tutor.
            </p>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
