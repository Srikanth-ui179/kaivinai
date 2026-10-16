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
    try {
      await apiClient.review.reviewClaim(candidate.id, {
        action: "FLAG_FOR_ATTENTION",
        commentary: "Flagged for curatorial review and dialect verification.",
      });
      setReviewSuccessMessage(`Claim '${candidate.id.slice(0, 8)}...' flagged for attention.`);
      loadCandidates();
      if (onReviewCompleted) onReviewCompleted();
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setError(err.message);
        setCorrelationId(err.correlationId || null);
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
    try {
      await apiClient.review.reviewClaim(correctingCandidateId, {
        action: "CORRECT",
        corrected_assertion: correctedText.trim(),
        commentary: correctionComment.trim() || "Artisan assertion correction",
      });
      setReviewSuccessMessage("Assertion corrected and promoted to revised canonical candidate.");
      setCorrectingCandidateId(null);
      setCorrectedText("");
      setCorrectionComment("");
      loadCandidates();
      if (onReviewCompleted) onReviewCompleted();
    } catch (err) {
      if (err instanceof KaivinaiAPIError) {
        setError(err.message);
        setCorrelationId(err.correlationId || null);
      } else {
        setError("Failed to submit corrected assertion.");
      }
    } finally {
      setIsSubmittingReview(false);
    }
  };

  const viewHistory = async (claimId: string) => {
    setHistoryClaimId(claimId);
    setLoadingHistory(true);
    try {
      const events = await apiClient.review.getHistory(claimId);
      setHistoryEvents(events || []);
    } catch {
      setHistoryEvents([]);
    } finally {
      setLoadingHistory(false);
    }
  };

  return (
    <div>
      {/* Epistemic Authority Invariant Banner */}
      <div
        style={{
          backgroundColor: "var(--color-terracotta-light)",
          borderLeft: "4px solid var(--color-terracotta)",
          padding: "1rem 1.25rem",
          borderRadius: "0 var(--radius-sm) var(--radius-sm) 0",
          marginBottom: "1.5rem",
          fontSize: "0.875rem",
          lineHeight: 1.5,
        }}
      >
        <strong>🏛️ Epistemic Authority Invariant:</strong> AI-extracted claims remain{" "}
        <code>CANDIDATE</code> status until authenticated human review. Approvals promote assertions to{" "}
        <code>ARTISAN_APPROVED</code> canonical knowledge. Curators may flag or recommend, but artisan authority governs community craft traditions.
      </div>

      {/* Review Feedback Alerts */}
      {reviewSuccessMessage && (
        <Alert
          variant="success"
          title="Review Recorded"
          style={{ marginBottom: "1.25rem" }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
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
          title="Review Action Error"
          correlationId={correlationId || undefined}
          style={{ marginBottom: "1.25rem" }}
        >
          {error}
        </Alert>
      )}

      {/* Loading State */}
      {isLoading ? (
        <div role="status" aria-live="polite" style={{ textAlign: "center", padding: "3rem" }}>
          <p style={{ color: "var(--text-secondary)" }}>Loading candidate knowledge review queue...</p>
        </div>
      ) : candidates.length === 0 ? (
        <Card style={{ textAlign: "center", padding: "3rem 1.5rem" }}>
          <CardTitle style={{ color: "var(--text-primary)", marginBottom: "0.5rem" }}>
            No Pending Candidate Extractions
          </CardTitle>
          <p style={{ color: "var(--text-muted)", maxWidth: "500px", margin: "0 auto 1.5rem auto" }}>
            All extractions for this tradition have been reviewed or no media extractions have been dispatched yet.
          </p>
          <Button variant="outline" size="sm" onClick={loadCandidates}>
            Refresh Queue
          </Button>
        </Card>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "1fr", gap: "1.25rem" }}>
          {candidates.map((cand) => (
            <Card key={cand.id} style={{ boxShadow: "var(--shadow-sm)" }}>
              <CardHeader style={{ paddingBottom: "0.75rem" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
                  <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
                    <EpistemicBadge status={cand.status} size="sm" />
                    <Badge variant="ochre" size="sm">
                      {cand.claim_type.replace(/_/g, " ")}
                    </Badge>
                  </div>

                  <span style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                    Candidate ID: <code>{cand.id.slice(0, 10)}...</code>
                  </span>
                </div>

                <CardTitle style={{ marginTop: "0.75rem", fontSize: "1.15rem", lineHeight: 1.4 }}>
                  {cand.assertion_original}
                </CardTitle>

                {cand.assertion_normalized_en && (
                  <p style={{ fontSize: "0.9rem", color: "var(--text-secondary)", marginTop: "0.25rem", fontStyle: "italic" }}>
                    &ldquo;{cand.assertion_normalized_en}&rdquo;
                  </p>
                )}
              </CardHeader>

              <CardContent style={{ paddingTop: 0 }}>
                {/* Tradition & Provenance Meta */}
                <div style={{ display: "flex", gap: "1.5rem", fontSize: "0.8rem", color: "var(--text-muted)", marginBottom: "1rem" }}>
                  <div>Tradition: <strong style={{ color: "var(--text-primary)" }}>{cand.tradition_id}</strong></div>
                  <div>Artisan: <strong style={{ color: "var(--text-primary)" }}>{cand.artisan_id.slice(0, 10)}</strong></div>
                  <div>Extracted: {new Date(cand.created_at).toLocaleDateString()}</div>
                </div>

                {/* Review Action Buttons */}
                <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center", borderTop: "1px solid var(--border-subtle)", paddingTop: "0.75rem" }}>
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={isSubmittingReview}
                    onClick={() => handleApprove(cand)}
                  >
                    ✓ Canonical Approve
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
                    ✏️ Correct Assertion
                  </Button>

                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={isSubmittingReview}
                    onClick={() => handleFlag(cand)}
                  >
                    🚩 Flag for Attention
                  </Button>

                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={isSubmittingReview}
                    onClick={() => handleReject(cand)}
                    style={{ color: "var(--color-crimson)" }}
                  >
                    ✕ Reject Error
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
        <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          <p style={{ fontSize: "0.875rem", color: "var(--text-secondary)" }}>
            Edit the AI-extracted candidate assertion to accurately reflect authentic motor procedures,
            chemical quantities, or traditional formulation:
          </p>

          <div>
            <label
              htmlFor="corrected-text-input"
              style={{ display: "block", fontSize: "0.85rem", fontWeight: 600, marginBottom: "0.3rem" }}
            >
              Corrected Assertion (Native Tamil Script)
            </label>
            <textarea
              id="corrected-text-input"
              rows={3}
              value={correctedText}
              onChange={(e) => setCorrectedText(e.target.value)}
              style={{
                width: "100%",
                padding: "0.6rem 0.85rem",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-strong)",
                fontFamily: "inherit",
                fontSize: "0.95rem",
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
            <p style={{ textAlign: "center", padding: "1.5rem" }}>Loading review events...</p>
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
                    padding: "0.75rem",
                    borderRadius: "var(--radius-sm)",
                    backgroundColor: "var(--bg-surface-subtle)",
                    fontSize: "0.85rem",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.25rem" }}>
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
                    <p style={{ marginTop: "0.3rem", fontStyle: "italic", color: "var(--text-primary)" }}>
                      &ldquo;{evt.commentary}&rdquo;
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}

          <div style={{ display: "flex", justifyContent: "flex-end", marginTop: "1rem" }}>
            <Button variant="outline" size="sm" onClick={() => setHistoryClaimId(null)}>
              Close
            </Button>
          </div>
        </div>
      </Dialog>
    </div>
  );
}
