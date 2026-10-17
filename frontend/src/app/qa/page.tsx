"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { apiClient, KaivinaiAPIError } from "../../lib/api";
import { GroundedAnswerResponse } from "../../lib/types";
import { Alert, Badge, Button, Card, CardContent, Input, Select } from "../../components/ui";
import { GroundedAnswerView } from "../../components/qa/GroundedAnswerView";

const EXAMPLE_QUERIES = [
  "How is the black outline dye (karuppu mai) prepared in Sikalnayakanpet?",
  "Why is buffalo milk preferred over cow milk for fabric mordanting?",
  "What is the drying orientation for cloth after myrobalan soaking?",
  "What are the traditional boiling conditions for alizarin red dye?",
];

const TARGET_LANG_OPTIONS = [
  { label: "English Explanation (ஆங்கிலம்)", value: "eng" },
  { label: "Tamil Explanation (தமிழ்)", value: "tam" },
];

const CRAFT_SCOPE_OPTIONS = [
  { label: "All Craft Traditions", value: "" },
  { label: "Sikalnayakanpet Kalamkari", value: "sikalnayakanpet_kalamkari" },
  { label: "Thanjavur Painting & Metalcraft", value: "thanjavur_painting" },
  { label: "Swamimalai Bronze Casting", value: "swamimalai_bronze" },
];

function QaContent() {
  const searchParams = useSearchParams();
  const initialQ = searchParams.get("q") || "";

  const [queryText, setQueryText] = useState(initialQ);
  const [targetLang, setTargetLang] = useState<"eng" | "tam">("eng");
  const [craftScope, setCraftScope] = useState("");
  const [submittedQuery, setSubmittedQuery] = useState("");
  const [answer, setAnswer] = useState<GroundedAnswerResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);

  useEffect(() => {
    if (initialQ) {
      handleQuery(initialQ);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialQ]);

  const handleQuery = async (q: string = queryText) => {
    const trimmed = q.trim();
    if (!trimmed) {
      setError("Please enter a question to ask.");
      return;
    }

    setIsLoading(true);
    setError(null);
    setCorrelationId(null);
    setSubmittedQuery(trimmed);

    try {
      const result = await apiClient.qa.query({
        raw_query: trimmed,
        target_language: targetLang,
        craft_scope: craftScope || null,
      });
      setAnswer(result);
    } catch (err) {
      setAnswer(null);
      if (err instanceof KaivinaiAPIError) {
        setError(err.message);
        setCorrelationId(err.correlationId || null);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Failed to look up answer from the craft archive.");
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="app-container" style={{ padding: "3rem 1.5rem 6rem 1.5rem" }}>
      {/* Header */}
      <div style={{ marginBottom: "2.5rem" }}>
        <div style={{ display: "inline-flex", gap: "0.5rem", marginBottom: "0.75rem" }}>
          <Badge variant="terracotta">Living Archive</Badge>
          <Badge variant="emerald">Evidence-Grounded Answers</Badge>
        </div>
        <h1
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: "2.5rem",
            fontWeight: 600,
            marginBottom: "0.75rem",
            color: "var(--text-primary)",
          }}
        >
          Ask About Traditional Crafts
        </h1>
        <p style={{ color: "var(--text-secondary)", fontSize: "1.1rem", maxWidth: "760px", lineHeight: 1.6 }}>
          Ask questions about traditional Tamil craft practices, tools, and materials.
          Every answer is grounded in authentic artisan recordings, and we acknowledge archival
          limits openly when evidence is unavailable.
        </p>
      </div>

      {/* Inquiry Input Card */}
      <Card style={{ marginBottom: "2.5rem", boxShadow: "var(--shadow-sm)" }}>
        <CardContent style={{ padding: "1.75rem" }}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleQuery();
            }}
            role="search"
            aria-label="Traditional craft inquiry"
          >
            <div style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
              <Input
                label="Your question about traditional techniques"
                id="qa-question-input"
                placeholder="Ask about a tool, technique, natural reaction, or material preparation..."
                value={queryText}
                onChange={(e) => setQueryText(e.target.value)}
                style={{ width: "100%", fontSize: "1rem" }}
              />

              <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap", alignItems: "flex-end" }}>
                <div style={{ minWidth: "220px" }}>
                  <Select
                    label="Answer Language"
                    id="qa-target-lang-select"
                    options={TARGET_LANG_OPTIONS}
                    value={targetLang}
                    onChange={(e) => setTargetLang(e.target.value as "eng" | "tam")}
                  />
                </div>

                <div style={{ minWidth: "220px" }}>
                  <Select
                    label="Tradition Filter"
                    id="qa-craft-scope-select"
                    options={CRAFT_SCOPE_OPTIONS}
                    value={craftScope}
                    onChange={(e) => setCraftScope(e.target.value)}
                  />
                </div>

                <Button type="submit" variant="primary" disabled={isLoading} style={{ height: "42px", marginLeft: "auto" }}>
                  {isLoading ? "Searching Evidence..." : "Ask Question"}
                </Button>
              </div>
            </div>
          </form>

          {/* Curated Prompt Chips */}
          <div style={{ marginTop: "1.5rem", paddingTop: "1.25rem", borderTop: "1px solid var(--border-subtle)" }}>
            <span style={{ fontSize: "0.8rem", color: "var(--text-muted)", display: "block", marginBottom: "0.6rem" }}>
              Common Questions from Workshop Recordings:
            </span>
            <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
              {EXAMPLE_QUERIES.map((ex, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => {
                    setQueryText(ex);
                    handleQuery(ex);
                  }}
                  style={{
                    backgroundColor: "var(--bg-canvas)",
                    border: "1px solid var(--border-subtle)",
                    borderRadius: "var(--radius-full)",
                    padding: "0.4rem 0.9rem",
                    fontSize: "0.825rem",
                    color: "var(--text-secondary)",
                    cursor: "pointer",
                    textAlign: "left",
                    transition: "all 0.15s ease",
                  }}
                >
                  &ldquo;{ex}&rdquo;
                </button>
              ))}
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Error State */}
      {error && (
        <Alert
          variant="error"
          title="Inquiry Notice"
          correlationId={correlationId || undefined}
          style={{ marginBottom: "2rem" }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span>{error}</span>
            <Button
              variant="outline"
              size="sm"
              onClick={() => handleQuery()}
              style={{ marginLeft: "1rem" }}
            >
              Try again
            </Button>
          </div>
        </Alert>
      )}

      {/* Loading Skeleton */}
      {isLoading && (
        <div
          role="status"
          aria-live="polite"
          style={{
            textAlign: "center",
            padding: "4rem 2rem",
            backgroundColor: "var(--bg-surface)",
            borderRadius: "var(--radius-sm)",
            border: "1px solid var(--border-subtle)",
          }}
        >
          <div
            style={{
              display: "inline-block",
              width: "36px",
              height: "36px",
              border: "3px solid var(--border-subtle)",
              borderTopColor: "var(--color-terracotta)",
              borderRadius: "50%",
              animation: "spin 1s linear infinite",
              marginBottom: "1rem",
            }}
          />
          <p style={{ color: "var(--text-secondary)", fontWeight: 500, marginBottom: "0.25rem" }}>
            Checking verified artisan recordings and preparing grounded answer...
          </p>
          <span style={{ fontSize: "0.825rem", color: "var(--text-muted)" }}>
            Every answer is tied to recorded demonstrations.
          </span>
        </div>
      )}

      {/* Grounded Answer View */}
      {!isLoading && answer && (
        <GroundedAnswerView query={submittedQuery} answer={answer} />
      )}
    </div>
  );
}

export default function QaPage() {
  return (
    <Suspense fallback={<div style={{ padding: "4rem", textAlign: "center" }}>Loading craft Q&A...</div>}>
      <QaContent />
    </Suspense>
  );
}
