"""Celery background worker task definitions and sandbox foundation."""

from app.workers.celery_app import (
    QUEUE_AI_EXTRACTION,
    QUEUE_EVAL_OFFLINE,
    QUEUE_MEDIA_TRANSCODE,
    celery_app,
    create_celery_app,
)
from app.workers.embedding_tasks import (
    execute_claim_embedding_purge,
    execute_claim_embedding_sync,
    purge_claim_embedding,
    sync_claim_embedding,
)
from app.workers.eval_tasks import (
    EvaluationWorkerError,
    compare_benchmarks,
    run_benchmarks,
)
from app.workers.extraction_tasks import (
    ExtractionError,
    ExtractionExecutionError,
    execute_candidate_extraction,
    extract_candidate_claims,
)
from app.workers.sandbox import (
    DEAD_LETTER_KEY,
    SandboxBaseTask,
    failing_sandbox_task,
    ping_worker,
    record_dead_letter,
    validate_safe_payload,
)
from app.workers.transcode_tasks import (
    ConcurrentExecutionError,
    ConsentRevokedError,
    DistributedMediaLock,
    MediaProbeError,
    MediaProcessingError,
    TranscodingExecutionError,
    execute_media_transcoding,
    transcode_media,
)

__all__ = [
    "ConcurrentExecutionError",
    "ConsentRevokedError",
    "DEAD_LETTER_KEY",
    "DistributedMediaLock",
    "EvaluationWorkerError",
    "ExtractionError",
    "ExtractionExecutionError",
    "MediaProbeError",
    "MediaProcessingError",
    "QUEUE_AI_EXTRACTION",
    "QUEUE_EVAL_OFFLINE",
    "QUEUE_MEDIA_TRANSCODE",
    "SandboxBaseTask",
    "TranscodingExecutionError",
    "celery_app",
    "compare_benchmarks",
    "create_celery_app",
    "execute_candidate_extraction",
    "execute_claim_embedding_purge",
    "execute_claim_embedding_sync",
    "execute_media_transcoding",
    "extract_candidate_claims",
    "failing_sandbox_task",
    "ping_worker",
    "purge_claim_embedding",
    "record_dead_letter",
    "run_benchmarks",
    "sync_claim_embedding",
    "transcode_media",
    "validate_safe_payload",
]
