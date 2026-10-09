"""Mock Speech-to-Text Adapter for Stage 13.

Deterministic, pure-Python transcription adapter providing timestamped segments,
word-level confidence alignments, and execution trace metadata without external
AI vendor dependencies.
"""

from datetime import UTC, datetime

from app.adapters.interfaces import (
    CostTelemetry,
    ExecutionTraceMetadata,
    TranscriptResult,
    TranscriptSegment,
    TranscriptWord,
)


class MockSpeechToTextAdapter:
    """Deterministic mock speech-to-text adapter implementing SpeechToTextProvider."""

    def __init__(
        self,
        model_id: str = "mock-stt-indic-v1",
        model_version: str = "1.0.0",
        provider_id: str = "mock-internal",
    ) -> None:
        self.model_id = model_id
        self.model_version = model_version
        self.provider_id = provider_id

    async def transcribe(
        self,
        audio_bytes: bytes,
        language: str = "ta",
        glossary: list[str] | None = None,
    ) -> TranscriptResult:
        """Transcribe audio bytes into deterministic timestamped text segments."""
        start_time = datetime.now(UTC).isoformat()
        audio_len = len(audio_bytes)

        # Deterministic synthetic duration: approx 16000 bytes/sec for 16kHz 16-bit mono PCM
        duration_sec = max(1.0, round(audio_len / 32000.0, 2))
        total_ms = int(duration_sec * 1000)

        # Base mock transcription text based on language and audio
        if language == "ta":
            base_tokens = [
                "இயற்கை",
                "சாயங்கள்",
                "மற்றும்",
                "மரபுவழி",
                "கைவினை",
                "நுட்பங்கள்",
            ]
        else:
            base_tokens = [
                "traditional",
                "natural",
                "mordant",
                "craft",
                "technique",
                "knowledge",
            ]

        # If glossary terms provided, incorporate them deterministically
        if glossary:
            tokens_to_use = list(glossary) + base_tokens
        else:
            tokens_to_use = base_tokens

        # Synthesize words across total_ms
        num_words = len(tokens_to_use)
        step_ms = max(100, total_ms // num_words) if num_words > 0 else total_ms
        words: list[TranscriptWord] = []
        for idx, token in enumerate(tokens_to_use):
            w_start = idx * step_ms
            w_end = min(total_ms, (idx + 1) * step_ms)
            words.append(
                TranscriptWord(
                    word=token,
                    start_ms=w_start,
                    end_ms=w_end,
                    confidence=0.95,
                )
            )

        full_text = " ".join(tokens_to_use)

        # Synthesize 1-2 segments bounding the words
        mid_idx = num_words // 2
        segments: list[TranscriptSegment] = []
        if mid_idx > 0:
            seg1_words = words[:mid_idx]
            seg2_words = words[mid_idx:]
            segments.append(
                TranscriptSegment(
                    start_ms=seg1_words[0].start_ms,
                    end_ms=seg1_words[-1].end_ms,
                    text=" ".join(w.word for w in seg1_words),
                    confidence=0.96,
                    words=seg1_words,
                )
            )
            segments.append(
                TranscriptSegment(
                    start_ms=seg2_words[0].start_ms,
                    end_ms=seg2_words[-1].end_ms,
                    text=" ".join(w.word for w in seg2_words),
                    confidence=0.94,
                    words=seg2_words,
                )
            )
        else:
            segments.append(
                TranscriptSegment(
                    start_ms=0,
                    end_ms=total_ms,
                    text=full_text,
                    confidence=0.95,
                    words=words,
                )
            )

        trace = ExecutionTraceMetadata(
            capability="speech_to_text",
            provider_id=self.provider_id,
            model_id=self.model_id,
            model_version=self.model_version,
            input_language=language,
            output_language=language,
            execution_start_time=start_time,
            execution_duration_ms=15,
            cost_telemetry=CostTelemetry(
                input_media_duration_sec=duration_sec,
                estimated_cost_usd=0.0,
            ),
        )

        return TranscriptResult(
            full_text=full_text,
            segments=segments,
            words=words,
            detected_language=language,
            language_confidence=0.99,
            trace=trace,
        )


__all__ = ["MockSpeechToTextAdapter"]
