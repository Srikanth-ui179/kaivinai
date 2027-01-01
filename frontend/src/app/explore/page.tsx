"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { apiClient, KaivinaiAPIError, resolveCanonicalTraditionId } from "../../lib/api";
import { KnowledgeClaimResponse, TermResponse } from "../../lib/types";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EpistemicBadge,
  Input,
  Select,
} from "../../components/ui";
import { ClaimCard } from "../../components/explore/ClaimCard";

const CRAFT_OPTIONS = [
  { label: "All Craft Traditions", value: "" },
  { label: "Sikalnayakanpet Kalamkari (சீகநாயக்கன்பேட்டை)", value: "sikalnayakanpet_kalamkari" },
  { label: "Thanjavur Sacred Art (தஞ்சாவூர் கலை)", value: "thanjavur_painting" },
  { label: "Swamimalai Bronze Casting (சுவாமிமலை)", value: "swamimalai_bronze" },
  { label: "Kanchipuram Silk Weaving (காஞ்சிபுரம் பட்டு)", value: "kanchipuram_silk" },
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
  const [loadedGlossaryCraft, setLoadedGlossaryCraft] = useState<string | null>(null);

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
      const resolvedTraditionId = resolveCanonicalTraditionId(craft);
      const response = await apiClient.claims.list({
        tradition_id: resolvedTraditionId,
        craft_scope: craft || undefined,
        limit: 15,
        offset: 0,
      });
      setClaims(response.claims || []);
      setTotalCount(response.total ?? response.claims?.length ?? 0);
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

  const loadGlossary = async (force: boolean = false, overrideCraft?: string) => {
    setActiveTab("glossary");
    const activeCraft = overrideCraft !== undefined ? overrideCraft : craftScope;
    if (!force && loadedGlossaryCraft === activeCraft) return;
    setLoadingTerms(true);
    setError(null);
    setCorrelationId(null);
    try {
      const resolvedTraditionId = resolveCanonicalTraditionId(activeCraft);
      if (activeCraft && !resolvedTraditionId) {
        setTerms([]);
        setLoadedGlossaryCraft(activeCraft);
        return;
      }

      const result = await apiClient.terms.list({
        tradition_id: resolvedTraditionId,
      });
      setTerms(result || []);
      setLoadedGlossaryCraft(activeCraft);
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setError(err.message);
        setCorrelationId(err.correlationId || null);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Unable to load traditional craft glossary.");
      }
      setTerms([]);
    } finally {
      setLoadingTerms(false);
    }
  };

  return (
    <div className="app-container" style={{ padding: "3.5rem 1.5rem 4rem 1.5rem" }}>
      {/* Page Header */}
      <div style={{ marginBottom: "2.5rem" }}>
        <div style={{ display: "inline-flex", gap: "0.5rem", marginBottom: "0.75rem", flexWrap: "wrap" }}>
          <Badge variant="terracotta">Living Archive</Badge>
          <Badge variant="forest">Artisan-Approved Techniques</Badge>
        </div>
        <h1
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: "clamp(2rem, 3.8vw, 2.75rem)",
            fontWeight: 500,
            marginBottom: "0.75rem",
            color: "var(--text-primary)",
          }}
        >
          Explore Traditional Crafts
        </h1>
        <p style={{ color: "var(--text-secondary)", fontSize: "1.05rem", maxWidth: "760px", lineHeight: 1.65 }}>
          Discover traditional techniques, material preparations, and tools documented directly
          through artisans&apos; workshop demonstrations across Tamil Nadu.
        </p>
      </div>

      {/* Search and Filter Panel (Editorial Parchment Box) */}
      <Card style={{ marginBottom: "2.5rem", backgroundColor: "var(--bg-parchment)", border: "1px solid var(--border-subtle)" }}>
        <CardContent style={{ padding: "1.75rem" }}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSearch();
            }}
            role="search"
            aria-label="Search craft techniques"
          >
            <div
              className="explore-search-grid"
              style={{
                display: "grid",
                gridTemplateColumns: "2fr 1.5fr 1fr auto",
                gap: "1.25rem",
                alignItems: "flex-end",
              }}
            >
              <div>
                <Input
                  label="Search Techniques, Formulations or Vernacular Terms"
                  id="search-query-input"
                  placeholder="e.g., karuppu mai, beeswax, gesso relief..."
                  value={queryText}
                  onChange={(e) => setQueryText(e.target.value)}
                />
              </div>

              <div>
                <Select
                  label="Craft Tradition"
                  id="craft-tradition-select"
                  options={CRAFT_OPTIONS}
                  value={craftScope}
                  onChange={(e) => {
                    const val = e.target.value;
                    setCraftScope(val);
                    if (activeTab === "glossary") {
                      loadGlossary(true, val);
                    } else if (queryText.trim()) {
                      handleSearch(queryText, val, queryLanguage);
                    } else {
                      loadInitialClaims(val);
                    }
                  }}
                />
              </div>

              <div>
                <Select
                  label="Language Dialect"
                  id="language-select"
                  options={LANGUAGE_OPTIONS}
                  value={queryLanguage}
                  onChange={(e) => {
                    setQueryLanguage(e.target.value as "" | "tam" | "eng" | "tanglish");
                  }}
                />
              </div>

              <div>
                <Button
                  type="submit"
                  variant="primary"
                  disabled={isLoading}
                  style={{ height: "42px", minWidth: "120px" }}
                >
                  {isLoading ? "Searching..." : "Search"}
                </Button>
              </div>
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
        role="tablist"
      >
        <button
          onClick={() => setActiveTab("claims")}
          className={`editorial-tab-btn ${activeTab === "claims" ? "active" : ""}`}
          aria-selected={activeTab === "claims"}
          role="tab"
        >
          Documented Techniques ({isLoading ? "..." : (error && activeTab === "claims" ? "—" : totalCount)})
        </button>

        <button
          onClick={() => loadGlossary()}
          className={`editorial-tab-btn ${activeTab === "glossary" ? "active" : ""}`}
          aria-selected={activeTab === "glossary"}
          role="tab"
        >
          Traditional Glossary {terms.length > 0 ? `(${terms.length})` : (error && activeTab === "glossary" ? "(—)" : "")}
        </button>
      </div>

      {/* Error State */}
      {error && (
        <Alert
          variant="error"
          title="Search Notice"
          correlationId={correlationId || undefined}
          style={{ marginBottom: "2rem" }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1rem" }}>
            <span>{error}</span>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                if (activeTab === "glossary") {
                  loadGlossary(true);
                } else if (queryText.trim()) {
                  handleSearch();
                } else {
                  loadInitialClaims(craftScope);
                }
              }}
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
      {!isLoading && !error && activeTab === "claims" && (
        <>
          {claims.length === 0 ? (
            <Card style={{ textAlign: "center", padding: "4rem 2rem", backgroundColor: "var(--bg-surface)" }}>
              <div
                style={{
                  width: "56px",
                  height: "56px",
                  borderRadius: "50%",
                  backgroundColor: "var(--bg-parchment)",
                  color: "var(--color-terracotta)",
                  display: "inline-flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: "1.5rem",
                  marginBottom: "1.25rem",
                }}
              >
                📜
              </div>
              <h3 style={{ fontFamily: "var(--font-serif)", fontSize: "1.5rem", marginBottom: "0.5rem", color: "var(--text-primary)" }}>
                No Recorded Techniques Found
              </h3>
              <p style={{ color: "var(--text-secondary)", maxWidth: "560px", margin: "0 auto 1.75rem auto", lineHeight: 1.65 }}>
                {queryText
                  ? `The archive does not currently have artisan-approved recordings matching "${queryText}". Broaden your search terms, check the Traditional Glossary tab, or ask a question directly.`
                  : "No artisan-approved techniques are published for this filter yet. Candidate claims stay hidden from learners until an authorized artisan approves them in Artisan Studio."}
              </p>
              <div style={{ display: "flex", gap: "0.85rem", justifyContent: "center", flexWrap: "wrap" }}>
                <Button
                  variant="secondary"
                  onClick={() => {
                    setQueryText("");
                    setCraftScope("");
                    setQueryLanguage("");
                    loadInitialClaims("");
                  }}
                >
                  Reset all filters
                </Button>
                {queryText && (
                  <Link href={`/qa?q=${encodeURIComponent(queryText)}`} style={{ textDecoration: "none" }}>
                    <Button variant="primary">
                      Ask about this craft →
                    </Button>
                  </Link>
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
      {!isLoading && !error && activeTab === "glossary" && (
        <div>
          {loadingTerms ? (
            <div role="status" aria-live="polite" style={{ textAlign: "center", padding: "4rem 2rem", color: "var(--text-secondary)" }}>
              Loading traditional terminology...
            </div>
          ) : terms.length === 0 ? (
            <Card style={{ textAlign: "center", padding: "4rem 2rem", backgroundColor: "var(--bg-surface)" }}>
              <h3 style={{ fontFamily: "var(--font-serif)", fontSize: "1.35rem", marginBottom: "0.5rem" }}>
                Traditional Glossary
              </h3>
              <p style={{ color: "var(--text-muted)", margin: "0 0 1.5rem 0" }}>
                No vernacular terms currently loaded for this filter.
              </p>
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setCraftScope("");
                  loadGlossary(true, "");
                }}
              >
                Show all documented terms
              </Button>
            </Card>
          ) : (
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fill, minmax(320px, 1fr))",
                gap: "1.5rem",
              }}
            >
              {terms.map((term) => (
                <Card key={term.id} style={{ backgroundColor: "var(--bg-surface)" }}>
                  <CardHeader style={{ paddingBottom: "0.6rem" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <Badge variant="ochre" size="sm">
                        {term.category}
                      </Badge>
                      <EpistemicBadge status={term.status} size="sm" />
                    </div>
                    <CardTitle
                      style={{
                        marginTop: "0.75rem",
                        fontSize: "1.4rem",
                        fontFamily: "var(--font-serif)",
                        color: "var(--text-primary)",
                      }}
                    >
                      {term.term_original}
                    </CardTitle>
                    <span style={{ fontSize: "0.85rem", color: "var(--color-terracotta)", fontWeight: 500 }}>
                      /{term.transliteration_learner || term.transliteration_iso15919 || ""}/
                    </span>
                  </CardHeader>
                  <CardContent>
                    <p style={{ fontSize: "0.925rem", color: "var(--text-secondary)", marginBottom: "0.6rem", lineHeight: 1.55 }}>
                      <strong style={{ color: "var(--text-primary)" }}>Meaning:</strong> {term.gloss_english || "Documented traditional definition"}
                    </p>
                    {term.validated_aliases && term.validated_aliases.length > 0 && (
                      <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap", marginTop: "0.75rem", alignItems: "center" }}>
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
