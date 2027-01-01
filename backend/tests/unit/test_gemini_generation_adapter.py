"""Unit tests for GeminiGroundedGenerationAdapter and GroundedQAService integration.

Covers:
1. Prompt construction & bounded evidence formatting.
2. Structured response parsing (happy path).
3. Citation resolution and fabricated citation preservation.
4. Model-indicated domain abstention (insufficient / conflicting evidence).
5. Missing configuration and fail-fast behavior (no silent fallback).
6. Upstream API errors (429 rate limits, 500 provider errors, timeouts).
7. Malformed JSON and empty response handling.
8. GroundedQAService end-to-end integration with mocked Gemini client (no live key needed).
9. Distinguishing provider failures from evidence-based abstentions.
"""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.adapters.generation.gemini import (
    GeminiConfigurationError,
    GeminiGroundedGenerationAdapter,
    GeminiProviderError,
    GeminiRateLimitError,
    GeminiResponseParsingError,
    GeminiTimeoutError,
    build_system_instruction,
    extract_claim_text,
    format_evidence_bundle_prompt,
)
from app.adapters.interfaces import (
    AbstentionCategory,
    RetrievedEvidenceBundle,
)
from app.adapters.validation import MockGroundingValidatorAdapter
from app.api.deps import get_generation_adapter
from app.core.config import Settings
from app.core.errors import register_exception_handlers
from app.domain.grounded_generation import (
    GroundedAnswerStatus,
    GroundedGenerationConfig,
    ValidationVerdict,
)
from app.services.grounded_qa_service import GroundedQAService

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def sample_bundle() -> RetrievedEvidenceBundle:
    """Fixture providing a standard valid craft evidence bundle."""
    return RetrievedEvidenceBundle(
        bundle_id="bundle-kalamkari-001",
        query="What mordant is used in Sikalnayakanpet kalamkari?",
        craft_scope="sikalnayakanpet_kalamkari",
        claims=[
            {
                "id": "claim-mordant-1",
                "claim_id": "claim-mordant-1",
                "assertion": "Alum (padikaram) is dissolved in warm water to act as the primary mordant.",
                "assertion_original": "Alum (padikaram) is dissolved in warm water to act as the primary mordant.",
                "artisan_id": "artisan-ramesh",
                "tradition_id": "sikalnayakanpet_kalamkari",
                "status": "ARTISAN_APPROVED",
            },
            {
                "id": "claim-mordant-2",
                "claim_id": "claim-mordant-2",
                "assertion": "The cloth is steeped in the alum solution for twenty-four hours before red dyeing.",
                "assertion_original": "The cloth is steeped in the alum solution for twenty-four hours before red dyeing.",
                "artisan_id": "artisan-ramesh",
                "tradition_id": "sikalnayakanpet_kalamkari",
                "status": "ARTISAN_APPROVED",
            },
        ],
        evidence_anchors=[
            {
                "anchor_id": "anc-alum-1",
                "claim_id": "claim-mordant-1",
                "evidence_ref": "ev_alum_solution_token",
                "media_type": "VIDEO",
                "temporal_bounds": {"start_ms": 2000, "end_ms": 12000},
                "transcript_excerpt": "We mix rock alum powder into clean water until fully dissolved.",
            },
            {
                "anchor_id": "anc-alum-2",
                "claim_id": "claim-mordant-2",
                "evidence_ref": "ev_steeping_24h_token",
                "media_type": "VIDEO",
                "temporal_bounds": {"start_ms": 13000, "end_ms": 24000},
                "transcript_excerpt": "Leave the cotton cloth soaked overnight in the padikaram solution.",
            },
        ],
        relationships=[
            {
                "source_claim_id": "claim-mordant-1",
                "target_claim_id": "claim-mordant-2",
                "relationship_type": "PRECEDES",
            }
        ],
        usage_rights=[
            {
                "claim_id": "claim-mordant-1",
                "allows_ai_processing": True,
            },
            {
                "claim_id": "claim-mordant-2",
                "allows_ai_processing": True,
            },
        ],
    )


def make_mock_client(response_text: str, in_tokens: int = 150, out_tokens: int = 80) -> MagicMock:
    """Helper to create a mocked GenAI client returning specific text and token telemetry."""
    client = MagicMock()
    response = MagicMock()
    response.text = response_text
    response.usage_metadata.prompt_token_count = in_tokens
    response.usage_metadata.candidates_token_count = out_tokens

    client.aio.models.generate_content = AsyncMock(return_value=response)
    return client


# ==============================================================================
# 1. Prompt Construction Tests
# ==============================================================================


def test_system_instruction_contains_strict_grounding_rules() -> None:
    """Verify system instruction explicitly mandates evidence bounding and abstention."""
    inst = build_system_instruction(craft_scope="kalamkari")
    assert "Kaivinai" in inst
    assert "kalamkari" in inst
    assert "GROUNDING BOUNDARY" in inst
    assert "NO FABRICATION" in inst
    assert "ABSTENTION MANDATE" in inst
    assert "NEVER introduce outside knowledge" in inst


def test_format_evidence_bundle_prompt_includes_claims_and_anchors(
    sample_bundle: RetrievedEvidenceBundle,
) -> None:
    """Verify evidence bundle prompt context includes authorized claims and anchors."""
    prompt = format_evidence_bundle_prompt(
        prompt="What mordant is used?",
        evidence_bundle=sample_bundle,
        target_language="eng",
    )
    assert "Learner Inquiry: What mordant is used?" in prompt
    assert "[claim-mordant-1]" in prompt
    assert "Alum (padikaram)" in prompt
    assert "ev_alum_solution_token" in prompt
    assert "anc-alum-1" in prompt


# ==============================================================================
# 2. Empty Evidence Bundle Handling
# ==============================================================================


@pytest.mark.asyncio
async def test_empty_evidence_bundle_abstains_without_calling_gemini() -> None:
    """Empty evidence bundle triggers immediate domain abstention without calling Gemini."""
    client = MagicMock()
    client.aio.models.generate_content = AsyncMock()

    adapter = GeminiGroundedGenerationAdapter(
        api_key="mock-test-key",
        client=client,
    )

    empty_bundle = RetrievedEvidenceBundle(
        bundle_id="bundle-empty",
        query="Unknown query",
        claims=[],
    )

    draft = await adapter.generate_grounded_answer(
        prompt="Unknown query",
        evidence_bundle=empty_bundle,
    )

    assert draft.is_abstained is True
    assert draft.abstention_category == AbstentionCategory.NO_EVIDENCE
    assert client.aio.models.generate_content.call_count == 0


# ==============================================================================
# 3. Structured Output Parsing & Happy Path
# ==============================================================================


@pytest.mark.asyncio
async def test_successful_grounded_generation_mocked_gemini(
    sample_bundle: RetrievedEvidenceBundle,
) -> None:
    """Verify happy path parsing of structured Gemini response into GenerationDraft."""
    model_payload = {
        "is_abstained": False,
        "abstention_category": None,
        "abstention_reason": None,
        "answer_text": "In Sikalnayakanpet kalamkari, alum (padikaram) dissolved in warm water serves as the mordant [1]. The cloth is steeped for 24 hours [2].",
        "propositions": [
            "In Sikalnayakanpet kalamkari, alum (padikaram) dissolved in warm water serves as the mordant [1].",
            "The cloth is steeped for 24 hours [2].",
        ],
        "citations": [
            {
                "citation_index": 1,
                "claim_id": "claim-mordant-1",
                "evidence_ref": "ev_alum_solution_token",
            },
            {
                "citation_index": 2,
                "claim_id": "claim-mordant-2",
                "evidence_ref": "ev_steeping_24h_token",
            },
        ],
        "variation_summary": None,
    }

    client = make_mock_client(json.dumps(model_payload))
    adapter = GeminiGroundedGenerationAdapter(
        api_key="mock-key",
        model_id="gemini-2.5-flash",
        client=client,
    )

    draft = await adapter.generate_grounded_answer(
        prompt="What mordant is used?",
        evidence_bundle=sample_bundle,
    )

    assert draft.is_abstained is False
    assert "alum (padikaram)" in draft.answer_text
    assert len(draft.citations) == 2
    assert draft.citations[0].claim_id == "claim-mordant-1"
    assert draft.citations[0].evidence_ref == "ev_alum_solution_token"
    assert draft.citations[1].claim_id == "claim-mordant-2"
    assert draft.citations[1].evidence_ref == "ev_steeping_24h_token"
    assert len(draft.propositions) == 2
    assert draft.trace is not None
    assert draft.trace.provider_id == "google-gemini"
    assert draft.trace.model_id == "gemini-2.5-flash"
    assert draft.trace.cost_telemetry.input_tokens == 150
    assert draft.trace.cost_telemetry.output_tokens == 80


# ==============================================================================
# 4. Citation Resolution & Anti-Fabrication Behavior
# ==============================================================================


@pytest.mark.asyncio
async def test_citation_resolves_evidence_ref_from_bundle_anchors(
    sample_bundle: RetrievedEvidenceBundle,
) -> None:
    """When Gemini returns a valid claim_id but omits evidence_ref, adapter resolves it from bundle."""
    model_payload = {
        "is_abstained": False,
        "answer_text": "Alum is used as mordant [1].",
        "propositions": ["Alum is used as mordant [1]."],
        "citations": [
            {
                "citation_index": 1,
                "claim_id": "claim-mordant-1",
                "evidence_ref": None,  # Model omitted evidence_ref
            }
        ],
    }

    client = make_mock_client(json.dumps(model_payload))
    adapter = GeminiGroundedGenerationAdapter(api_key="mock-key", client=client)

    draft = await adapter.generate_grounded_answer("test", sample_bundle)
    assert draft.citations[0].claim_id == "claim-mordant-1"
    # Resolved from anchor in bundle
    assert draft.citations[0].evidence_ref == "ev_alum_solution_token"


@pytest.mark.asyncio
async def test_fabricated_citation_preserved_for_firewall_rejection(
    sample_bundle: RetrievedEvidenceBundle,
) -> None:
    """If Gemini hallucinates a non-existent claim ID, adapter does NOT manufacture fake evidence tokens."""
    model_payload = {
        "is_abstained": False,
        "answer_text": "Fabricated technique [1].",
        "propositions": ["Fabricated technique [1]."],
        "citations": [
            {
                "citation_index": 1,
                "claim_id": "claim-FABRICATED-999",
                "evidence_ref": None,
            }
        ],
    }

    client = make_mock_client(json.dumps(model_payload))
    adapter = GeminiGroundedGenerationAdapter(api_key="mock-key", client=client)

    draft = await adapter.generate_grounded_answer("test", sample_bundle)
    # The fabricated ID is preserved raw, without inventing an evidence token
    assert draft.citations[0].claim_id == "claim-FABRICATED-999"
    assert draft.citations[0].evidence_ref is None


# ==============================================================================
# 5. Model-Indicated Domain Abstention
# ==============================================================================


@pytest.mark.asyncio
async def test_model_abstention_insufficient_evidence(
    sample_bundle: RetrievedEvidenceBundle,
) -> None:
    """When Gemini recognizes that evidence is insufficient, adapter returns clean domain abstention."""
    model_payload = {
        "is_abstained": True,
        "abstention_category": "INSUFFICIENT_EVIDENCE",
        "abstention_reason": "Evidence describes mordanting with alum, but the query asks about indigo vat fermentation.",
        "answer_text": "The archives currently possess no verified artisan evidence regarding indigo fermentation.",
        "propositions": [],
        "citations": [],
    }

    client = make_mock_client(json.dumps(model_payload))
    adapter = GeminiGroundedGenerationAdapter(api_key="mock-key", client=client)

    draft = await adapter.generate_grounded_answer(
        prompt="How is the indigo fermentation done?",
        evidence_bundle=sample_bundle,
    )

    assert draft.is_abstained is True
    assert draft.abstention_category == AbstentionCategory.INSUFFICIENT_EVIDENCE
    assert "indigo vat fermentation" in (draft.abstention_reason or "")
    assert len(draft.citations) == 0


# ==============================================================================
# 6. Configuration & Fail-Fast (No Silent Fallback)
# ==============================================================================


def test_missing_api_key_raises_configuration_error() -> None:
    """Adapter raises GeminiConfigurationError when no key is configured."""
    with patch("app.adapters.generation.gemini.get_settings") as mock_get_settings:
        mock_settings = MagicMock(spec=Settings)
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
        mock_settings.GEMINI_TIMEOUT_SECONDS = 30.0
        mock_settings.effective_gemini_api_key = None
        mock_get_settings.return_value = mock_settings

        with pytest.raises(GeminiConfigurationError) as exc_info:
            GeminiGroundedGenerationAdapter(api_key=None, client=None)

        assert "Gemini API key is not configured" in str(exc_info.value)
        assert exc_info.value.code == "GEMINI_NOT_CONFIGURED"
        assert exc_info.value.http_status == 503


def test_deps_get_generation_adapter_fails_fast_when_gemini_selected_without_key() -> None:
    """FastAPI dependency fails fast with GeminiConfigurationError when GENERATION_PROVIDER='gemini' but key is unset."""
    with patch("app.api.deps.get_settings") as mock_get_settings:
        mock_settings = MagicMock(spec=Settings)
        mock_settings.GENERATION_PROVIDER = "gemini"
        mock_settings.is_gemini_configured = False
        mock_get_settings.return_value = mock_settings

        with pytest.raises(GeminiConfigurationError) as exc_info:
            get_generation_adapter()

        assert "Gemini provider is selected" in str(exc_info.value)
        assert exc_info.value.http_status == 503


def test_real_qa_endpoint_returns_safe_configuration_error_without_key() -> None:
    """The mounted API endpoint reports missing Gemini configuration without leaking details."""
    from app.api.deps import get_grounded_qa_service
    from app.api.v1.qa import router

    app = FastAPI()
    app.include_router(router, prefix="/v1")
    register_exception_handlers(app)
    app.dependency_overrides[get_grounded_qa_service] = lambda: _service_from_current_settings()

    with patch("app.api.deps.get_settings") as get_settings_mock:
        settings = MagicMock(spec=Settings)
        settings.GENERATION_PROVIDER = "gemini"
        settings.is_gemini_configured = False
        settings.EMBEDDING_PROVIDER = "mock"
        settings.EMBEDDING_DIMENSION = 1024
        get_settings_mock.return_value = settings
        response = TestClient(app).post("/v1/qa/query", json={"raw_query": "How is alum used?"})

    assert response.status_code == 503
    payload = response.json()["error"]
    assert payload["code"] == "GEMINI_NOT_CONFIGURED"
    assert "API key" in payload["message"]
    assert "details" not in payload
    assert "secret" not in response.text.lower()


def _service_from_current_settings() -> GroundedQAService:
    """Build the service through production dependency selection for endpoint tests."""
    from app.adapters.validation import MockGroundingValidatorAdapter
    from app.api.deps import get_generation_adapter

    return GroundedQAService(
        generation_provider=get_generation_adapter(),
        validation_provider=MockGroundingValidatorAdapter(),
    )


def test_real_qa_endpoint_selects_gemini_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """The mounted QA endpoint selects Gemini from configuration and safely abstains on no evidence."""
    from app.adapters.interfaces import RetrievedEvidenceBundle
    from app.api.deps import get_evidence_service, get_grounded_qa_service, get_retrieval_service
    from app.api.v1.qa import router

    app = FastAPI()
    app.include_router(router, prefix="/v1")
    register_exception_handlers(app)
    bundle = RetrievedEvidenceBundle(
        bundle_id="endpoint-empty-bundle",
        query="How is alum used?",
        claims=[],
        evidence_anchors=[],
        relationships=[],
        usage_rights=[],
    )
    app.dependency_overrides[get_retrieval_service] = lambda: SimpleNamespace(
        retrieve_candidates=AsyncMock(
            return_value=SimpleNamespace(
                query_text="How is alum used?",
                candidates=[],
                total_candidates=0,
                fusion_strategy="RRF",
                trace_id="retrieval-test",
            )
        )
    )
    app.dependency_overrides[get_evidence_service] = lambda: SimpleNamespace(
        assemble_evidence_bundle=AsyncMock(return_value=bundle)
    )
    app.dependency_overrides[get_grounded_qa_service] = lambda: _service_from_current_settings()

    monkeypatch.setenv("GENERATION_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-only-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test-model")
    monkeypatch.setenv("GEMINI_TIMEOUT_SECONDS", "5")
    monkeypatch.setattr("app.api.deps.get_settings", lambda: Settings(_env_file=None))  # type: ignore[call-arg]
    constructor = MagicMock(wraps=GeminiGroundedGenerationAdapter)
    monkeypatch.setattr("app.api.deps.GeminiGroundedGenerationAdapter", constructor)

    response = TestClient(app).post("/v1/qa/query", json={"raw_query": "How is alum used?"})

    assert response.status_code == 200, response.text
    assert response.json()["answer_status"] == "ABSTAINED"
    constructor.assert_called_once_with(
        api_key="test-only-key", model_id="gemini-test-model", timeout_seconds=5.0
    )


# ==============================================================================
# 7. Upstream Provider Errors & Timeouts
# ==============================================================================


@pytest.mark.asyncio
async def test_rate_limit_429_raises_gemini_rate_limit_error(
    sample_bundle: RetrievedEvidenceBundle,
) -> None:
    """HTTP 429 quota/rate limit raises GeminiRateLimitError."""
    client = MagicMock()
    mock_err = Exception("Resource has been exhausted (e.g. check quota).")
    mock_err.code = 429  # type: ignore[attr-defined]
    mock_err.message = "Rate limit exceeded"  # type: ignore[attr-defined]
    client.aio.models.generate_content = AsyncMock(side_effect=mock_err)

    adapter = GeminiGroundedGenerationAdapter(api_key="mock-key", client=client)

    with pytest.raises(GeminiRateLimitError) as exc_info:
        await adapter.generate_grounded_answer("test", sample_bundle)

    assert exc_info.value.http_status == 429
    assert exc_info.value.code == "GEMINI_RATE_LIMIT_EXCEEDED"


@pytest.mark.asyncio
async def test_provider_500_raises_gemini_provider_error(
    sample_bundle: RetrievedEvidenceBundle,
) -> None:
    """Upstream 500 error raises GeminiProviderError."""
    client = MagicMock()
    mock_err = Exception("Internal error on Gemini cluster.")
    mock_err.code = 500  # type: ignore[attr-defined]
    mock_err.message = "Internal cluster error"  # type: ignore[attr-defined]
    client.aio.models.generate_content = AsyncMock(side_effect=mock_err)

    adapter = GeminiGroundedGenerationAdapter(api_key="mock-key", client=client)

    with pytest.raises(GeminiProviderError) as exc_info:
        await adapter.generate_grounded_answer("test", sample_bundle)

    assert exc_info.value.provider_status_code == 500


@pytest.mark.asyncio
async def test_timeout_raises_gemini_timeout_error(
    sample_bundle: RetrievedEvidenceBundle,
) -> None:
    """Timeout during generation raises GeminiTimeoutError."""
    client = MagicMock()
    client.aio.models.generate_content = AsyncMock(side_effect=TimeoutError("Request timed out"))

    adapter = GeminiGroundedGenerationAdapter(
        api_key="mock-key",
        timeout_seconds=0.01,
        client=client,
    )

    with pytest.raises(GeminiTimeoutError) as exc_info:
        await adapter.generate_grounded_answer("test", sample_bundle)

    assert exc_info.value.http_status == 504
    assert exc_info.value.code == "GEMINI_REQUEST_TIMEOUT"


# ==============================================================================
# 8. Malformed Output Handling
# ==============================================================================


@pytest.mark.asyncio
async def test_malformed_json_raises_parsing_error(
    sample_bundle: RetrievedEvidenceBundle,
) -> None:
    """Malformed non-JSON output from Gemini raises GeminiResponseParsingError."""
    client = make_mock_client("NOT VALID JSON ::: <<>>")
    adapter = GeminiGroundedGenerationAdapter(api_key="mock-key", client=client)

    with pytest.raises(GeminiResponseParsingError) as exc_info:
        await adapter.generate_grounded_answer("test", sample_bundle)

    assert exc_info.value.code == "GEMINI_RESPONSE_PARSING_ERROR"


@pytest.mark.asyncio
async def test_empty_response_text_raises_parsing_error(
    sample_bundle: RetrievedEvidenceBundle,
) -> None:
    """Empty response text from Gemini raises GeminiResponseParsingError."""
    client = make_mock_client("   ")
    adapter = GeminiGroundedGenerationAdapter(api_key="mock-key", client=client)

    with pytest.raises(GeminiResponseParsingError):
        await adapter.generate_grounded_answer("test", sample_bundle)


# ==============================================================================
# 9. GroundedQAService Integration Tests (No Live Key Required)
# ==============================================================================


@pytest.mark.asyncio
async def test_grounded_qa_service_with_gemini_adapter_happy_path(
    sample_bundle: RetrievedEvidenceBundle,
) -> None:
    """Full GroundedQAService integration: Gemini adapter outputs structured answer validated by pipeline."""
    model_payload = {
        "is_abstained": False,
        "answer_text": "Cloth is soaked in buffalo milk to prevent natural dye from spreading [1].",
        "propositions": [
            "Cloth is soaked in buffalo milk to prevent natural dye from spreading [1]."
        ],
        "citations": [
            {
                "citation_index": 1,
                "claim_id": "claim-mordant-1",
                "evidence_ref": "ev_alum_solution_token",
            }
        ],
    }

    client = make_mock_client(json.dumps(model_payload))
    adapter = GeminiGroundedGenerationAdapter(api_key="mock-key", client=client)
    validator = MockGroundingValidatorAdapter()

    service = GroundedQAService(
        generation_provider=adapter,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=1),
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=sample_bundle,
        query="How is buffalo milk used?",
    )

    assert answer.status == GroundedAnswerStatus.FULLY_GROUNDED
    assert answer.validation_report.is_grounded is True
    assert answer.validation_report.verdict == ValidationVerdict.PASSED
    assert len(answer.citations) == 1
    assert answer.citations[0].claim_id == "claim-mordant-1"
    assert answer.citations[0].evidence_ref == "ev_alum_solution_token"


@pytest.mark.asyncio
async def test_grounded_qa_service_with_gemini_provider_error_abstains_without_crashing(
    sample_bundle: RetrievedEvidenceBundle,
) -> None:
    """Verify provider failures are categorized as GENERATION_VALIDATION_FAILURE and NOT as insufficient evidence."""
    client = MagicMock()
    mock_err = Exception("Gemini service 503 unavailable")
    mock_err.code = 503  # type: ignore[attr-defined]
    mock_err.message = "Service unavailable"  # type: ignore[attr-defined]
    client.aio.models.generate_content = AsyncMock(side_effect=mock_err)

    adapter = GeminiGroundedGenerationAdapter(api_key="mock-key", client=client)
    validator = MockGroundingValidatorAdapter()

    service = GroundedQAService(
        generation_provider=adapter,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=2),
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=sample_bundle,
        query="What mordant is used?",
    )

    # API does NOT crash: returns ABSTAINED with GENERATION_VALIDATION_FAILURE
    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.abstention is not None
    assert (
        answer.abstention.category.value == AbstentionCategory.GENERATION_VALIDATION_FAILURE.value
    )
    assert "Gemini API provider failure" in answer.abstention.reason
    assert "temporary provider error" in answer.answer_text
    assert "no verified, artisan-approved evidence" not in answer.answer_text


@pytest.mark.asyncio
async def test_grounded_qa_service_with_gemini_fabricated_citation_fails_closed(
    sample_bundle: RetrievedEvidenceBundle,
) -> None:
    """If Gemini returns a fabricated claim ID, GroundedQAService catches it and fails closed."""
    model_payload = {
        "is_abstained": False,
        "answer_text": "Chemical bleach makes the cloth shine [1].",
        "propositions": ["Chemical bleach makes the cloth shine [1]."],
        "citations": [
            {
                "citation_index": 1,
                "claim_id": "claim-FABRICATED-999",  # Not in sample_bundle!
                "evidence_ref": "ev_fabricated_token",
            }
        ],
    }

    client = make_mock_client(json.dumps(model_payload))
    adapter = GeminiGroundedGenerationAdapter(api_key="mock-key", client=client)
    validator = MockGroundingValidatorAdapter()

    service = GroundedQAService(
        generation_provider=adapter,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=1),
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=sample_bundle,
        query="Does bleach make cloth shine?",
    )

    # Must fail closed as ABSTAINED
    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.validation_report.is_grounded is False
    assert len(answer.validation_report.diagnostics) >= 1
    assert "fabricated/out-of-bundle" in answer.validation_report.diagnostics[0]


# ==============================================================================
# 10. Regression Tests for Grounded QA Abstention Bug
# ==============================================================================


def test_extract_claim_text_supports_all_schema_variants() -> None:
    """extract_claim_text must support text, claim_text, assertion, snapshots, and bilingual claims."""
    # 1. User smoke test format: 'text'
    c1 = {
        "claim_id": "test-claim-001",
        "text": "The artisan uses alum as a mordant to help fix dye to cotton fabric.",
    }
    assert (
        extract_claim_text(c1)
        == "The artisan uses alum as a mordant to help fix dye to cotton fabric."
    )

    # 2. Canonical assertion
    c2 = {"id": "c-2", "assertion": "Padikaram is dissolved in water."}
    assert extract_claim_text(c2) == "Padikaram is dissolved in water."

    # 3. Bilingual domain entity (Tamil original + English normalized)
    c3 = {
        "claim_id": "c-3",
        "assertion_original": "தேன் மெழுகு",
        "assertion_normalized_en": "Beeswax",
    }
    en_text = extract_claim_text(c3, target_language="eng")
    assert "Beeswax" in en_text
    assert "தேன் மெழுகு" in en_text

    tam_text = extract_claim_text(c3, target_language="tam")
    assert "தேன் மெழுகு" in tam_text

    # 4. Fallback to claim_text and snapshot
    c4 = {"id": "c-4", "claim_text": "Drying under shade."}
    assert extract_claim_text(c4) == "Drying under shade."

    c5 = {"id": "c-5", "assertion_snapshot": "Snapshot claim."}
    assert extract_claim_text(c5) == "Snapshot claim."

    # 5. Empty claim returns default
    assert extract_claim_text({}) == "Verified craft technique."


def test_format_evidence_bundle_prompt_preserves_supplied_text_claim() -> None:
    """Verify format_evidence_bundle_prompt extracts claim text when passed under 'text' key."""
    bundle = RetrievedEvidenceBundle(
        bundle_id="smoke-test-bundle",
        query="Answer in English using only the supplied evidence. What is alum used for?",
        craft_scope="kalamkari",
        claims=[
            {
                "claim_id": "test-claim-001",
                "text": "The artisan uses alum as a mordant to help fix dye to cotton fabric.",
            }
        ],
        evidence_anchors=[
            {
                "claim_id": "test-claim-001",
                "evidence_ref": "test-evidence-001",
            }
        ],
    )

    prompt = format_evidence_bundle_prompt(
        prompt="Answer in English using only the supplied evidence. What is alum used for?",
        evidence_bundle=bundle,
        target_language="eng",
    )

    # CRITICAL: The prompt MUST contain the actual claim text and NOT the fallback placeholder
    assert "The artisan uses alum as a mordant to help fix dye to cotton fabric." in prompt
    assert "Verified craft technique." not in prompt
    assert "[test-claim-001]" in prompt
    assert "test-evidence-001" in prompt


@pytest.mark.asyncio
async def test_regression_supported_question_grounded_in_supplied_claim() -> None:
    """Reproduction and fix verification for the user smoke test:

    Supplied claim with 'text' and anchor with 'evidence_ref' answers 'What is alum used for?'.
    Gemini produces grounded answer with valid citations, returning is_abstained=False.
    """
    smoke_bundle = RetrievedEvidenceBundle(
        bundle_id="smoke-test-bundle",
        query="Answer in English using only the supplied evidence. What is alum used for?",
        craft_scope="kalamkari",
        claims=[
            {
                "claim_id": "test-claim-001",
                "text": "The artisan uses alum as a mordant to help fix dye to cotton fabric.",
                "status": "ARTISAN_APPROVED",
            }
        ],
        evidence_anchors=[
            {
                "anchor_id": "anc-001",
                "claim_id": "test-claim-001",
                "evidence_ref": "test-evidence-001",
                "media_type": "VIDEO",
            }
        ],
        usage_rights=[
            {
                "claim_id": "test-claim-001",
                "allows_ai_processing": True,
            }
        ],
    )

    model_payload = {
        "is_abstained": False,
        "abstention_category": None,
        "abstention_reason": None,
        "answer_text": "The artisan uses alum as a mordant to help fix dye to cotton fabric [1].",
        "propositions": [
            "The artisan uses alum as a mordant to help fix dye to cotton fabric [1]."
        ],
        "citations": [
            {
                "citation_index": 1,
                "claim_id": "test-claim-001",
                "evidence_ref": "test-evidence-001",
            }
        ],
        "variation_summary": None,
    }

    client = make_mock_client(json.dumps(model_payload))
    adapter = GeminiGroundedGenerationAdapter(api_key="mock-key", client=client)

    # 1. Verify adapter directly produces grounded draft with exact user smoke bundle
    draft = await adapter.generate_grounded_answer(
        prompt="Answer in English using only the supplied evidence. What is alum used for?",
        evidence_bundle=smoke_bundle,
    )

    assert draft.is_abstained is False
    assert "alum as a mordant" in draft.answer_text
    assert len(draft.citations) == 1
    assert draft.citations[0].claim_id == "test-claim-001"
    assert draft.citations[0].evidence_ref == "test-evidence-001"

    # 2. Verify end-to-end integration through GroundedQAService with canonical ev_ anchor
    canonical_bundle = RetrievedEvidenceBundle(
        bundle_id="smoke-test-bundle",
        query="Answer in English using only the supplied evidence. What is alum used for?",
        craft_scope="kalamkari",
        claims=[
            {
                "claim_id": "test-claim-001",
                "text": "The artisan uses alum as a mordant to help fix dye to cotton fabric.",
                "status": "ARTISAN_APPROVED",
            }
        ],
        evidence_anchors=[
            {
                "anchor_id": "anc-001",
                "claim_id": "test-claim-001",
                "evidence_ref": "ev_test-evidence-001",
                "media_type": "VIDEO",
            }
        ],
        usage_rights=[
            {
                "claim_id": "test-claim-001",
                "allows_ai_processing": True,
            }
        ],
    )

    qa_payload = {
        "is_abstained": False,
        "abstention_category": None,
        "abstention_reason": None,
        "answer_text": "The artisan uses alum as a mordant to help fix dye to cotton fabric [1].",
        "propositions": [
            "The artisan uses alum as a mordant to help fix dye to cotton fabric [1]."
        ],
        "citations": [
            {
                "citation_index": 1,
                "claim_id": "test-claim-001",
                "evidence_ref": "ev_test-evidence-001",
            }
        ],
        "variation_summary": None,
    }

    qa_client = make_mock_client(json.dumps(qa_payload))
    qa_adapter = GeminiGroundedGenerationAdapter(api_key="mock-key", client=qa_client)

    validator = MockGroundingValidatorAdapter()
    service = GroundedQAService(
        generation_provider=qa_adapter,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=1),
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=canonical_bundle,
        query="Answer in English using only the supplied evidence. What is alum used for?",
    )

    assert answer.status == GroundedAnswerStatus.FULLY_GROUNDED
    assert answer.validation_report.is_grounded is True
    assert len(answer.citations) == 1
    assert answer.citations[0].claim_id == "test-claim-001"
    assert answer.citations[0].evidence_ref == "ev_test-evidence-001"
    assert len(answer.propositions) == 1
    assert answer.propositions[0].entailment_status.value == "ENTAILED"


@pytest.mark.asyncio
async def test_regression_genuine_missing_evidence_causes_abstention() -> None:
    """When evidence bundle does not answer the inquiry, model abstains and QA service honors it."""
    bundle = RetrievedEvidenceBundle(
        bundle_id="smoke-test-bundle",
        query="What temperature is used for baking terracotta pots?",
        craft_scope="kalamkari",
        claims=[
            {
                "claim_id": "test-claim-001",
                "text": "The artisan uses alum as a mordant to help fix dye to cotton fabric.",
                "status": "ARTISAN_APPROVED",
            }
        ],
        evidence_anchors=[
            {
                "claim_id": "test-claim-001",
                "evidence_ref": "test-evidence-001",
            }
        ],
        usage_rights=[{"claim_id": "test-claim-001", "allows_ai_processing": True}],
    )

    # Model observes that alum claims do not answer terracotta temperature
    model_payload = {
        "is_abstained": True,
        "abstention_category": "INSUFFICIENT_EVIDENCE",
        "abstention_reason": "The archives contain no evidence regarding terracotta baking temperatures.",
        "answer_text": "The archive contains no verified artisan evidence regarding terracotta baking temperatures.",
        "propositions": [],
        "citations": [],
    }

    client = make_mock_client(json.dumps(model_payload))
    adapter = GeminiGroundedGenerationAdapter(api_key="mock-key", client=client)
    validator = MockGroundingValidatorAdapter()

    service = GroundedQAService(
        generation_provider=adapter,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=1),
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=bundle,
        query="What temperature is used for baking terracotta pots?",
    )

    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.abstention is not None
    assert answer.abstention.category.value == AbstentionCategory.INSUFFICIENT_EVIDENCE.value
    assert "terracotta" in answer.abstention.reason


@pytest.mark.asyncio
async def test_regression_unknown_evidence_reference_never_accepted_as_valid() -> None:
    """Unknown / out-of-bundle evidence reference must fail closed and never be accepted."""
    bundle = RetrievedEvidenceBundle(
        bundle_id="smoke-test-bundle",
        query="What is alum used for?",
        craft_scope="kalamkari",
        claims=[
            {
                "claim_id": "test-claim-001",
                "text": "The artisan uses alum as a mordant to help fix dye to cotton fabric.",
                "status": "ARTISAN_APPROVED",
            }
        ],
        evidence_anchors=[
            {
                "claim_id": "test-claim-001",
                "evidence_ref": "test-evidence-001",  # Legitimate anchor
            }
        ],
        usage_rights=[{"claim_id": "test-claim-001", "allows_ai_processing": True}],
    )

    # Model hallucinates an unauthorized evidence ref
    model_payload = {
        "is_abstained": False,
        "answer_text": "Alum fixes dye to cotton fabric [1].",
        "propositions": ["Alum fixes dye to cotton fabric [1]."],
        "citations": [
            {
                "citation_index": 1,
                "claim_id": "test-claim-001",
                "evidence_ref": "unauthorized-fake-token-999",  # Hallucinated ref!
            }
        ],
    }

    client = make_mock_client(json.dumps(model_payload))
    adapter = GeminiGroundedGenerationAdapter(api_key="mock-key", client=client)
    validator = MockGroundingValidatorAdapter()

    service = GroundedQAService(
        generation_provider=adapter,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=1),
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=bundle,
        query="What is alum used for?",
    )

    # Fails closed
    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.validation_report.is_grounded is False
    assert any("unauthorized-fake-token-999" in d for d in answer.validation_report.diagnostics)


@pytest.mark.asyncio
async def test_regression_invalid_prefix_evidence_reference_fails_closed() -> None:
    """If evidence_ref lacks authorized prefix ('ev_' or 'ev-'), AnswerCitation schema fails closed."""
    bundle = RetrievedEvidenceBundle(
        bundle_id="smoke-test-bundle",
        query="What is alum used for?",
        craft_scope="kalamkari",
        claims=[
            {
                "claim_id": "test-claim-001",
                "text": "The artisan uses alum as a mordant to help fix dye to cotton fabric.",
                "status": "ARTISAN_APPROVED",
            }
        ],
        evidence_anchors=[
            {
                "claim_id": "test-claim-001",
                "evidence_ref": "test-evidence-001",  # Lacks ev_/ev- prefix
            }
        ],
        usage_rights=[{"claim_id": "test-claim-001", "allows_ai_processing": True}],
    )

    model_payload = {
        "is_abstained": False,
        "answer_text": "Alum fixes dye to cotton fabric [1].",
        "propositions": ["Alum fixes dye to cotton fabric [1]."],
        "citations": [
            {
                "citation_index": 1,
                "claim_id": "test-claim-001",
                "evidence_ref": "test-evidence-001",
            }
        ],
    }

    client = make_mock_client(json.dumps(model_payload))
    adapter = GeminiGroundedGenerationAdapter(api_key="mock-key", client=client)
    validator = MockGroundingValidatorAdapter()

    service = GroundedQAService(
        generation_provider=adapter,
        validation_provider=validator,
        default_config=GroundedGenerationConfig(max_regeneration_attempts=1),
    )

    answer = await service.synthesize_and_validate(
        evidence_bundle=bundle,
        query="What is alum used for?",
    )

    # Citation fails schema validation due to invalid prefix, failing closed as ABSTAINED
    assert answer.status == GroundedAnswerStatus.ABSTAINED
    assert answer.validation_report.is_grounded is False
    assert any("authorized opaque prefix" in d for d in answer.validation_report.diagnostics)
