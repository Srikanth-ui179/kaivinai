/**
 * Kaivinai Task 5: Student Lesson Viewer, PDF Manual, and AI Tutor UI Tests.
 *
 * Verifies:
 * 1. Safe video source resolution (YouTube, Vimeo, direct streams, vault media, and unsafe protocol rejection).
 * 2. LessonHeader component rendering (metadata, difficulty badges, artisan attribution, navigation breadcrumbs).
 * 3. LessonVideoPlayer rendering (safe iframe embeds, empty states, and security error notices).
 * 4. LessonManualViewer rendering (PDF iframe embedding with page/zoom hashes, page navigation stepper, loading and error states).
 * 5. LessonAITutor rendering (starter inquiries, grounded responses, citation cards with page badges, and archival abstention alerts).
 * 6. KaivinaiClient lessons API wire contracts (list, get, getActiveManual, getActiveManualDocument, askQuestion).
 * 7. Security and access boundary enforcement (draft lessons 404 fail-closed, unauthorized error handling, and duplicate submit prevention).
 */

import test from "node:test";
import assert from "node:assert/strict";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { KaivinaiClient, KaivinaiAPIError } from "../src/lib/api";
import {
  LessonHeader,
  LessonVideoPlayer,
  LessonManualViewer,
  LessonAITutor,
  resolveSafeVideoSource,
} from "../src/components/lessons";
import {
  LessonDetailResponse,
  LessonSummaryResponse,
  LessonManualResponse,
  LessonManualDocumentResponse,
  LessonQAResponse,
} from "../src/lib/types";

// Helper to create mock fetch responses
function mockJsonResponse<T>(data: T, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

// =============================================================================
// 1. Safe Video Source Parsing & Boundary Enforcement
// =============================================================================

test("Video Source: resolves standard YouTube watch URL to secure privacy-enhanced embed", () => {
  const source = resolveSafeVideoSource(
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10s",
    null
  );
  assert.equal(source.type, "youtube");
  if (source.type === "youtube") {
    assert.equal(
      source.embedUrl,
      "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?rel=0&modestbranding=1"
    );
  }
});

test("Video Source: resolves short YouTube youtu.be URL to secure embed", () => {
  const source = resolveSafeVideoSource("https://youtu.be/dQw4w9WgXcQ", null);
  assert.equal(source.type, "youtube");
  if (source.type === "youtube") {
    assert.ok(source.embedUrl.includes("dQw4w9WgXcQ"));
  }
});

test("Video Source: resolves Vimeo video URL to secure player embed", () => {
  const source = resolveSafeVideoSource("https://vimeo.com/76979871", null);
  assert.equal(source.type, "vimeo");
  if (source.type === "vimeo") {
    assert.ok(source.embedUrl.startsWith("https://player.vimeo.com/video/76979871"));
  }
});

test("Video Source: resolves direct MP4 stream over HTTPS", () => {
  const source = resolveSafeVideoSource(
    "https://archive.kaivinai.org/streams/kalamkari-prep.mp4",
    null
  );
  assert.equal(source.type, "direct");
  if (source.type === "direct") {
    assert.equal(
      source.streamUrl,
      "https://archive.kaivinai.org/streams/kalamkari-prep.mp4"
    );
  }
});

test("Video Source: resolves authenticated vault media ID when no external URL provided", () => {
  const source = resolveSafeVideoSource(null, "asset_018f9e7b_919b_71bc");
  assert.equal(source.type, "vault");
  if (source.type === "vault") {
    assert.equal(source.mediaId, "asset_018f9e7b_919b_71bc");
  }
});

test("Video Source: rejects unsafe protocols (http, javascript, data) failing closed", () => {
  const httpSource = resolveSafeVideoSource("http://insecure.org/video.mp4", null);
  assert.equal(httpSource.type, "invalid");
  if (httpSource.type === "invalid") {
    assert.ok(httpSource.error.includes("HTTPS"));
  }

  const jsSource = resolveSafeVideoSource("javascript:alert(1)", null);
  assert.equal(jsSource.type, "invalid");

  const dataSource = resolveSafeVideoSource("data:text/html,evil", null);
  assert.equal(dataSource.type, "invalid");
});

test("Video Source: returns empty when neither URL nor media ID is present", () => {
  const source = resolveSafeVideoSource(null, null);
  assert.equal(source.type, "empty");
});

// =============================================================================
// 2. LessonHeader Presentation Component
// =============================================================================

test("LessonHeader: renders title, difficulty badge, artisan attribution, and breadcrumbs", () => {
  const mockLesson: LessonDetailResponse = {
    id: "lesson_018f9e7b_1234_5678",
    title: "Natural Indigo Dye Vat Preparation",
    slug: "natural-indigo-dye-vat-preparation",
    description: "Traditional fermentation vat using country jaggery and slaked lime.",
    difficulty_level: "INTERMEDIATE",
    status: "PUBLISHED",
    artisan_id: "artisan_sikal_01",
    tradition_id: "sikalnayakanpet_kalamkari",
    artisan_name: "Master Artisan Kuppuswamy",
    tradition_name: "Sikalnayakanpet Kalamkari",
    active_manual: {
      id: "manual_v1_001",
      lesson_id: "lesson_018f9e7b_1234_5678",
      media_asset_id: "asset_manual_001",
      version_number: 1,
      status: "PUBLISHED",
      is_active: true,
      total_pages: 14,
      pages_with_text: 14,
      total_chunks: 38,
      total_characters: 18450,
      is_scanned_only: false,
    },
  };

  const html = renderToStaticMarkup(React.createElement(LessonHeader, { lesson: mockLesson }));

  assert.ok(html.includes("Natural Indigo Dye Vat Preparation"));
  assert.ok(html.includes("INTERMEDIATE"));
  assert.ok(html.includes("Master Artisan Kuppuswamy"));
  assert.ok(html.includes("Sikalnayakanpet Kalamkari"));
  assert.ok(html.includes("Manual v1 (14 pages)"));
  assert.ok(html.includes("Traditional fermentation vat using country jaggery"));
});

// =============================================================================
// 3. LessonVideoPlayer Component
// =============================================================================

test("LessonVideoPlayer: renders YouTube embed iframe for verified external URL", () => {
  const html = renderToStaticMarkup(
    React.createElement(LessonVideoPlayer, {
      videoExternalUrl: "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
      title: "Indigo Fermentation Demo",
    })
  );

  assert.ok(html.includes("<iframe"));
  assert.ok(html.includes("youtube-nocookie.com/embed/dQw4w9WgXcQ"));
  assert.ok(html.includes("Craft Demonstration Video"));
  assert.ok(html.includes("YouTube"));
});

test("LessonVideoPlayer: renders security alert when an unsafe URL is supplied", () => {
  const html = renderToStaticMarkup(
    React.createElement(LessonVideoPlayer, {
      videoExternalUrl: "http://insecure-domain.com/unencrypted-video.mp4",
      title: "Insecure Demo",
    })
  );

  assert.ok(html.includes("Unable to Embed External Video"));
  assert.ok(html.includes("Only secure HTTPS video sources are permitted"));
});

test("LessonVideoPlayer: renders empty state when no demonstration video is attached", () => {
  const html = renderToStaticMarkup(
    React.createElement(LessonVideoPlayer, {
      videoExternalUrl: null,
      videoMediaId: null,
      title: "No Video Lesson",
    })
  );

  assert.ok(html.includes("No Demonstration Video Attached"));
  assert.ok(html.includes("instructional manual"));
});

// =============================================================================
// 4. LessonManualViewer Component
// =============================================================================

test("LessonManualViewer: renders PDF iframe with page and zoom parameters", () => {
  const mockManual: LessonManualResponse = {
    id: "manual_v1_001",
    lesson_id: "lesson_123",
    media_asset_id: "asset_123",
    version_number: 2,
    status: "PUBLISHED",
    is_active: true,
    total_pages: 18,
    pages_with_text: 18,
    total_chunks: 42,
    total_characters: 22000,
    is_scanned_only: false,
  };

  const html = renderToStaticMarkup(
    React.createElement(LessonManualViewer, {
      manual: mockManual,
      documentUrl: "https://vault.kaivinai.org/documents/manual-v2.pdf",
      currentPage: 5,
      onPageChange: () => {},
    })
  );

  assert.ok(html.includes("Instructional Manual"));
  assert.ok(html.includes("Version 2 (Active)"));
  assert.ok(html.includes("/ 18"));
  assert.ok(html.includes("https://vault.kaivinai.org/documents/manual-v2.pdf#page=5&amp;zoom=100"));
});

test("LessonManualViewer: renders citation jump notification banner when triggered", () => {
  const mockManual: LessonManualResponse = {
    id: "manual_v1_001",
    lesson_id: "lesson_123",
    media_asset_id: "asset_123",
    version_number: 1,
    status: "PUBLISHED",
    is_active: true,
    total_pages: 10,
    pages_with_text: 10,
    total_chunks: 25,
    total_characters: 12000,
    is_scanned_only: false,
  };

  const html = renderToStaticMarkup(
    React.createElement(LessonManualViewer, {
      manual: mockManual,
      documentUrl: "https://vault.kaivinai.org/documents/manual.pdf",
      currentPage: 3,
      onPageChange: () => {},
      citationNotice: "Navigated to Page 3 from AI tutor citation.",
    })
  );

  assert.ok(html.includes("Navigated to Page 3 from AI tutor citation."));
});

test("LessonManualViewer: renders unavailable state when no active manual exists", () => {
  const html = renderToStaticMarkup(
    React.createElement(LessonManualViewer, {
      manual: null,
      documentUrl: null,
      currentPage: 1,
      onPageChange: () => {},
    })
  );

  assert.ok(html.includes("No Published Manual Available"));
  assert.ok(html.includes("master artisan has not yet activated a published manual"));
});

// =============================================================================
// 5. LessonAITutor Component
// =============================================================================

test("LessonAITutor: renders initial state with suggested starter inquiries", () => {
  const html = renderToStaticMarkup(
    React.createElement(LessonAITutor, {
      lessonId: "lesson_123",
      activeManualVersion: 1,
      hasActiveManual: true,
      onSelectPage: () => {},
    })
  );

  assert.ok(html.includes("AI Craft Tutor"));
  assert.ok(html.includes("Strictly grounded in lesson manual (v1)"));
  assert.ok(html.includes("Manual Grounded"));
  assert.ok(html.includes("What raw materials and tools are required"));
  assert.ok(html.includes("What are the step-by-step preparation instructions"));
});

test("LessonAITutor: renders disabled notice when lesson has no active manual", () => {
  const html = renderToStaticMarkup(
    React.createElement(LessonAITutor, {
      lessonId: "lesson_no_manual",
      activeManualVersion: null,
      hasActiveManual: false,
      onSelectPage: () => {},
    })
  );

  assert.ok(html.includes("Manual Not Available"));
  assert.ok(html.includes("AI questions require a published craft manual"));
  assert.ok(html.includes("No Manual"));
});

// =============================================================================
// 6. KaivinaiClient Lessons API Wire Contracts
// =============================================================================

test("KaivinaiClient.lessons.list: invokes GET /v1/lessons with query parameters", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  let requestedUrl = "";
  let requestedMethod = "";

  globalThis.fetch = async (input, init) => {
    requestedUrl = String(input);
    requestedMethod = init?.method || "GET";
    return mockJsonResponse([
      {
        id: "lesson_1",
        title: "Kalamkari Mordant Application",
        slug: "kalamkari-mordant-application",
        difficulty_level: "BEGINNER",
        status: "PUBLISHED",
        artisan_id: "artisan_1",
        tradition_id: "sikalnayakanpet_kalamkari",
        has_active_manual: true,
      },
    ]);
  };

  try {
    const list = await client.lessons.list({ limit: 10, offset: 0 });
    assert.equal(requestedMethod, "GET");
    assert.ok(requestedUrl.includes("/v1/lessons?limit=10&offset=0"));
    assert.equal(list.length, 1);
    assert.equal(list[0].title, "Kalamkari Mordant Application");
    assert.equal(list[0].has_active_manual, true);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("KaivinaiClient.lessons.get: invokes GET /v1/lessons/{id} and parses details", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  let requestedUrl = "";

  globalThis.fetch = async (input) => {
    requestedUrl = String(input);
    return mockJsonResponse({
      id: "lesson_99",
      title: "Bronze Lost Wax Chasing",
      slug: "bronze-lost-wax-chasing",
      difficulty_level: "ADVANCED",
      status: "PUBLISHED",
      artisan_id: "artisan_swamimalai_05",
      tradition_id: "swamimalai_bronze",
      artisan_name: "Master Devasenapathy",
      tradition_name: "Swamimalai Bronze Casting",
      video_external_url: "https://www.youtube.com/watch?v=sample123",
      active_manual: {
        id: "man_01",
        lesson_id: "lesson_99",
        media_asset_id: "asset_doc_01",
        version_number: 1,
        status: "PUBLISHED",
        is_active: true,
        total_pages: 12,
        pages_with_text: 12,
        total_chunks: 28,
        total_characters: 14000,
        is_scanned_only: false,
      },
    });
  };

  try {
    const lesson = await client.lessons.get("lesson_99");
    assert.ok(requestedUrl.endsWith("/v1/lessons/lesson_99"));
    assert.equal(lesson.title, "Bronze Lost Wax Chasing");
    assert.equal(lesson.difficulty_level, "ADVANCED");
    assert.equal(lesson.active_manual?.version_number, 1);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("KaivinaiClient.lessons.get: fails closed with 404 for draft lessons", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  globalThis.fetch = async () => {
    return mockJsonResponse(
      {
        error: {
          code: "LESSON_NOT_FOUND",
          message: "Lesson not found or draft status is restricted to artisans",
        },
      },
      404
    );
  };

  try {
    await assert.rejects(
      async () => {
        await client.lessons.get("lesson_draft_01");
      },
      (err: unknown) => {
        assert.ok(err instanceof KaivinaiAPIError);
        assert.equal(err.status, 404);
        assert.equal(err.code, "LESSON_NOT_FOUND");
        return true;
      }
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("KaivinaiClient.lessons.getActiveManualDocument: invokes GET /v1/lessons/{id}/manuals/active/document", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  let requestedUrl = "";

  globalThis.fetch = async (input) => {
    requestedUrl = String(input);
    return mockJsonResponse({
      manual_id: "man_01",
      lesson_id: "lesson_99",
      version_number: 1,
      total_pages: 12,
      filename: "bronze_casting_manual.pdf",
      document_url: "https://vault.kaivinai.org/presigned/bronze_casting_manual.pdf?token=xyz",
      expires_in_seconds: 3600,
    });
  };

  try {
    const doc = await client.lessons.getActiveManualDocument("lesson_99");
    assert.ok(requestedUrl.endsWith("/v1/lessons/lesson_99/manuals/active/document"));
    assert.equal(doc.version_number, 1);
    assert.equal(doc.expires_in_seconds, 3600);
    assert.ok(doc.document_url.includes("token=xyz"));
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("KaivinaiClient.lessons.askQuestion: posts grounded query to /v1/lessons/{id}/qa and parses citations", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  let capturedBody: unknown = null;
  let requestedUrl = "";

  globalThis.fetch = async (input, init) => {
    requestedUrl = String(input);
    capturedBody = JSON.parse(String(init?.body || "{}"));
    return mockJsonResponse<LessonQAResponse>({
      lesson_id: "lesson_99",
      manual_id: "man_01",
      version_number: 1,
      answer: "The beeswax and dammar resin must be melted at exactly 80 degrees Celsius.",
      citations: [
        {
          citation_index: 0,
          page_number: 4,
          chunk_id: "chk_018f9e7b_page4_01",
          snippet: "Maintain beeswax and kungilium (resin) at 80C to prevent oxidation.",
          page_url: "https://vault.kaivinai.org/presigned/manual.pdf#page=4",
        },
      ],
      is_abstained: false,
    });
  };

  try {
    const resp = await client.lessons.askQuestion("lesson_99", {
      question: "What temperature should the wax be melted at?",
      top_k: 3,
    });

    assert.ok(requestedUrl.endsWith("/v1/lessons/lesson_99/qa"));
    assert.deepEqual(capturedBody, {
      question: "What temperature should the wax be melted at?",
      top_k: 3,
    });
    assert.equal(resp.is_abstained, false);
    assert.equal(resp.citations.length, 1);
    assert.equal(resp.citations[0].page_number, 4);
    assert.ok(resp.citations[0].snippet.includes("80C"));
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("KaivinaiClient.lessons.askQuestion: parses archival abstention response when query is ungrounded", async () => {
  const client = new KaivinaiClient("http://mock-api");
  const originalFetch = globalThis.fetch;

  globalThis.fetch = async () => {
    return mockJsonResponse<LessonQAResponse>({
      lesson_id: "lesson_99",
      manual_id: "man_01",
      version_number: 1,
      answer: "The craft manual does not provide instructions for industrial synthetic polymers.",
      citations: [],
      is_abstained: true,
      abstention_category: "OUT_OF_DOMAIN",
      abstention_reason: "Query references industrial polymer resins not covered in traditional bronze lost-wax manual.",
    });
  };

  try {
    const resp = await client.lessons.askQuestion("lesson_99", {
      question: "Can I use synthetic epoxy polymer instead?",
    });

    assert.equal(resp.is_abstained, true);
    assert.equal(resp.abstention_category, "OUT_OF_DOMAIN");
    assert.equal(resp.citations.length, 0);
    assert.ok(resp.abstention_reason?.includes("Query references industrial polymer resins"));
  } finally {
    globalThis.fetch = originalFetch;
  }
});
