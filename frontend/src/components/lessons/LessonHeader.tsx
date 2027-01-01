"use client";

import React, { useState } from "react";
import Link from "next/link";
import { LessonDetailResponse } from "../../lib/types";
import { Badge } from "../ui/Badge";
import { Card, CardHeader } from "../ui/Card";

export interface LessonHeaderProps {
  lesson: LessonDetailResponse;
}

export function LessonHeader({ lesson }: LessonHeaderProps) {
  const [isDescriptionExpanded, setIsDescriptionExpanded] = useState(false);

  const difficultyVariant =
    lesson.difficulty_level === "BEGINNER"
      ? "forest"
      : lesson.difficulty_level === "INTERMEDIATE"
        ? "ochre"
        : "terracotta";

  const description = lesson.description?.trim();
  const isLongDescription = description && description.length > 220;
  const displayedDescription =
    isLongDescription && !isDescriptionExpanded
      ? `${description.slice(0, 220)}...`
      : description;

  return (
    <Card
      style={{
        backgroundColor: "var(--bg-surface)",
        border: "1px solid var(--border-subtle)",
        marginBottom: "1.5rem",
        boxShadow: "var(--shadow-sm)",
      }}
    >
      <CardHeader style={{ padding: "1.5rem" }}>
        {/* Navigation Breadcrumb */}
        <nav aria-label="Breadcrumb" style={{ marginBottom: "0.75rem" }}>
          <ol
            style={{
              display: "flex",
              alignItems: "center",
              gap: "0.5rem",
              listStyle: "none",
              padding: 0,
              margin: 0,
              fontSize: "0.85rem",
              color: "var(--text-muted)",
            }}
          >
            <li>
              <Link
                href="/explore"
                style={{
                  color: "var(--text-muted)",
                  textDecoration: "none",
                }}
              >
                Archive
              </Link>
            </li>
            <li aria-hidden="true">/</li>
            <li>
              <Link
                href="/lessons"
                style={{
                  color: "var(--text-muted)",
                  textDecoration: "none",
                }}
              >
                Lessons
              </Link>
            </li>
            <li aria-hidden="true">/</li>
            <li
              aria-current="page"
              style={{
                color: "var(--text-primary)",
                fontWeight: 600,
              }}
            >
              {lesson.title}
            </li>
          </ol>
        </nav>

        {/* Badges & Meta */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "0.6rem",
            marginBottom: "0.75rem",
          }}
        >
          {lesson.tradition_name && (
            <Badge variant="terracotta" size="sm">
              {lesson.tradition_name}
            </Badge>
          )}
          <Badge variant={difficultyVariant} size="sm">
            {lesson.difficulty_level}
          </Badge>
          {lesson.active_manual ? (
            <Badge variant="forest" size="sm">
              Manual v{lesson.active_manual.version_number} ({lesson.active_manual.total_pages} {lesson.active_manual.total_pages === 1 ? "page" : "pages"})
            </Badge>
          ) : (
            <Badge variant="slate" size="sm">
              Manual Pending
            </Badge>
          )}
        </div>

        {/* Main Title */}
        <h1
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: "clamp(1.5rem, 3vw, 2.25rem)",
            color: "var(--text-primary)",
            lineHeight: 1.25,
            margin: "0 0 0.5rem 0",
            fontWeight: 700,
          }}
        >
          {lesson.title}
        </h1>

        {/* Artisan Attribution */}
        {lesson.artisan_name && (
          <p
            style={{
              fontSize: "0.95rem",
              color: "var(--color-terracotta)",
              fontWeight: 600,
              margin: "0 0 0.85rem 0",
              display: "flex",
              alignItems: "center",
              gap: "0.4rem",
            }}
          >
            <span>Master Artisan:</span>
            <span style={{ color: "var(--text-primary)" }}>{lesson.artisan_name}</span>
          </p>
        )}

        {/* Description */}
        {description && (
          <div
            style={{
              fontSize: "0.95rem",
              color: "var(--text-secondary)",
              lineHeight: 1.6,
              maxWidth: "850px",
            }}
          >
            <p style={{ margin: 0 }}>{displayedDescription}</p>
            {isLongDescription && (
              <button
                type="button"
                onClick={() => setIsDescriptionExpanded(!isDescriptionExpanded)}
                style={{
                  background: "none",
                  border: "none",
                  color: "var(--color-terracotta)",
                  fontWeight: 600,
                  fontSize: "0.85rem",
                  cursor: "pointer",
                  padding: "0.3rem 0 0 0",
                  textDecoration: "underline",
                }}
                aria-expanded={isDescriptionExpanded}
              >
                {isDescriptionExpanded ? "Show less" : "Read full description"}
              </button>
            )}
          </div>
        )}
      </CardHeader>
    </Card>
  );
}
