"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { LessonSummaryResponse } from "../../lib/types";
import { apiClient, KaivinaiAPIError } from "../../lib/api";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/Card";
import { Alert } from "../../components/ui/Alert";

const TRADITION_NAMES: Record<string, string> = {
  "0192a000-0000-7000-8000-000000000004": "Sikalnayakanpet Kalamkari",
  "0192a000-0000-7000-8000-000000000001": "Thanjavur Traditional Craft",
  "0192a000-0000-7000-8000-000000000002": "Swamimalai Bronze Casting",
  "0192a000-0000-7000-8000-000000000003": "Traditional Wood Carving",
  "0192a000-0000-7000-8000-000000000005": "Kanchipuram Silk Weaving",
  "sikalnayakanpet_kalamkari": "Sikalnayakanpet Kalamkari",
  "thanjavur_craft": "Thanjavur Traditional Craft",
  "swamimalai_bronze": "Swamimalai Bronze Casting",
  "wood_carving": "Traditional Wood Carving",
  "kanchipuram_silk": "Kanchipuram Silk Weaving",
};

function formatTradition(id: string): string {
  return TRADITION_NAMES[id] || id.replace(/_/g, " ");
}

export default function LessonCatalogPage() {
  const [lessons, setLessons] = useState<LessonSummaryResponse[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [filterDifficulty, setFilterDifficulty] = useState<string>("ALL");
  const [filterManualOnly, setFilterManualOnly] = useState<boolean>(false);

  useEffect(() => {
    loadPublishedLessons();
  }, []);

  const loadPublishedLessons = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await apiClient.lessons.list({ limit: 50 });
      setLessons(data || []);
    } catch (err: unknown) {
      if (err instanceof KaivinaiAPIError) {
        setError(err.message || "Failed to load lessons.");
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Unable to connect to the Kaivinai lesson archive.");
      }
    } finally {
      setIsLoading(false);
    }
  };

  const filteredLessons = lessons.filter((lesson) => {
    if (filterDifficulty !== "ALL" && lesson.difficulty_level !== filterDifficulty) {
      return false;
    }
    if (filterManualOnly && !lesson.has_active_manual) {
      return false;
    }
    return true;
  });

  return (
    <div
      className="app-container"
      style={{
        padding: "2rem 1rem 4rem 1rem",
        maxWidth: "1280px",
        margin: "0 auto",
      }}
    >
      {/* Header Banner */}
      <div style={{ marginBottom: "2rem" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.5rem" }}>
          <Badge variant="terracotta" size="sm">
            Visual Craft Learning
          </Badge>
          <span style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
            Living Artisan Knowledge
          </span>
        </div>
        <h1
          style={{
            fontSize: "2.1rem",
            fontWeight: 800,
            color: "var(--text-primary)",
            margin: "0 0 0.5rem 0",
            letterSpacing: "-0.02em",
          }}
        >
          Master Craft Lessons &amp; Manuals
        </h1>
        <p
          style={{
            fontSize: "1.05rem",
            color: "var(--text-secondary)",
            maxWidth: "780px",
            lineHeight: 1.5,
            margin: 0,
          }}
        >
          Immerse yourself in step-by-step master artisan demonstrations paired with authentic,
          page-aware workshop manuals and grounded AI tutoring.
        </p>
      </div>

      {/* Filter and Search Bar */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: "1rem",
          padding: "1rem 1.25rem",
          backgroundColor: "var(--bg-surface)",
          border: "1px solid var(--border-subtle)",
          borderRadius: "var(--radius-sm)",
          marginBottom: "2rem",
          boxShadow: "var(--shadow-sm)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", flexWrap: "wrap" }}>
          <span style={{ fontSize: "0.85rem", fontWeight: 600, color: "var(--text-muted)" }}>
            Difficulty:
          </span>
          {["ALL", "BEGINNER", "INTERMEDIATE", "ADVANCED"].map((diff) => (
            <button
              key={diff}
              type="button"
              onClick={() => setFilterDifficulty(diff)}
              style={{
                padding: "0.35rem 0.75rem",
                borderRadius: "var(--radius-sm)",
                border: "1px solid",
                borderColor:
                  filterDifficulty === diff ? "var(--color-terracotta)" : "var(--border-subtle)",
                backgroundColor:
                  filterDifficulty === diff ? "var(--color-terracotta)" : "var(--bg-canvas)",
                color: filterDifficulty === diff ? "#ffffff" : "var(--text-primary)",
                fontSize: "0.8rem",
                fontWeight: 600,
                cursor: "pointer",
                transition: "all 0.15s ease",
              }}
            >
              {diff === "ALL" ? "All Levels" : diff.charAt(0) + diff.slice(1).toLowerCase()}
            </button>
          ))}
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
          <label
            style={{
              display: "flex",
              alignItems: "center",
              gap: "0.4rem",
              fontSize: "0.85rem",
              color: "var(--text-secondary)",
              cursor: "pointer",
            }}
          >
            <input
              type="checkbox"
              checked={filterManualOnly}
              onChange={(e) => setFilterManualOnly(e.target.checked)}
              style={{ accentColor: "var(--color-terracotta)" }}
            />
            Has Verified Manual &amp; AI Tutor
          </label>
        </div>
      </div>

      {/* Error state */}
      {error && (
        <div style={{ marginBottom: "2rem" }}>
          <Alert variant="error" title="Failed to Load Lessons">
            <p style={{ margin: "0 0 0.5rem 0" }}>{error}</p>
            <Button size="sm" variant="outline" onClick={loadPublishedLessons}>
              ↻ Retry Loading
            </Button>
          </Alert>
        </div>
      )}

      {/* Loading state */}
      {isLoading ? (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(340px, 1fr))",
            gap: "1.5rem",
          }}
        >
          {[1, 2, 3].map((n) => (
            <Card
              key={n}
              style={{
                height: "220px",
                backgroundColor: "var(--bg-surface)",
                border: "1px solid var(--border-subtle)",
                animation: "pulse 1.5s infinite ease-in-out",
              }}
            >
              <CardContent />
            </Card>
          ))}
        </div>
      ) : filteredLessons.length === 0 ? (
        /* Empty state */
        <Card
          style={{
            backgroundColor: "var(--bg-surface)",
            border: "1px dashed var(--border-subtle)",
            textAlign: "center",
            padding: "3rem 1.5rem",
          }}
        >
          <CardContent>
            <div style={{ fontSize: "2.5rem", marginBottom: "1rem" }}>📚</div>
            <h3
              style={{
                fontSize: "1.2rem",
                fontWeight: 600,
                color: "var(--text-primary)",
                margin: "0 0 0.5rem 0",
              }}
            >
              No Published Lessons Match Your Filter
            </h3>
            <p
              style={{
                fontSize: "0.9rem",
                color: "var(--text-secondary)",
                maxWidth: "480px",
                margin: "0 auto 1.5rem auto",
              }}
            >
              {filterDifficulty !== "ALL" || filterManualOnly
                ? "Try clearing or relaxing your difficulty or manual filters to see more craft lessons."
                : "No master craft lessons are currently published in this collection. Lessons are reviewed by traditional guilds before public release."}
            </p>
            {(filterDifficulty !== "ALL" || filterManualOnly) && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setFilterDifficulty("ALL");
                  setFilterManualOnly(false);
                }}
              >
                Reset Filters
              </Button>
            )}
          </CardContent>
        </Card>
      ) : (
        /* Lessons Grid */
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(340px, 1fr))",
            gap: "1.5rem",
          }}
        >
          {filteredLessons.map((lesson) => {
            const diffVariant =
              lesson.difficulty_level === "BEGINNER"
                ? "forest"
                : lesson.difficulty_level === "INTERMEDIATE"
                  ? "ochre"
                  : "terracotta";

            return (
              <Card
                key={lesson.id}
                style={{
                  backgroundColor: "var(--bg-surface)",
                  border: "1px solid var(--border-subtle)",
                  display: "flex",
                  flexDirection: "column",
                  justifyContent: "space-between",
                  transition: "transform 0.15s ease, box-shadow 0.15s ease",
                }}
              >
                <CardHeader style={{ padding: "1.25rem 1.25rem 0.5rem 1.25rem" }}>
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: "0.5rem",
                      marginBottom: "0.75rem",
                    }}
                  >
                    <Badge variant={diffVariant} size="sm">
                      {lesson.difficulty_level}
                    </Badge>
                    {lesson.has_active_manual ? (
                      <Badge variant="emerald" size="sm">
                        📖 Manual + AI Tutor
                      </Badge>
                    ) : (
                      <Badge variant="slate" size="sm">
                        🎬 Video Only
                      </Badge>
                    )}
                  </div>

                  <CardTitle
                    style={{
                      fontSize: "1.15rem",
                      fontWeight: 700,
                      lineHeight: 1.35,
                      color: "var(--text-primary)",
                      margin: 0,
                    }}
                  >
                    <Link
                      href={`/lessons/${lesson.id}`}
                      style={{
                        color: "inherit",
                        textDecoration: "none",
                      }}
                    >
                      {lesson.title}
                    </Link>
                  </CardTitle>
                </CardHeader>

                <CardContent style={{ padding: "0 1.25rem 1.25rem 1.25rem" }}>
                  {lesson.description && (
                    <p
                      style={{
                        fontSize: "0.85rem",
                        color: "var(--text-secondary)",
                        lineHeight: 1.45,
                        margin: "0 0 1.25rem 0",
                        display: "-webkit-box",
                        WebkitLineClamp: 3,
                        WebkitBoxOrient: "vertical",
                        overflow: "hidden",
                      }}
                    >
                      {lesson.description}
                    </p>
                  )}

                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      paddingTop: "0.75rem",
                      borderTop: "1px solid var(--border-subtle)",
                    }}
                  >
                    <span style={{ fontSize: "0.8rem", color: "var(--text-secondary)", fontWeight: 500 }}>
                      {formatTradition(lesson.tradition_id)}
                    </span>

                    <Link href={`/lessons/${lesson.id}`} style={{ textDecoration: "none" }}>
                      <Button variant="primary" size="sm">
                        Start Lesson →
                      </Button>
                    </Link>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
