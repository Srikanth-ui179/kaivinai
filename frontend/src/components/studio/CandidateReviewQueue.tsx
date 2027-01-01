"use client";

import React, { useEffect, useState } from "react";
import { apiClient, KaivinaiAPIError } from "../../lib/api";
import { ReviewCandidate, ReviewEventDetail } from "../../lib/types";
import { Alert, Badge, Button, Card, CardContent, CardHeader, CardTitle, Dialog, EpistemicBadge, Input } from "../ui";

export interface CandidateReviewQueueProps {
  traditionId?: string;
  onReviewCompleted?: () => void;
}

export function CandidateReviewQueue({ traditionId, onReviewCompleted }: CandidateReviewQueueProps) {
  const [candidates, setCandidates] = useState<ReviewCandidate[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);

  // Correction state
  const [correctingCandidateId, setCorrectingCandidateId] = useState<string | null>(null);
  const [correctedText, setCorrectedText] = useState("");
  const [correctionComment, setCorrectionComment] = useState("");
  const [isSubmittingReview, setIsSubmittingReview] = useState(false);

  // Review history modal
  const [historyClaimId, setHistoryClaimId] = useState<string | null>(null);
  const [historyEvents, setHistoryEvents] = useState<ReviewEventDetail[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);

  // Review feedback banner
  const [reviewSuccessMessage, setReviewSuccessMessage] = useState<string | null>(null);

  useEffect(() => {
    loadCandidates();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [traditionId]);

  const loadCandidates = async () => {
    setIsLoading(true);
    setError(null);
    setCorrelationId(null);
    const isUuid = traditionId && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(traditionId);
    try {
      const response = await apiClient.review.listCandidates({
        tradition_id: isUuid ? traditionId : undefined,
        limit: 20,
      });
      const items = response.items || response.candidates || [];
      setCandidates(items);
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setError(err.message);
        setCorrelationId(err.correlationId || null);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Failed to load review candidate queue.");
      }
    } finally {
      setIsLoading(false);
    }
  };

  const handleApprove = async (candidate: ReviewCandidate) => {
    setIsSubmittingReview(true);
    setError(null);
    setCorrelationId(null);
    setReviewSuccessMessage(null);
    try {
      await apiClient.review.reviewClaim(candidate.id, {
        action: "APPROVE",
        commentary: "Artisan verified and canonically approved technique.",
      });
      setReviewSuccessMessage(`Claim '${candidate.id.slice(0, 8)}...' approved and promoted to canonical archive.`);
      loadCandidates();
      if (onReviewCompleted) onReviewCompleted();
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setError(err.message);
        setCorrelationId(err.correlationId || null);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Failed to approve candidate claim.");
      }
    } finally {
      setIsSubmittingReview(false);
    }
  };

  const handleReject = async (candidate: ReviewCandidate) => {
    setIsSubmittingReview(true);
    setError(null);
    setCorrelationId(null);
    setReviewSuccessMessage(null);
    try {
      await apiClient.review.reviewClaim(candidate.id, {
        action: "REJECT",
        commentary: "Rejected as extraction error or non-canonical craft representation.",
      });
      setReviewSuccessMessage(`Claim '${candidate.id.slice(0, 8)}...' rejected.`);
      loadCandidates();
      if (onReviewCompleted) onReviewCompleted();
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setError(err.message);
        setCorrelationId(err.correlationId || null);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Failed to reject candidate claim.");
      }
    } finally {
      setIsSubmittingReview(false);
    }
  };

  const handleFlag = async (candidate: ReviewCandidate) => {
    setIsSubmittingReview(true);
    setError(null);
    setCorrelationId(null);
    setReviewSuccessMessage(null);
    try {
      await apiClient.review.reviewClaim(candidate.id, {
        action: "FLAG_FOR_ATTENTION",
        commentary: "Flagged for further workshop review or expert lineage consultation.",
      });
      setReviewSuccessMessage(`Claim '${candidate.id.slice(0, 8)}...' flagged for review.`);
      loadCandidates();
      if (onReviewCompleted) onReviewCompleted();
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setError(err.message);
        setCorrelationId(err.correlationId || null);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Failed to flag candidate claim.");
      }
    } finally {
      setIsSubmittingReview(false);
    }
  };

  const submitCorrection = async () => {
    if (!correctingCandidateId || !correctedText.trim()) return;

    setIsSubmittingReview(true);
    setError(null);
    setCorrelationId(null);
    setReviewSuccessMessage(null);
    try {
      await apiClient.review.reviewClaim(correctingCandidateId, {
        action: "CORRECT",
        corrected_assertion: correctedText.trim(),
        commentary: correctionComment.trim() || "Artisan formulation and procedure correction.",
      });
      setReviewSuccessMessage(`Claim '${correctingCandidateId.slice(0, 8)}...' corrected and updated.`);
      setCorrectingCandidateId(null);
      loadCandidates();
      if (onReviewCompleted) onReviewCompleted();
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setError(err.message);
        setCorrelationId(err.correlationId || null);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Failed to submit correction.");
      }
    } finally {
      setIsSubmittingReview(false);
    }
  };

  const viewHistory = async (claimId: string) => {
    setHistoryClaimId(claimId);
    setHistoryEvents([]);
    setHistoryError(null);
    setLoadingHistory(true);
    try {
      const response = await apiClient.review.getHistory(claimId);
      setHistoryEvents(Array.isArray(response) ? response : []);
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setHistoryError(err.message);
      } else if (err instanceof Error) {
        setHistoryError(err.message);
      } else {
        setHistoryError("Failed to fetch review history.");
      }
    } finally {
      setLoadingHistory(false);
    }
  };

  return (
    <div>
      {/* Review Queue Sub-Header */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1.5rem", flexWrap: "wrap", gap: "1rem" }}>
        <div>
          <h3 style={{ fontSize: "1.35rem", fontFamily: "var(--font-serif)", color: "var(--text-primary)", margin: 0 }}>
            Candidate Technique Review Queue
          </h3>
          <p style={{ fontSize: "0.875rem", color: "var(--text-secondary)", margin: "0.2rem 0 0 0" }}>
            Review, correct, approve, or reject draft craft descriptions before they enter the public catalogue.
          </p>
        </div>

        <Button variant="outline" size="sm" onClick={loadCandidates} disabled={isLoading}>
          {isLoading ? "Refreshing..." : "↻ Refresh Queue"}
        </Button>
      </div>

      {/* Success Notification */}
      {reviewSuccessMessage && (
        <Alert
          variant="success"
          title="Review Recorded"
          style={{ marginBottom: "1.5rem" }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}>
            <span>{reviewSuccessMessage}</span>
            <Button variant="ghost" size="sm" onClick={() => setReviewSuccessMessage(null)}>
              Dismiss
            </Button>
          </div>
        </Alert>
      )}

      {error && (
        <Alert
          variant="error"
          title="Review Notice"
          correlationId={correlationId || undefined}
          style={{ marginBottom: "1.5rem" }}
        >
          {error}
        </Alert>
      )}

      {/* Loading State */}
      {isLoading ? (
        <div role="status" aria-live="polite" style={{ textAlign: "center", padding: "4rem 2rem", backgroundColor: "var(--bg-surface)", borderRadius: "var(--radius-sm)", border: "1px solid var(--border-subtle)" }}>
          <p style={{ color: "var(--text-secondary)", margin: 0 }}>Loading technique review queue...</p>
        </div>
      ) : candidates.length === 0 ? (
        <Card style={{ textAlign: "center", padding: "3.5rem 1.5rem", backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)" }}>
          <div
            style={{
              width: "56px",
              height: "56px",
              borderRadius: "50%",
              backgroundColor: "var(--bg-parchment)",
              color: "var(--color-forest)",
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              fontSize: "1.5rem",
              marginBottom: "1rem",
            }}
          >
            ✓
          </div>
          <CardTitle style={{ color: "var(--text-primary)", marginBottom: "0.5rem" }}>
            No Pending Techniques to Review
          </CardTitle>
          <p style={{ color: "var(--text-secondary)", maxWidth: "520px", margin: "0 auto 1.5rem auto", lineHeight: 1.6 }}>
            All extractions for this tradition have been reviewed, or no media recordings have been processed yet.
          </p>
          <Button variant="secondary" size="sm" onClick={loadCandidates}>
            Refresh Queue
          </Button>
        </Card>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "1fr", gap: "1.5rem" }}>
          {candidates.map((cand) => (
            <Card key={cand.id} style={{ backgroundColor: "var(--bg-surface)", border: "1px solid var(--border-subtle)", boxShadow: "var(--shadow-sm)" }}>
              <CardHeader style={{ paddingBottom: "0.75rem" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
                  <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
                    <EpistemicBadge status={cand.status} size="sm" />
                    <Badge variant="ochre" size="sm">
                      {cand.claim_type.replace(/_/g, " ")}
                    </Badge>
                  </div>

                  <span style={{ fontSize: "0.75rem", color: "var(--text-muted)", fontFamily: "monospace" }}>
                    ID: <code>{cand.id.slice(0, 10)}...</code>
                  </span>
                </div>

                <CardTitle style={{ marginTop: "0.85rem", fontSize: "1.25rem", lineHeight: 1.5, fontFamily: "var(--font-serif)", color: "var(--text-primary)" }}>
                  {cand.assertion_original}
                </CardTitle>

                {cand.assertion_normalized_en && (
                  <p style={{ fontSize: "0.925rem", color: "var(--text-secondary)", marginTop: "0.4rem", fontStyle: "italic", lineHeight: 1.55 }}>
                    &ldquo;{cand.assertion_normalized_en}&rdquo;
                  </p>
                )}
              </CardHeader>

              <CardContent style={{ paddingTop: 0 }}>
                {/* Tradition & Provenance Meta */}
                <div
                  style={{
                    display: "flex",
                    gap: "1.5rem",
                    fontSize: "0.825rem",
                    color: "var(--text-secondary)",
                    marginBottom: "1rem",
                    padding: "0.75rem 1rem",
                    backgroundColor: "var(--bg-parchment)",
                    borderRadius: "var(--radius-sm)",
                    border: "1px solid var(--border-subtle)",
                    flexWrap: "wrap",
                  }}
                >
                  <div>Tradition: <strong style={{ color: "var(--text-primary)" }}>{cand.tradition_id}</strong></div>
                  <div>Artisan: <strong style={{ color: "var(--text-primary)" }}>{cand.artisan_id.slice(0, 10)}</strong></div>
                  <div>Date: {new Date(cand.created_at).toLocaleDateString()}</div>
                </div>

                {/* Review Action Buttons */}
                <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap", alignItems: "center", borderTop: "1px solid var(--border-subtle)", paddingTop: "0.85rem" }}>
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={isSubmittingReview}
                    onClick={() => handleApprove(cand)}
                  >
                    ✓ Approve Technique
                  </Button>

                  <Button
                    variant="outline"
                    size="sm"
                    disabled={isSubmittingReview}
                    onClick={() => {
                      setCorrectingCandidateId(cand.id);
                      setCorrectedText(cand.assertion_original);
                      setCorrectionComment("");
                    }}
                  >
                    ✏️ Edit Description
                  </Button>

                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={isSubmittingReview}
                    onClick={() => handleFlag(cand)}
                  >
                    🚩 Flag for Review
                  </Button>

                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={isSubmittingReview}
                    onClick={() => handleReject(cand)}
                    style={{ color: "var(--color-crimson)" }}
                  >
                    ✕ Reject
                  </Button>

                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => viewHistory(cand.id)}
                    style={{ marginLeft: "auto" }}
                  >
                    📜 History
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Correction Dialog */}
      <Dialog
        isOpen={Boolean(correctingCandidateId)}
        onClose={() => setCorrectingCandidateId(null)}
        title="Artisan Assertion Correction"
      >
        <div style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
          <p style={{ fontSize: "0.875rem", color: "var(--text-secondary)", lineHeight: 1.6 }}>
            Edit the AI-extracted candidate assertion to accurately reflect authentic motor procedures,
            chemical quantities, or traditional formulation:
          </p>

          <div>
            <label
              htmlFor="corrected-text-input"
              style={{ display: "block", fontSize: "0.85rem", fontWeight: 600, marginBottom: "0.35rem", color: "var(--text-primary)" }}
            >
              Corrected Assertion (Native Tamil Script)
            </label>
            <textarea
              id="corrected-text-input"
              rows={3}
              value={correctedText}
              onChange={(e) => setCorrectedText(e.target.value)}
              className="ui-textarea ui-input"
              style={{
                width: "100%",
                padding: "0.65rem 0.85rem",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--input-border, var(--border-strong))",
                fontFamily: "inherit",
                fontSize: "0.95rem",
                backgroundColor: "var(--input-bg, #FFFFFF)",
                color: "var(--input-text, var(--text-primary))",
              }}
              aria-required="true"
            />
          </div>

          <Input
            label="Correction Commentary / Rationale (Optional)"
            id="correction-comment-input"
            value={correctionComment}
            onChange={(e) => setCorrectionComment(e.target.value)}
            placeholder="e.g., soak time is 21 days, not 10 days"
          />

          <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem", marginTop: "0.5rem" }}>
            <Button variant="outline" onClick={() => setCorrectingCandidateId(null)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              disabled={isSubmittingReview || !correctedText.trim()}
              onClick={submitCorrection}
            >
              {isSubmittingReview ? "Submitting..." : "Submit Correction"}
            </Button>
          </div>
        </div>
      </Dialog>

      {/* History Dialog */}
      <Dialog
        isOpen={Boolean(historyClaimId)}
        onClose={() => setHistoryClaimId(null)}
        title="Claim Review & Audit History"
      >
        <div>
          {loadingHistory ? (
            <p style={{ textAlign: "center", padding: "1.5rem", color: "var(--text-secondary)" }}>Loading review events...</p>
          ) : historyError ? (
            <Alert variant="error" title="History Unavailable" style={{ marginBottom: "1rem" }}>
              {historyError}
            </Alert>
          ) : historyEvents.length === 0 ? (
            <p style={{ color: "var(--text-muted)", fontSize: "0.9rem" }}>
              No review events recorded yet for this claim.
            </p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem", maxHeight: "360px", overflowY: "auto" }}>
              {historyEvents.map((evt) => (
                <div
                  key={evt.id}
                  style={{
                    padding: "0.85rem",
                    borderRadius: "var(--radius-sm)",
                    backgroundColor: "var(--bg-parchment)",
                    fontSize: "0.85rem",
                    border: "1px solid var(--border-subtle)",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.35rem" }}>
                    <Badge variant="terracotta" size="sm">
                      {evt.action}
                    </Badge>
                    <span style={{ color: "var(--text-muted)", fontSize: "0.75rem" }}>
                      {new Date(evt.created_at).toLocaleString()}
                    </span>
                  </div>
                  <div style={{ color: "var(--text-secondary)" }}>
                    Reviewer: <strong>{evt.reviewer_id.slice(0, 10)}</strong> ({evt.reviewer_role})
                  </div>
                  {evt.commentary && (
                    <p style={{ marginTop: "0.35rem", fontStyle: "italic", color: "var(--text-primary)", margin: 0 }}>
                      &ldquo;{evt.commentary}&rdquo;
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}

          <div style={{ display: "flex", justifyContent: "flex-end", marginTop: "1.25rem" }}>
            <Button variant="outline" size="sm" onClick={() => setHistoryClaimId(null)}>
              Close
            </Button>
          </div>
        </div>
      </Dialog>
    </div>
  );
}
