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
  { label: "All Languages", value: "" },
  { label: "Tamil (தமிழ்)", value: "tam" },
  { label: "English", value: "eng" },
  { label: "Tamil / English Mix", value: "tanglish" },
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
        setError("Unable to load craft records from the archive.");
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
    <div className="app-container" style={{ padding: "3rem 1.5rem 6rem 1.5rem" }}>
      {/* Page Header */}
      <div style={{ marginBottom: "2.5rem" }}>
        <div style={{ display: "inline-flex", gap: "0.5rem", marginBottom: "0.75rem" }}>
          <Badge variant="terracotta">Living Archive</Badge>
          <Badge variant="ochre">Artisan-Approved Techniques</Badge>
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
          Explore Traditional Crafts
        </h1>
        <p style={{ color: "var(--text-secondary)", fontSize: "1.1rem", maxWidth: "760px", lineHeight: 1.6 }}>
          Discover traditional techniques, material preparations, and tools documented directly
          through artisans&apos; workshop demonstrations across Tamil Nadu.
        </p>
      </div>

      {/* Search & Filter Form */}
      <Card style={{ marginBottom: "2.5rem", boxShadow: "var(--shadow-sm)" }}>
        <CardContent style={{ padding: "1.5rem" }}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSearch();
            }}
            role="search"
            aria-label="Traditional craft search"
          >
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "1fr auto auto auto",
                gap: "1rem",
                alignItems: "flex-end",
              }}
              className="explore-search-grid"
            >
              <Input
                label="Search technique, tool, or material"
                id="craft-search-input"
                placeholder="e.g., கருப்பு மை, iron dye, kalam, lost-wax, mordant..."
                value={queryText}
                onChange={(e) => setQueryText(e.target.value)}
                style={{ width: "100%" }}
              />

              <div style={{ minWidth: "210px" }}>
                <Select
                  label="Tradition"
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
                  label="Language"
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

      {/* View Switcher Tabs */}
      <div
        style={{
          display: "flex",
          gap: "1.5rem",
          borderBottom: "1px solid var(--border-subtle)",
          marginBottom: "2rem",
        }}
      >
        <button
          onClick={() => setActiveTab("claims")}
          style={{
            background: "none",
            border: "none",
            padding: "0.75rem 0.25rem",
            fontSize: "1rem",
            fontWeight: activeTab === "claims" ? 600 : 500,
            cursor: "pointer",
            color: activeTab === "claims" ? "var(--color-terracotta)" : "var(--text-secondary)",
            borderBottom: activeTab === "claims" ? "2px solid var(--color-terracotta)" : "2px solid transparent",
            fontFamily: "inherit",
          }}
          aria-selected={activeTab === "claims"}
          role="tab"
        >
          Documented Techniques ({isLoading ? "..." : totalCount})
        </button>

        <button
          onClick={loadGlossary}
          style={{
            background: "none",
            border: "none",
            padding: "0.75rem 0.25rem",
            fontSize: "1rem",
            fontWeight: activeTab === "glossary" ? 600 : 500,
            cursor: "pointer",
            color: activeTab === "glossary" ? "var(--color-terracotta)" : "var(--text-secondary)",
            borderBottom: activeTab === "glossary" ? "2px solid var(--color-terracotta)" : "2px solid transparent",
            fontFamily: "inherit",
          }}
          aria-selected={activeTab === "glossary"}
          role="tab"
        >
          Traditional Glossary {terms.length > 0 ? `(${terms.length})` : ""}
        </button>
      </div>

      {/* Error State */}
      {error && (
        <Alert
          variant="error"
          title="Search Notice"
          correlationId={correlationId || undefined}
          style={{ marginBottom: "1.75rem" }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span>{error}</span>
            <Button
              variant="outline"
              size="sm"
              onClick={() => handleSearch()}
              style={{ marginLeft: "1rem" }}
            >
              Try again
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
          <p style={{ color: "var(--text-secondary)", fontWeight: 500, margin: 0 }}>
            Searching traditional craft records and demonstrations...
          </p>
        </div>
      )}

      {/* Techniques Tab Content */}
      {!isLoading && activeTab === "claims" && (
        <>
          {claims.length === 0 ? (
            <Card style={{ textAlign: "center", padding: "4rem 2rem" }}>
              <h3 style={{ fontFamily: "var(--font-serif)", fontSize: "1.45rem", marginBottom: "0.5rem", color: "var(--text-primary)" }}>
                No Recorded Techniques Found
              </h3>
              <p style={{ color: "var(--text-muted)", maxWidth: "520px", margin: "0 auto 1.75rem auto", lineHeight: 1.6 }}>
                {queryText
                  ? `The archive does not currently have approved recordings matching "${queryText}". You can broaden your search terms or ask a question directly.`
                  : "No approved techniques found for this selection."}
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
                  Reset filters
                </Button>
                {queryText && (
                  <Button
                    variant="primary"
                    onClick={() => {
                      window.location.href = `/qa?q=${encodeURIComponent(queryText)}`;
                    }}
                  >
                    Ask about this craft
                  </Button>
                )}
              </div>
            </Card>
          ) : (
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fill, minmax(340px, 1fr))",
                gap: "1.75rem",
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
            <p style={{ textAlign: "center", padding: "3rem", color: "var(--text-muted)" }}>
              Loading traditional terminology...
            </p>
          ) : terms.length === 0 ? (
            <Card style={{ textAlign: "center", padding: "4rem 2rem" }}>
              <h3 style={{ fontFamily: "var(--font-serif)", fontSize: "1.35rem", marginBottom: "0.5rem" }}>
                Glossary Empty
              </h3>
              <p style={{ color: "var(--text-muted)", margin: 0 }}>
                No terms found for the selected craft.
              </p>
            </Card>
          ) : (
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))",
                gap: "1.25rem",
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
                    <CardTitle
                      style={{
                        marginTop: "0.6rem",
                        fontSize: "1.35rem",
                        fontFamily: "var(--font-serif)",
                      }}
                    >
                      {term.term_original}
                    </CardTitle>
                    <span style={{ fontSize: "0.85rem", color: "var(--color-terracotta)", fontWeight: 500 }}>
                      /{term.transliteration_learner || term.transliteration_iso15919 || ""}/
                    </span>
                  </CardHeader>
                  <CardContent>
                    <p style={{ fontSize: "0.925rem", color: "var(--text-secondary)", marginBottom: "0.5rem", lineHeight: 1.5 }}>
                      <strong>Meaning:</strong> {term.gloss_english || "Documented traditional definition"}
                    </p>
                    {term.validated_aliases && term.validated_aliases.length > 0 && (
                      <div style={{ display: "flex", gap: "0.3rem", flexWrap: "wrap", marginTop: "0.6rem" }}>
                        <span style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>Also known as:</span>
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

      <style jsx global>{`
        @media (max-width: 768px) {
          .explore-search-grid {
            grid-template-columns: 1fr !important;
          }
        }
      `}</style>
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
