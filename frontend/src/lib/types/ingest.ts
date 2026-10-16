/**
 * Media ingestion and asset contracts mirroring Phase 10 Section 7.
 */

export interface MediaUploadInitiateRequest {
  artisan_id: string;
  tradition_id: string;
  filename: string;
  mime_type: string;
  file_size_bytes: number;
  sha256_checksum: string;
  consent_deed_id: string;
}

export interface MediaUploadInitiateResponse {
  upload_id: string;
  presigned_put_url: string;
  staging_s3_key: string;
  expires_in_seconds: number;
  sha256_checksum: string;
  headers: Record<string, string>;
}

export interface MediaUploadVerifyRequest {
  upload_id: string;
  sha256_checksum: string;
  artisan_id: string;
  tradition_id: string;
}

export interface MediaAssetResponse {
  media_asset_id: string;
  asset_id?: string;
  artisan_id: string;
  tradition_id: string;
  storage_key?: string;
  filename?: string;
  file_size_bytes: number;
  mime_type: string;
  media_type?: string;
  sha256_checksum: string;
  status?: string;
  is_duplicate?: boolean;
  created_at: string;
}

export interface DirectUploadResponse {
  media_asset_id: string;
  asset_id?: string;
  artisan_id: string;
  tradition_id: string;
  file_size_bytes: number;
  sha256_checksum: string;
  status: string;
  created_at: string;
}

export interface IngestionRequest {
  media_asset_id: string;
  pipeline_version?: string;
}

export interface IngestionJobResponse {
  job_id: string;
  ingestion_run_id: string;
  media_asset_id: string;
  status: "ENQUEUED" | "PROCESSING" | "COMPLETED" | "FAILED";
  created_at: string;
}
