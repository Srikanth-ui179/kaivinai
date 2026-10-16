/**
 * Asynchronous job lifecycle contracts mirroring Phase 10 Section 26.7.
 */

export type JobStatus =
  | "PENDING"
  | "IN_PROGRESS"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED";

export interface AsyncJobResponse {
  job_id: string;
  job_type: string;
  status: JobStatus;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  progress?: Record<string, unknown> | null;
  result_reference?: string | null;
  retry_state?: Record<string, unknown> | null;
  error_detail?: Record<string, unknown> | null;
  correlation_id: string;
}
