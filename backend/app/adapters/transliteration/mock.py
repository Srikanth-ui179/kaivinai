"""Mock Transliteration Adapter for Stage 13.

Deterministic, pure-Python language-neutral transliteration adapter converting
vernacular script terms into ISO 15919 diacritics, learner-friendly phonetic forms,
and canonical entity glosses without external libraries.
"""

from datetime import UTC, datetime

from app.adapters.interfaces import (
    CostTelemetry,
    ExecutionTraceMetadata,
    TransliterationResult,
    TransliterationScheme,
)


class MockTransliterationAdapter:
    """Deterministic mock transliteration adapter implementing TransliterationProvider."""

    def __init__(
        self,
        model_id: str = "mock-transliteration-indic-v1",
        model_version: str = "1.0.0",
        provider_id: str = "mock-internal",
    ) -> None:
        self.model_id = model_id
        self.model_version = model_version
        self.provider_id = provider_id

        # Deterministic term mappings across schemes
        self.glossary_iso = {
            "கலம்": "kalam",
            "கலம்சாரி": "kalamsāri",
            "கலம்காரி": "kalamkāri",
            "சாயங்கள்": "cāyaṅkaḷ",
            "தஞ்சாவூர்": "tañcāvūr",
            "மரபு": "marapu",
            "கைவினை": "kaiviṉai",
            "பருத்தி": "parutti",
            "துணி": "tuṇi",
        }
        self.glossary_learner = {
            "கலம்": "kalam",
            "கலம்சாரி": "kalamkari",
            "கலம்காரி": "kalamkari",
            "சாயங்கள்": "sayangal",
            "தஞ்சாவூர்": "thanjavur",
            "மரபு": "marabu",
            "கைவினை": "kaivinai",
            "பருத்தி": "paruthi",
            "துணி": "thuni",
        }
        self.glossary_canonical = {
            "கலம்": "Pen (Kalam)",
            "கலம்சாரி": "Kalamkari Craft",
            "கலம்காரி": "Kalamkari Craft",
            "சாயங்கள்": "Natural Dyes",
            "தஞ்சாவூர்": "Thanjavur Tradition",
            "மரபு": "Artisanal Lineage",
            "கைவினை": "Kaivinai Heritage",
            "பருத்தி": "Cotton Cloth",
            "துணி": "Fabric",
        }

    async def transliterate(
        self,
        text: str,
        source_script: str,
        target_scheme: str,
    ) -> str:
        """Generate transliterated phonetic representation of vernacular term."""
        result = await self.transliterate_result(text, source_script, target_scheme)
        return result.transliterated_text

    async def transliterate_result(
        self,
        text: str,
        source_script: str,
        target_scheme: str,
        canonical_term: str | None = None,
    ) -> TransliterationResult:
        """Generate rich transliteration result with scheme and execution trace."""
        start_time = datetime.now(UTC).isoformat()

        scheme_normalized = target_scheme.upper()
        if scheme_normalized == TransliterationScheme.ISO_15919:
            mapping = self.glossary_iso
        elif scheme_normalized == TransliterationScheme.CANONICAL_ENTITY:
            mapping = self.glossary_canonical
        else:
            mapping = self.glossary_learner

        words = text.split()
        out_words: list[str] = []
        for w in words:
            clean_w = w.strip(".,;:!?()")
            if clean_w in mapping:
                out_words.append(mapping[clean_w])
            else:
                # Deterministic fallback phonetic transliteration
                out_words.append(clean_w)

        transliterated_text = " ".join(out_words)

        trace = ExecutionTraceMetadata(
            capability="transliteration",
            provider_id=self.provider_id,
            model_id=self.model_id,
            model_version=self.model_version,
            execution_start_time=start_time,
            execution_duration_ms=8,
            cost_telemetry=CostTelemetry(
                input_tokens=len(words),
                output_tokens=len(out_words),
                estimated_cost_usd=0.0,
            ),
        )

        return TransliterationResult(
            transliterated_text=transliterated_text,
            scheme=target_scheme,
            canonical_term=canonical_term or mapping.get(text.strip()),
            trace=trace,
        )


__all__ = ["MockTransliterationAdapter"]
