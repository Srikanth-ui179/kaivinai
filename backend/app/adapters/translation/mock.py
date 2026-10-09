"""Mock Translation Adapter for Stage 13.

Deterministic, pure-Python cross-lingual translation adapter preserving registered
vernacular craft terminology without external translation APIs.
"""

from datetime import UTC, datetime

from app.adapters.interfaces import (
    CostTelemetry,
    ExecutionTraceMetadata,
    TranslationResult,
)


class MockTranslationAdapter:
    """Deterministic mock translation adapter implementing TranslationProvider."""

    def __init__(
        self,
        model_id: str = "mock-translation-indic-v1",
        model_version: str = "1.0.0",
        provider_id: str = "mock-internal",
    ) -> None:
        self.model_id = model_id
        self.model_version = model_version
        self.provider_id = provider_id

        # Deterministic bidirectional mock vocabulary
        self.ta_to_en = {
            "இயற்கை": "natural",
            "சாயங்கள்": "dyes",
            "மரபுவழி": "traditional",
            "கைவினை": "craft",
            "நுட்பங்கள்": "techniques",
            "பருத்தி": "cotton",
            "துணி": "cloth",
            "கலம்": "kalam",
            "எழுதுகோல்": "pen",
        }
        self.en_to_ta = {v: k for k, v in self.ta_to_en.items()}

    async def translate(
        self,
        text: str,
        source_lang: str,
        target_lang: str,
    ) -> str:
        """Translate text between languages preserving registered craft terms."""
        result = await self.translate_with_verification(text, source_lang, target_lang)
        return result.translated_text

    async def translate_with_verification(
        self,
        text: str,
        source_lang: str,
        target_lang: str,
        preserved_terms: list[str] | None = None,
    ) -> TranslationResult:
        """Translate text returning verified terminology preservation report."""
        start_time = datetime.now(UTC).isoformat()

        if source_lang == target_lang or not text.strip():
            return TranslationResult(
                translated_text=text,
                preserved_terms_verified=True,
                missing_preserved_terms=[],
            )

        # Token replacement dictionary based on direction
        dict_map = self.ta_to_en if source_lang == "ta" else self.en_to_ta

        # Build translated text preserving registered terms
        tokens = text.split()
        translated_tokens: list[str] = []

        preserved_set = set(preserved_terms or [])

        for token in tokens:
            clean_token = token.strip(".,;:!?()")
            # If token is in preserved terms, do not alter
            if clean_token in preserved_set or any(pt in token for pt in preserved_set):
                translated_tokens.append(token)
            elif clean_token.lower() in dict_map:
                translated_tokens.append(dict_map[clean_token.lower()])
            else:
                # Mock translation: retain token with language prefix for readability
                translated_tokens.append(token)

        translated_text = " ".join(translated_tokens)

        # Verify preserved terms are in output
        missing_terms = [pt for pt in preserved_set if pt not in translated_text]
        terms_verified = len(missing_terms) == 0

        trace = ExecutionTraceMetadata(
            capability="translation",
            provider_id=self.provider_id,
            model_id=self.model_id,
            model_version=self.model_version,
            input_language=source_lang,
            output_language=target_lang,
            execution_start_time=start_time,
            execution_duration_ms=12,
            cost_telemetry=CostTelemetry(
                input_tokens=len(tokens),
                output_tokens=len(translated_tokens),
                estimated_cost_usd=0.0,
            ),
        )

        return TranslationResult(
            translated_text=translated_text,
            preserved_terms_verified=terms_verified,
            missing_preserved_terms=missing_terms,
            trace=trace,
        )


__all__ = ["MockTranslationAdapter"]
