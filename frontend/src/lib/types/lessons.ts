/**
 * Lesson and Lesson Manual wire types for Kaivinai Visual Craft-Learning Platform.
 */

export interface LessonSummaryResponse {
  id: string;
  title: string;
  slug: string;
  description?: string | null;
  difficulty_level: "BEGINNER" | "INTERMEDIATE" | "ADVANCED";
  status: "DRAFT" | "PUBLISHED" | "ARCHIVED";
  artisan_id: string;
  tradition_id: string;
  has_active_manual: boolean;
  created_at?: string | null;
}

export interface LessonManualResponse {
  id: string;
  lesson_id: string;
  media_asset_id: string;
  version_number: number;
  status: "PROCESSING" | "READY" | "PUBLISHED" | "SUPERSEDED" | "FAILED";
  is_active: boolean;
  total_pages: number;
  pages_with_text: number;
  total_chunks: number;
  total_characters: number;
  is_scanned_only: boolean;
  processing_error?: string | null;
}

export interface LessonDetailResponse {
  id: string;
  title: string;
  slug: string;
  description?: string | null;
  difficulty_level: "BEGINNER" | "INTERMEDIATE" | "ADVANCED";
  status: "DRAFT" | "PUBLISHED" | "ARCHIVED";
  artisan_id: string;
  tradition_id: string;
  artisan_name?: string | null;
  tradition_name?: string | null;
  video_media_id?: string | null;
  video_external_url?: string | null;
  active_manual?: LessonManualResponse | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface LessonManualDocumentResponse {
  manual_id: string;
  lesson_id: string;
  version_number: number;
  total_pages: number;
  filename: string;
  document_url: string;
  expires_in_seconds: number;
}

export interface LessonQARequest {
  question: string;
  top_k?: number;
}

export interface LessonQACitationResponse {
  citation_index: number;
  page_number: number;
  chunk_id: string;
  snippet: string;
  page_url: string;
}

export interface LessonQAResponse {
  lesson_id: string;
  manual_id?: string | null;
  version_number?: number | null;
  answer: string;
  citations: LessonQACitationResponse[];
  is_abstained: boolean;
  abstention_category?: string | null;
  abstention_reason?: string | null;
}

export interface LessonCreateRequest {
  title: string;
  description?: string | null;
  tradition_id: string;
  difficulty_level?: "BEGINNER" | "INTERMEDIATE" | "ADVANCED";
  video_external_url?: string | null;
  video_media_id?: string | null;
}

export interface LessonManualIngestRequest {
  media_asset_id: string;
}

export interface LessonManualIngestionResponse {
  manual_id: string;
  lesson_id: string;
  media_asset_id: string;
  version_number: number;
  status: "PROCESSING" | "READY" | "PUBLISHED" | "SUPERSEDED" | "FAILED";
  is_active: boolean;
  total_pages: number;
  pages_with_text: number;
  total_chunks: number;
  total_characters: number;
  is_scanned_only: boolean;
  error?: string | null;
  error_code?: string | null;
}
