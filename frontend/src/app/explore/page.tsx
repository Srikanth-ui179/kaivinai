"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { apiClient, KaivinaiAPIError } from "../../lib/api";
import { KnowledgeClaimResponse, TermResponse } from "../../lib/types";
import { Alert, Badge, Button, Card, CardContent, CardHeader, CardTitle, EpistemicBadge, Input, Select } from "../../components/ui";
import { ClaimCard } from "../../components/explore/ClaimCard";

const CRAFT_OPTIONS = [
  { label: "All Craft Traditions", value: "" },
  { label: "Sikalnayakanpet Kalamkari (சீகநாயக்கன்பேட்டை)", value: "sikalnayakanpet_kalamkari" },
  { label: "Thanjavur Plate & Painting (தஞ்சாவூர் கலைத்தட்டு)", value: "thanjavur_painting" },
  { label: "Swamimalai Bronze Casting (சுவாமிமலை வெண்கலச் சிற்பங்கள்)", value: "swamimalai_bronze" },
];

const LANGUAGE_OPTIONS = [
  { label: "All Query Languages", value: "" },
  { label: "Tamil (தமிழ்)", value: "tam" },
  { label: "English", value: "eng" },
  { label: "Tanglish (தமிழ் கலப்பு)", value: "tanglish" },
];

function ExploreContent() {
  const searchParams = useSearchParams();
  const initialQuery = searchParams.get("q") || "";
  const initialCraft = searchParams.get("craft") || "";

  const [queryText, setQueryText] = useState(initialQuery);
  const [craftScope, setCraftScope] = useState(initialCraft);
  const [queryLanguage, setQueryLanguage] = useState<"" | "tam" | "eng" | "tanglish">("");
  const [claims, setClaims] = useState<KnowledgeClaimResponse[]>([]);
  const [totalCount, setTotalCount] = useState<number>(0);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<"claims" | "glossary">("claims");
  const [terms, setTerms] = useState<TermResponse[]>([]);
  const [loadingTerms, setLoadingTerms] = useState(false);

  // Load initial claims on mount
  useEffect(() => {
    if (initialQuery) {
      handleSearch(initialQuery, craftScope, queryLanguage);
    } else {
      loadInitialClaims(craftScope);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const loadInitialClaims = async (craft?: string) => {
    setIsLoading(true);
    setError(null);
    setCorrelationId(null);
    try {
      const response = await apiClient.claims.list({
        craft_scope: craft || undefined,
        limit: 15,
        offset: 0,
      });
      setClaims(response.claims || []);
      setTotalCount(response.total || response.claims?.length || 0);
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setError(err.message);
        setCorrelationId(err.correlationId || null);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Unable to load knowledge claims from the authoritative gateway.");
      }
      setClaims([]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleSearch = async (
    q: string = queryText,
    craft: string = craftScope,
    lang: "" | "tam" | "eng" | "tanglish" = queryLanguage
  ) => {
    const trimmed = q.trim();
    if (!trimmed) {
      loadInitialClaims(craft);
      return;
    }

    setIsLoading(true);
    setError(null);
    setCorrelationId(null);

    try {
      const response = await apiClient.claims.search({
        query_text: trimmed,
        craft_scope: craft || null,
        query_language: lang || undefined,
        max_candidates: 20,
      });
      setClaims(response.claims || []);
      setTotalCount(response.candidate_count || response.claims?.length || 0);
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setError(err.message);
        setCorrelationId(err.correlationId || null);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Search query execution failed. Please check network connection.");
      }
      setClaims([]);
    } finally {
      setIsLoading(false);
    }
  };

  const loadGlossary = async () => {
    setActiveTab("glossary");
    if (terms.length > 0) return;
    setLoadingTerms(true);
    try {
      const result = await apiClient.terms.list({
        tradition_id: craftScope || undefined,
      });
      setTerms(result || []);
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setError(err.message);
        setCorrelationId(err.correlationId || null);
      }
    } finally {
      setLoadingTerms(false);
    }
  };

  return (
    <div className="app-container" style={{ padding: "2.5rem 1.5rem 5rem 1.5rem" }}>
      {/* Page Header */}
      <div style={{ marginBottom: "2rem" }}>
        <div style={{ display: "inline-flex", gap: "0.5rem", marginBottom: "0.5rem" }}>
          <Badge variant="terracotta">Learner Experience</Badge>
          <Badge variant="ochre">Approved Canonical Craft Knowledge</Badge>
        </div>
        <h1 style={{ marginBottom: "0.5rem" }}>Craft Discovery & Knowledge Search</h1>
        <p style={{ color: "var(--text-secondary)", fontSize: "1.05rem", maxWidth: "800px" }}>
          Explore validated traditional techniques, motor procedures, and material formulations
          anchored directly in authenticated Tamil Nadu artisan master recordings.
        </p>
      </div>

      {/* Search & Filter Form */}
      <Card style={{ marginBottom: "2rem", boxShadow: "var(--shadow-sm)" }}>
        <CardContent style={{ padding: "1.5rem" }}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSearch();
            }}
            role="search"
            aria-label="Craft knowledge search"
          >
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "1fr auto auto auto",
                gap: "0.75rem",
                alignItems: "flex-end",
              }}
            >
              <Input
                label="Search Technique, Tool, or Material"
                id="craft-search-input"
                placeholder="e.g., கருப்பு மை, iron dye, kalam, mordant..."
                value={queryText}
                onChange={(e) => setQueryText(e.target.value)}
                style={{ width: "100%" }}
              />

              <div style={{ minWidth: "200px" }}>
                <Select
                  label="Tradition Filter"
                  id="craft-scope-select"
                  options={CRAFT_OPTIONS}
                  value={craftScope}
                  onChange={(e) => {
                    const val = e.target.value;
                    setCraftScope(val);
                    handleSearch(queryText, val, queryLanguage);
                  }}
                />
              </div>

              <div style={{ minWidth: "160px" }}>
                <Select
                  label="Query Language"
                  id="query-language-select"
                  options={LANGUAGE_OPTIONS}
                  value={queryLanguage}
                  onChange={(e) => {
                    const val = e.target.value as "" | "tam" | "eng" | "tanglish";
                    setQueryLanguage(val);
                    handleSearch(queryText, craftScope, val);
                  }}
                />
              </div>

              <Button type="submit" variant="primary" disabled={isLoading} style={{ height: "42px" }}>
                {isLoading ? "Searching..." : "Search"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* View Switcher Tabs: Knowledge Claims vs. Vernacular Glossary */}
      <div
        style={{
          display: "flex",
          gap: "1rem",
          borderBottom: "1px solid var(--border-subtle)",
          marginBottom: "1.75rem",
        }}
      >
        <button
          onClick={() => setActiveTab("claims")}
          style={{
            background: "none",
            border: "none",
            padding: "0.6rem 0.5rem",
            fontSize: "1rem",
            fontWeight: 600,
            cursor: "pointer",
            color: activeTab === "claims" ? "var(--color-terracotta)" : "var(--text-secondary)",
            borderBottom: activeTab === "claims" ? "2px solid var(--color-terracotta)" : "2px solid transparent",
          }}
          aria-selected={activeTab === "claims"}
          role="tab"
        >
          Knowledge Claims ({isLoading ? "..." : totalCount})
        </button>

        <button
          onClick={loadGlossary}
          style={{
            background: "none",
            border: "none",
            padding: "0.6rem 0.5rem",
            fontSize: "1rem",
            fontWeight: 600,
            cursor: "pointer",
            color: activeTab === "glossary" ? "var(--color-terracotta)" : "var(--text-secondary)",
            borderBottom: activeTab === "glossary" ? "2px solid var(--color-terracotta)" : "2px solid transparent",
          }}
          aria-selected={activeTab === "glossary"}
          role="tab"
        >
          Vernacular Glossary {terms.length > 0 ? `(${terms.length})` : ""}
        </button>
      </div>

      {/* Error State */}
      {error && (
        <Alert
          variant="error"
          title="Search Boundary Error"
          correlationId={correlationId || undefined}
          style={{ marginBottom: "1.5rem" }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span>{error}</span>
            <Button
              variant="outline"
              size="sm"
              onClick={() => handleSearch()}
              style={{ marginLeft: "1rem" }}
            >
              Retry Search
            </Button>
          </div>
        </Alert>
      )}

      {/* Loading State */}
      {isLoading && (
        <div
          role="status"
          aria-live="polite"
          style={{
            textAlign: "center",
            padding: "4rem 2rem",
            backgroundColor: "var(--bg-surface)",
            borderRadius: "var(--radius-md)",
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
          <p style={{ color: "var(--text-secondary)", fontWeight: 500 }}>
            Querying authoritative craft archive and resolving evidence anchors...
          </p>
        </div>
      )}

      {/* Claims Tab Content */}
      {!isLoading && activeTab === "claims" && (
        <>
          {claims.length === 0 ? (
            <Card style={{ textAlign: "center", padding: "3rem 1.5rem" }}>
              <CardTitle style={{ marginBottom: "0.5rem", color: "var(--text-primary)" }}>
                No Documented Craft Records Found
              </CardTitle>
              <p style={{ color: "var(--text-muted)", maxWidth: "540px", margin: "0 auto 1.5rem auto" }}>
                {queryText
                  ? `The archive currently has no approved claims matching "${queryText}". You can try broadening your search terms or inquiring in Grounded Q&A.`
                  : "No approved claims available for the selected tradition filter."}
              </p>
              <div style={{ display: "flex", gap: "0.75rem", justifyContent: "center" }}>
                <Button
                  variant="outline"
                  onClick={() => {
                    setQueryText("");
                    setCraftScope("");
                    loadInitialClaims();
                  }}
                >
                  Reset Filters
                </Button>
                {queryText && (
                  <Button
                    variant="secondary"
                    onClick={() => {
                      window.location.href = `/qa?q=${encodeURIComponent(queryText)}`;
                    }}
                  >
                    Ask Grounded Q&A
                  </Button>
                )}
              </div>
            </Card>
          ) : (
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fill, minmax(340px, 1fr))",
                gap: "1.5rem",
              }}
            >
              {claims.map((claim) => (
                <ClaimCard key={`${claim.claim_id}_v${claim.version}`} claim={claim} />
              ))}
            </div>
          )}
        </>
      )}

      {/* Glossary Tab Content */}
      {!isLoading && activeTab === "glossary" && (
        <div>
          {loadingTerms ? (
            <p style={{ textAlign: "center", padding: "2rem" }}>Loading vernacular terms...</p>
          ) : terms.length === 0 ? (
            <Card style={{ textAlign: "center", padding: "3rem 1.5rem" }}>
              <CardTitle>Glossary Empty</CardTitle>
              <p style={{ color: "var(--text-muted)", marginTop: "0.5rem" }}>
                No glossary terms found for the selected scope.
              </p>
            </Card>
          ) : (
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))",
                gap: "1rem",
              }}
            >
              {terms.map((term) => (
                <Card key={term.id}>
                  <CardHeader style={{ paddingBottom: "0.5rem" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <Badge variant="ochre" size="sm">
                        {term.category}
                      </Badge>
                      <EpistemicBadge status={term.status} size="sm" />
                    </div>
                    <CardTitle style={{ marginTop: "0.5rem", fontSize: "1.2rem" }}>
                      {term.term_original}
                    </CardTitle>
                    <span style={{ fontSize: "0.85rem", color: "var(--color-terracotta)", fontWeight: 500 }}>
                      /{term.transliteration_learner || term.transliteration_iso15919 || ""}/
                    </span>
                  </CardHeader>
                  <CardContent>
                    <p style={{ fontSize: "0.9rem", color: "var(--text-secondary)", marginBottom: "0.5rem" }}>
                      <strong>Gloss:</strong> {term.gloss_english || "Documented traditional gloss"}
                    </p>
                    {term.validated_aliases && term.validated_aliases.length > 0 && (
                      <div style={{ display: "flex", gap: "0.25rem", flexWrap: "wrap", marginTop: "0.5rem" }}>
                        <span style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>Aliases:</span>
                        {term.validated_aliases.map((al: string, idx: number) => (
                          <Badge key={idx} variant="default" size="sm">
                            {al}
                          </Badge>
                        ))}
                      </div>
                    )}
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function ExplorePage() {
  return (
    <Suspense fallback={<div style={{ padding: "4rem", textAlign: "center" }}>Loading craft explorer...</div>}>
      <ExploreContent />
    </Suspense>
  );
}
