"""Phase 9 capability adapters and external client implementations.

Provides pure abstract protocols and deterministic mock implementations for all
eight AI capability dimensions, plus Stage 11 object storage adapters.
"""

from app.adapters.embeddings import MockEmbeddingAdapter
from app.adapters.extraction import MockExtractionAdapter
from app.adapters.generation import MockGroundedGenerationAdapter
from app.adapters.interfaces import (
    AbstentionCategory,
    CandidateClaimDraft,
    CitationBinding,
    CostTelemetry,
    EmbeddingProvider,
    EmbeddingResult,
    EntailmentStatus,
    ExecutionTraceMetadata,
    ExtractionProvider,
    GenerationDraft,
    GroundedGenerationProvider,
    GroundingValidatorProvider,
    KeyframeData,
    PropositionEvaluation,
    RankedCandidate,
    RerankerCandidate,
    RerankerProvider,
    RerankerResult,
    RetrievedEvidenceBundle,
    SpeechToTextProvider,
    TranscriptResult,
    TranscriptSegment,
    TranscriptWord,
    TranslationProvider,
    TranslationResult,
    TransliterationProvider,
    TransliterationResult,
    TransliterationScheme,
    ValidationReport,
    ValidationVerdict,
)
from app.adapters.reranker import MockRerankerAdapter
from app.adapters.storage import (
    PresignedUrlResult,
    ResolvedEvidenceStream,
    S3StorageAdapter,
    StorageAdapter,
    StorageError,
    StorageImmutableObjectError,
    StorageObjectMetadata,
)
from app.adapters.stt import MockSpeechToTextAdapter
from app.adapters.translation import MockTranslationAdapter
from app.adapters.transliteration import MockTransliterationAdapter
from app.adapters.validation import (
    DeterministicGroundingValidatorAdapter,
    MockGroundingValidatorAdapter,
)

__all__ = [
    # Stage 11 Storage
    "PresignedUrlResult",
    "ResolvedEvidenceStream",
    "S3StorageAdapter",
    "StorageAdapter",
    "StorageError",
    "StorageImmutableObjectError",
    "StorageObjectMetadata",
    # Stage 13 Common Trace Telemetry
    "CostTelemetry",
    "ExecutionTraceMetadata",
    # Stage 13 Capability 1: Speech-to-Text
    "SpeechToTextProvider",
    "MockSpeechToTextAdapter",
    "TranscriptWord",
    "TranscriptSegment",
    "TranscriptResult",
    # Stage 13 Capability 2: Embeddings
    "EmbeddingProvider",
    "MockEmbeddingAdapter",
    "EmbeddingResult",
    # Stage 13 Capability 3: Reranker
    "RerankerProvider",
    "MockRerankerAdapter",
    "RerankerCandidate",
    "RankedCandidate",
    "RerankerResult",
    # Stage 13 Capability 4: Extraction
    "ExtractionProvider",
    "MockExtractionAdapter",
    "KeyframeData",
    "CandidateClaimDraft",
    # Stage 13 Capability 5: Grounded Generation
    "GroundedGenerationProvider",
    "MockGroundedGenerationAdapter",
    "AbstentionCategory",
    "CitationBinding",
    "RetrievedEvidenceBundle",
    "GenerationDraft",
    # Stage 13 Capability 6: Grounding Validator
    "GroundingValidatorProvider",
    "DeterministicGroundingValidatorAdapter",
    "MockGroundingValidatorAdapter",
    "EntailmentStatus",
    "ValidationVerdict",
    "PropositionEvaluation",
    "ValidationReport",
    # Stage 13 Capability 7: Translation
    "TranslationProvider",
    "MockTranslationAdapter",
    "TranslationResult",
    # Stage 13 Capability 8: Transliteration
    "TransliterationProvider",
    "MockTransliterationAdapter",
    "TransliterationScheme",
    "TransliterationResult",
]
