"use client";

import React, { useState, useRef, useEffect } from "react";
import {
  LessonQAResponse,
  LessonQACitationResponse,
} from "../../lib/types";
import { apiClient, KaivinaiAPIError } from "../../lib/api";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "../ui/Card";
import { EpistemicBadge } from "../ui/EpistemicBadge";
import { Alert } from "../ui/Alert";

export interface TutorMessage {
  id: string;
  role: "user" | "tutor";
  question?: string;
  timestamp: string;
  response?: LessonQAResponse | null;
  error?: string | null;
  errorCode?: string | null;
  isLoading?: boolean;
}

export interface LessonAITutorProps {
  lessonId: string;
  activeManualVersion?: number | null;
  hasActiveManual?: boolean;
  onSelectPage: (pageNumber: number) => void;
  className?: string;
}

export function LessonAITutor({
  lessonId,
  activeManualVersion,
  hasActiveManual = true,
  onSelectPage,
  className = "",
}: LessonAITutorProps) {
  const [messages, setMessages] = useState<TutorMessage[]>([]);
  const [inputQuestion, setInputQuestion] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [selectedCitationKey, setSelectedCitationKey] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Auto-scroll to bottom of chat when new message arrives
  useEffect(() => {
    if (messages.length > 0) {
      messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages]);

  const starterQuestions = [
    "What raw materials and tools are required for this lesson?",
    "What are the step-by-step preparation instructions?",
    "What safety precautions and traditional techniques are emphasized?",
  ];

  const handleSendQuestion = async (questionText: string) => {
    const trimmed = questionText.trim();
    if (!trimmed || isSubmitting || !hasActiveManual) return;

    // Prevent duplicate submission check
    setIsSubmitting(true);

    const messageId = `msg_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`;
    const newMsg: TutorMessage = {
      id: messageId,
      role: "tutor",
      question: trimmed,
      timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      isLoading: true,
      error: null,
      response: null,
    };

    setMessages((prev) => [...prev, newMsg]);
    setInputQuestion("");

    try {
      const response = await apiClient.lessons.askQuestion(lessonId, {
        question: trimmed,
        top_k: 5,
      });

      setMessages((prev) =>
        prev.map((m) =>
          m.id === messageId
            ? {
                ...m,
                isLoading: false,
                response,
              }
            : m
        )
      );
    } catch (err: unknown) {
      let safeErrorMessage =
        "The AI grounding service encountered an unexpected error. Please try again.";
      let errorCode: string | null = null;

      if (err instanceof KaivinaiAPIError) {
        errorCode = err.code;
        if (err.status === 401 || err.code === "UNAUTHORIZED") {
          safeErrorMessage = "Please sign in to ask questions to the AI tutor.";
        } else if (err.status === 404 || err.code === "NO_ACTIVE_MANUAL") {
          safeErrorMessage =
            "No active published craft manual is currently available for this lesson.";
        } else if (err.status === 429) {
          safeErrorMessage = "Too many questions sent. Please wait a moment before trying again.";
        } else if (err.status === 503 || err.code === "NETWORK_ERROR") {
          safeErrorMessage =
            "The archival grounding service is temporarily unreachable. Please verify your connection or try again shortly.";
        } else if (err.message) {
          safeErrorMessage = err.message;
        }
      } else if (err instanceof Error) {
        safeErrorMessage = err.message;
      }

      setMessages((prev) =>
        prev.map((m) =>
          m.id === messageId
            ? {
                ...m,
                isLoading: false,
                error: safeErrorMessage,
                errorCode,
              }
            : m
        )
      );
    } finally {
      setIsSubmitting(false);
      setTimeout(() => {
        inputRef.current?.focus();
      }, 50);
    }
  };

  const handleRetry = (msg: TutorMessage) => {
    if (msg.question && !isSubmitting) {
      // Remove failed message and resubmit
      setMessages((prev) => prev.filter((m) => m.id !== msg.id));
      handleSendQuestion(msg.question);
    }
  };

  const handleCitationClick = (citation: LessonQACitationResponse, key: string) => {
    setSelectedCitationKey(key);
    onSelectPage(citation.page_number);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSendQuestion(inputQuestion);
    }
  };

  return (
    <Card
      style={{
        display: "flex",
        flexDirection: "column",
        height: "100%",
        minHeight: "580px",
        backgroundColor: "var(--bg-surface)",
        border: "1px solid var(--border-subtle)",
        boxShadow: "var(--shadow-sm)",
      }}
      className={`lesson-ai-tutor ${className}`}
    >
      {/* Tutor Header */}
      <CardHeader
        style={{
          padding: "1rem 1.25rem",
          borderBottom: "1px solid var(--border-subtle)",
          backgroundColor: "var(--bg-canvas)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
            <span
              style={{
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
                width: "2rem",
                height: "2rem",
                borderRadius: "50%",
                backgroundColor: "var(--color-terracotta)",
                color: "#ffffff",
                fontSize: "1rem",
                fontWeight: "bold",
              }}
              aria-hidden="true"
            >
              ✦
            </span>
            <div>
              <CardTitle style={{ fontSize: "1.05rem", margin: 0, color: "var(--text-primary)" }}>
                AI Craft Tutor
              </CardTitle>
              <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                Strictly grounded in lesson manual
                {activeManualVersion != null ? ` (v${activeManualVersion})` : ""}
              </span>
            </div>
          </div>

          <Badge variant={hasActiveManual ? "forest" : "slate"} size="sm">
            {hasActiveManual ? "Manual Grounded" : "No Manual"}
          </Badge>
        </div>
      </CardHeader>

      {/* Manual Inactive / Unavailable Notice */}
      {!hasActiveManual && (
        <div style={{ padding: "0.75rem 1rem" }}>
          <Alert variant="warning" title="Manual Not Available">
            This lesson does not have an active published manual yet. AI questions require a
            published craft manual to ensure citations and grounding integrity.
          </Alert>
        </div>
      )}

      {/* Chat Messages Body */}
      <CardContent
        style={{
          flex: 1,
          overflowY: "auto",
          padding: "1rem",
          display: "flex",
          flexDirection: "column",
          gap: "1.25rem",
        }}
        aria-live="polite"
        role="log"
      >
        {messages.length === 0 ? (
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              textAlign: "center",
              height: "100%",
              padding: "2rem 1rem",
              color: "var(--text-muted)",
            }}
          >
            <div
              style={{
                width: "3rem",
                height: "3rem",
                borderRadius: "50%",
                backgroundColor: "var(--bg-canvas)",
                border: "1px dashed var(--border-subtle)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: "1.4rem",
                marginBottom: "1rem",
                color: "var(--color-terracotta)",
              }}
            >
              📖
            </div>
            <h4
              style={{
                margin: "0 0 0.5rem 0",
                fontSize: "1rem",
                color: "var(--text-primary)",
                fontWeight: 600,
              }}
            >
              Have a question about this craft?
            </h4>
            <p style={{ margin: "0 0 1.25rem 0", fontSize: "0.85rem", maxWidth: "340px" }}>
              Ask anything regarding techniques, material recipes, or process steps. Every response
              is cited directly against the artisan&apos;s published manual.
            </p>

            {hasActiveManual && (
              <div
                style={{
                  display: "flex",
                  flexDirection: "column",
                  gap: "0.5rem",
                  width: "100%",
                  maxWidth: "360px",
                }}
              >
                <span
                  style={{
                    fontSize: "0.75rem",
                    fontWeight: 600,
                    textTransform: "uppercase",
                    letterSpacing: "0.05em",
                    color: "var(--text-muted)",
                    textAlign: "left",
                  }}
                >
                  Suggested Inquiries
                </span>
                {starterQuestions.map((q, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => handleSendQuestion(q)}
                    disabled={isSubmitting}
                    style={{
                      padding: "0.6rem 0.85rem",
                      borderRadius: "var(--radius-sm)",
                      border: "1px solid var(--border-subtle)",
                      backgroundColor: "var(--bg-canvas)",
                      color: "var(--text-primary)",
                      fontSize: "0.82rem",
                      textAlign: "left",
                      cursor: "pointer",
                      transition: "border-color 0.15s, background-color 0.15s",
                    }}
                    onMouseEnter={(e) => {
                      e.currentTarget.style.borderColor = "var(--color-terracotta)";
                      e.currentTarget.style.backgroundColor = "var(--bg-surface)";
                    }}
                    onMouseLeave={(e) => {
                      e.currentTarget.style.borderColor = "var(--border-subtle)";
                      e.currentTarget.style.backgroundColor = "var(--bg-canvas)";
                    }}
                  >
                    💬 {q}
                  </button>
                ))}
              </div>
            )}
          </div>
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              style={{
                display: "flex",
                flexDirection: "column",
                gap: "0.75rem",
              }}
            >
              {/* User Question */}
              {msg.question && (
                <div
                  style={{
                    alignSelf: "flex-end",
                    maxWidth: "85%",
                    backgroundColor: "var(--color-terracotta)",
                    color: "#ffffff",
                    padding: "0.75rem 1rem",
                    borderRadius: "1rem 1rem 0.2rem 1rem",
                    fontSize: "0.88rem",
                    lineHeight: 1.45,
                    boxShadow: "var(--shadow-sm)",
                    wordBreak: "break-word",
                  }}
                >
                  <p style={{ margin: 0 }}>{msg.question}</p>
                  <span
                    style={{
                      display: "block",
                      fontSize: "0.7rem",
                      opacity: 0.85,
                      marginTop: "0.3rem",
                      textAlign: "right",
                    }}
                  >
                    {msg.timestamp}
                  </span>
                </div>
              )}

              {/* Tutor Loading State */}
              {msg.isLoading && (
                <div
                  style={{
                    alignSelf: "flex-start",
                    maxWidth: "88%",
                    backgroundColor: "var(--bg-canvas)",
                    border: "1px solid var(--border-subtle)",
                    borderRadius: "1rem 1rem 1rem 0.2rem",
                    padding: "1rem",
                    display: "flex",
                    alignItems: "center",
                    gap: "0.75rem",
                    color: "var(--text-muted)",
                    fontSize: "0.85rem",
                  }}
                >
                  <span
                    style={{
                      display: "inline-block",
                      animation: "spin 1s linear infinite",
                      fontSize: "1.1rem",
                    }}
                  >
                    ⟳
                  </span>
                  <span>Retrieving verified craft manual chunks &amp; grounding answer...</span>
                </div>
              )}

              {/* Error State */}
              {msg.error && (
                <div
                  style={{
                    alignSelf: "flex-start",
                    width: "100%",
                    maxWidth: "92%",
                  }}
                >
                  <Alert variant="error" title="Grounding Service Error">
                    <p style={{ margin: "0 0 0.5rem 0", fontSize: "0.85rem" }}>{msg.error}</p>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => handleRetry(msg)}
                      disabled={isSubmitting}
                      style={{ marginTop: "0.25rem" }}
                    >
                      ↻ Retry Question
                    </Button>
                  </Alert>
                </div>
              )}

              {/* Grounded Response / Abstention */}
              {msg.response && (
                <div
                  style={{
                    alignSelf: "flex-start",
                    maxWidth: "92%",
                    width: "100%",
                    backgroundColor: msg.response.is_abstained
                      ? "var(--bg-canvas)"
                      : "var(--bg-surface)",
                    border: msg.response.is_abstained
                      ? "1px dashed var(--color-slate-abstained)"
                      : "1px solid var(--border-subtle)",
                    borderRadius: "1rem 1rem 1rem 0.2rem",
                    padding: "1.1rem",
                    boxShadow: "var(--shadow-sm)",
                    display: "flex",
                    flexDirection: "column",
                    gap: "0.85rem",
                  }}
                >
                  {/* Status header */}
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: "0.5rem",
                      flexWrap: "wrap",
                      paddingBottom: "0.5rem",
                      borderBottom: "1px solid var(--border-subtle)",
                    }}
                  >
                    <div style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}>
                      <EpistemicBadge
                        status={msg.response.is_abstained ? "ABSTAINED" : "FULLY_GROUNDED"}
                        size="sm"
                      />
                      {msg.response.version_number != null && (
                        <Badge variant="ochre" size="sm">
                          Manual v{msg.response.version_number}
                        </Badge>
                      )}
                    </div>
                    <span style={{ fontSize: "0.72rem", color: "var(--text-muted)" }}>
                      {msg.timestamp}
                    </span>
                  </div>

                  {/* Abstention Explanation Notice */}
                  {msg.response.is_abstained ? (
                    <div>
                      <div
                        style={{
                          backgroundColor: "var(--color-slate-light)",
                          borderLeft: "3px solid var(--color-slate-abstained)",
                          padding: "0.6rem 0.85rem",
                          borderRadius: "0 var(--radius-sm) var(--radius-sm) 0",
                          marginBottom: "0.65rem",
                        }}
                      >
                        <strong
                          style={{
                            display: "block",
                            fontSize: "0.82rem",
                            color: "var(--color-slate-abstained)",
                            marginBottom: "0.2rem",
                          }}
                        >
                          Archival Abstention Notice
                          {msg.response.abstention_category
                            ? ` (${msg.response.abstention_category})`
                            : ""}
                        </strong>
                        <p
                          style={{
                            margin: 0,
                            fontSize: "0.82rem",
                            color: "var(--text-secondary)",
                            lineHeight: 1.4,
                          }}
                        >
                          {msg.response.abstention_reason ||
                            "The manual does not contain sufficient verified evidence to answer this craft inquiry safely."}
                        </p>
                      </div>

                      <p
                        style={{
                          margin: 0,
                          fontSize: "0.88rem",
                          lineHeight: 1.55,
                          color: "var(--text-primary)",
                          fontStyle: "italic",
                        }}
                      >
                        &ldquo;{msg.response.answer}&rdquo;
                      </p>
                    </div>
                  ) : (
                    /* Grounded Answer Text */
                    <div style={{ fontSize: "0.88rem", lineHeight: 1.55, color: "var(--text-primary)" }}>
                      <p style={{ margin: 0, whiteSpace: "pre-line" }}>{msg.response.answer}</p>
                    </div>
                  )}

                  {/* Citations List */}
                  {msg.response.citations && msg.response.citations.length > 0 && (
                    <div
                      style={{
                        marginTop: "0.35rem",
                        paddingTop: "0.75rem",
                        borderTop: "1px solid var(--border-subtle)",
                      }}
                    >
                      <div
                        style={{
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "space-between",
                          marginBottom: "0.5rem",
                        }}
                      >
                        <span
                          style={{
                            fontSize: "0.75rem",
                            fontWeight: 600,
                            textTransform: "uppercase",
                            letterSpacing: "0.04em",
                            color: "var(--text-muted)",
                          }}
                        >
                          Verified Manual Citations ({msg.response.citations.length})
                        </span>
                        <span style={{ fontSize: "0.72rem", color: "var(--text-muted)" }}>
                          Click a citation to jump to the PDF page
                        </span>
                      </div>

                      <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                        {msg.response.citations.map((c, cIdx) => {
                          const citeKey = `${msg.id}_cite_${cIdx}_${c.page_number}`;
                          const isSelected = selectedCitationKey === citeKey;

                          return (
                            <div
                              key={citeKey}
                              role="button"
                              tabIndex={0}
                              onClick={() => handleCitationClick(c, citeKey)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter" || e.key === " ") {
                                  e.preventDefault();
                                  handleCitationClick(c, citeKey);
                                }
                              }}
                              style={{
                                display: "flex",
                                flexDirection: "column",
                                gap: "0.3rem",
                                padding: "0.6rem 0.8rem",
                                borderRadius: "var(--radius-sm)",
                                backgroundColor: isSelected
                                  ? "var(--color-terracotta-light)"
                                  : "var(--bg-canvas)",
                                border: isSelected
                                  ? "1px solid var(--color-terracotta)"
                                  : "1px solid var(--border-subtle)",
                                cursor: "pointer",
                                transition: "all 0.15s ease-in-out",
                                outline: "none",
                              }}
                              onMouseEnter={(e) => {
                                if (!isSelected) {
                                  e.currentTarget.style.borderColor = "var(--color-terracotta)";
                                  e.currentTarget.style.backgroundColor = "var(--bg-surface)";
                                }
                              }}
                              onMouseLeave={(e) => {
                                if (!isSelected) {
                                  e.currentTarget.style.borderColor = "var(--border-subtle)";
                                  e.currentTarget.style.backgroundColor = "var(--bg-canvas)";
                                }
                              }}
                              aria-label={`Citation on Page ${c.page_number}: ${c.snippet}`}
                            >
                              <div
                                style={{
                                  display: "flex",
                                  alignItems: "center",
                                  justifyContent: "space-between",
                                }}
                              >
                                <span
                                  style={{
                                    display: "inline-flex",
                                    alignItems: "center",
                                    gap: "0.3rem",
                                    fontSize: "0.76rem",
                                    fontWeight: 700,
                                    color: "var(--color-terracotta)",
                                  }}
                                >
                                  📄 Page {c.page_number}
                                </span>
                                <span
                                  style={{
                                    fontSize: "0.7rem",
                                    color: "var(--text-muted)",
                                  }}
                                >
                                  Jump to Manual ↗
                                </span>
                              </div>

                              <p
                                style={{
                                  margin: 0,
                                  fontSize: "0.78rem",
                                  color: "var(--text-secondary)",
                                  lineHeight: 1.4,
                                  fontStyle: "italic",
                                  overflow: "hidden",
                                  textOverflow: "ellipsis",
                                  display: "-webkit-box",
                                  WebkitLineClamp: 2,
                                  WebkitBoxOrient: "vertical",
                                }}
                              >
                                &ldquo;{c.snippet}&rdquo;
                              </p>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          ))
        )}
        <div ref={messagesEndRef} />
      </CardContent>

      {/* Input Box and Submit Controls */}
      <div
        style={{
          padding: "0.85rem 1rem",
          borderTop: "1px solid var(--border-subtle)",
          backgroundColor: "var(--bg-canvas)",
        }}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSendQuestion(inputQuestion);
          }}
          style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}
        >
          <div style={{ position: "relative" }}>
            <textarea
              ref={inputRef}
              value={inputQuestion}
              onChange={(e) => setInputQuestion(e.target.value)}
              onKeyDown={handleKeyDown}
              disabled={isSubmitting || !hasActiveManual}
              placeholder={
                hasActiveManual
                  ? "Ask the AI tutor a question about this craft technique..."
                  : "AI questions are unavailable without an active manual..."
              }
              rows={2}
              maxLength={1000}
              aria-label="Ask a question to the craft AI tutor"
              style={{
                width: "100%",
                padding: "0.65rem 0.85rem",
                borderRadius: "var(--radius-sm)",
                border: "1px solid var(--border-subtle)",
                backgroundColor: "var(--bg-surface)",
                color: "var(--text-primary)",
                fontSize: "0.88rem",
                lineHeight: 1.4,
                resize: "none",
                outline: "none",
                fontFamily: "inherit",
                boxSizing: "border-box",
              }}
              onFocus={(e) => {
                e.currentTarget.style.borderColor = "var(--color-terracotta)";
              }}
              onBlur={(e) => {
                e.currentTarget.style.borderColor = "var(--border-subtle)";
              }}
            />
          </div>

          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: "0.5rem",
            }}
          >
            <span
              style={{
                fontSize: "0.72rem",
                color: inputQuestion.length > 900 ? "var(--color-crimson)" : "var(--text-muted)",
              }}
            >
              {inputQuestion.length}/1000 characters
            </span>

            <Button
              type="submit"
              variant="primary"
              size="sm"
              disabled={
                isSubmitting ||
                !hasActiveManual ||
                inputQuestion.trim().length === 0 ||
                inputQuestion.trim().length > 1000
              }
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "0.4rem",
                minWidth: "130px",
                justifyContent: "center",
              }}
            >
              {isSubmitting ? (
                <>
                  <span
                    style={{
                      display: "inline-block",
                      animation: "spin 1s linear infinite",
                    }}
                  >
                    ⟳
                  </span>
                  Grounding...
                </>
              ) : (
                <>Ask Tutor ↵</>
              )}
            </Button>
          </div>
        </form>
      </div>
    </Card>
  );
}
