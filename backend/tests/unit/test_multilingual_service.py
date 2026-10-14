"""Unit tests for Stage 23: Multilingual Engine & Vernacular Glossary Primary Store.

Validates:
1. Translation preserving original source text and verifying registered craft terms.
2. Transliteration remaining strictly distinct from translation.
3. Deterministic mock adapter integration.
4. Unsupported language pairs, empty inputs, and provider failures.
5. Authoritative glossary lookup, exact match, alias resolution.
6. Unapproved machine-generated suggestions remaining non-authoritative (PROVISIONAL).
7. Conflicting regional terms and ambiguous meanings preserved without collapsing into consensus.
8. Versioning, correction, and supersession with immutable change history.
9. Duplicate submissions and idempotency.
10. Concurrent glossary updates with optimistic version conflict rejection (TermConcurrencyError).
11. Cultural usage restrictions and role-gated access.
12. Unicode NFC normalization and Grantha character preservation.
13. Propositional translation fidelity evaluation (detecting modality shifts, quantity drift, negation reversal, condition elimination, and terminology corruption).
14. Canonical Sikalnayakanpet Kalamkari seed terms validation.
15. Dual-script presentation formatting (DUAL_SCRIPT, NATIVE_ONLY, TRANSLITERATED_ONLY).
16. Tanglish and code-mixed query token analysis preserving raw query verbatim.
"""

from pathlib import Path

import pytest

from app.adapters.interfaces import TransliterationScheme
from app.adapters.translation import MockTranslationAdapter
from app.adapters.transliteration import MockTransliterationAdapter
from app.domain.base import generate_uuid7
from app.domain.identity import SecurityContext, UserRole
from app.domain.multilingual import (
    DisplayPolicy,
    FidelityViolationType,
    RegionalVariation,
    TermApprovalAuthority,
    TermCategory,
    TermConcurrencyError,
    TermCulturalRestrictionError,
    TerminologyPreservationError,
    TermStatus,
    TranslationFidelityStatus,
    UnsupportedLanguageError,
    VernacularTerm,
)
from app.services.terms_service import (
    CANONICAL_KALAMKARI_SEEDS,
    MultilingualService,
    PropositionalFidelityValidator,
    VernacularGlossaryPrimaryStore,
)


@pytest.fixture
def temp_glossary_store(tmp_path: Path) -> VernacularGlossaryPrimaryStore:
    """Fixture providing an isolated file-backed VernacularGlossaryPrimaryStore."""
    store_file = tmp_path / "test_craft_glossary.json"
    return VernacularGlossaryPrimaryStore(data_path=store_file)


@pytest.fixture
def multilingual_service(
    temp_glossary_store: VernacularGlossaryPrimaryStore,
) -> MultilingualService:
    """Fixture providing MultilingualService wired with mock adapters and temp glossary store."""
    trans_adapter = MockTranslationAdapter()
    translit_adapter = MockTransliterationAdapter()
    return MultilingualService(
        translation_provider=trans_adapter,
        transliteration_provider=translit_adapter,
        glossary_store=temp_glossary_store,
    )


# ==============================================================================
# 1. Canonical Sikalnayakanpet Kalamkari Seeds & Initial Store State
# ==============================================================================


@pytest.mark.asyncio
async def test_canonical_kalamkari_seed_terms_loaded(
    temp_glossary_store: VernacularGlossaryPrimaryStore,
) -> None:
    """Verify that the primary store boots with all baseline Kalamkari terms honestly marked PROVISIONAL."""
    terms = await temp_glossary_store.list_terms()
    assert len(terms) >= len(CANONICAL_KALAMKARI_SEEDS)

    kalam = await temp_glossary_store.get_by_original("கலம்")
    assert kalam is not None
    assert kalam.transliteration_iso15919 == "kalam"
    assert kalam.category == TermCategory.TOOL
    assert kalam.status == TermStatus.PROVISIONAL
    assert kalam.authority == TermApprovalAuthority.PROVISIONAL_SUGGESTION
    assert len(kalam.change_history) == 1
    assert kalam.change_history[0].action == "SEEDED_PROVISIONAL"

    kasim = await temp_glossary_store.get_by_original("காசிம்")
    assert kasim is not None
    assert kasim.transliteration_learner == "kasim"
    assert kasim.category == TermCategory.MATERIAL
    assert kasim.status == TermStatus.PROVISIONAL
    assert kasim.authority == TermApprovalAuthority.PROVISIONAL_SUGGESTION


# ==============================================================================
# 2. Terminology Authority & Machine Suggestion Quarantine
# ==============================================================================


@pytest.mark.asyncio
async def test_machine_generated_term_cannot_be_approved(
    temp_glossary_store: VernacularGlossaryPrimaryStore,
) -> None:
    """Verify machine-generated suggestions are strictly quarantined as PROVISIONAL."""
    term = VernacularTerm(
        term_original="இயந்திர சொல்",
        language_code="tam",
        gloss_english="Machine suggestion",
        status=TermStatus.APPROVED,  # Malicious/buggy attempt to claim canonical status
        authority=TermApprovalAuthority.ARTISAN_APPROVED,
    )

    created = await temp_glossary_store.create_term(term, is_machine_generated=True)
    assert created.status == TermStatus.PROVISIONAL
    assert created.authority == TermApprovalAuthority.PROVISIONAL_SUGGESTION
    assert not created.is_canonical


@pytest.mark.asyncio
async def test_unapproved_suggestion_cannot_overwrite_approved_canonical_term(
    temp_glossary_store: VernacularGlossaryPrimaryStore,
) -> None:
    """Verify an existing approved term cannot be overwritten or downgraded by unapproved input."""
    kalam = await temp_glossary_store.get_by_original("கலம்")
    assert kalam is not None

    # Artisan formally approves "கலம்"
    approved_kalam = await temp_glossary_store.update_term(
        term_id=kalam.id,
        updates={
            "status": TermStatus.APPROVED,
            "authority": TermApprovalAuthority.ARTISAN_APPROVED,
            "gloss_english": "Bamboo drawing instrument with compressed wool reservoir",
        },
        actor_user_id=generate_uuid7(),
        expected_version=kalam.version,
        actor_role=UserRole.ARTISAN,
    )
    assert approved_kalam.status == TermStatus.APPROVED

    unapproved_suggestion = VernacularTerm(
        term_original="கலம்",
        language_code="tam",
        gloss_english="Generic writing pen",
        status=TermStatus.PROVISIONAL,
        authority=TermApprovalAuthority.PROVISIONAL_SUGGESTION,
    )

    res = await temp_glossary_store.create_term(unapproved_suggestion, is_machine_generated=True)
    # Must preserve the original approved entry
    assert res.status == TermStatus.APPROVED
    assert "compressed wool reservoir" in (res.gloss_english or "")


# ==============================================================================
# 3. Term Resolution & Validated Aliases vs. Candidate Retrieval Aliases
# ==============================================================================


@pytest.mark.asyncio
async def test_term_resolution_via_validated_aliases(
    temp_glossary_store: VernacularGlossaryPrimaryStore,
) -> None:
    """Verify terms resolve via canonical native text and validated aliases, but NOT candidate hypotheses."""
    # Exact native match
    t1 = await temp_glossary_store.resolve_term("காசிம்")
    assert t1 is not None and t1.term_original == "காசிம்"

    # Validated alias match (e.g. 'kaasim')
    t2 = await temp_glossary_store.resolve_term("kaasim")
    assert t2 is not None and t2.term_original == "காசிம்"

    # Transliteration match ('kasim')
    t3 = await temp_glossary_store.resolve_term("kasim")
    assert t3 is not None and t3.term_original == "காசிம்"

    # Candidate retrieval alias ('gaasim') is a search hypothesis and must NOT establish entity identity
    t4 = await temp_glossary_store.resolve_term("gaasim")
    assert t4 is None


# ==============================================================================
# 4. Regional Variations Preserved Without Synthetic Consensus
# ==============================================================================


@pytest.mark.asyncio
async def test_regional_variation_preservation(
    temp_glossary_store: VernacularGlossaryPrimaryStore,
) -> None:
    """Verify regional differences are preserved alongside canonical terms without collapsing."""
    kasim = await temp_glossary_store.get_by_original("காசிம்")
    assert kasim is not None

    variation = RegionalVariation(
        region="andhra_machilipatnam",
        variation_description="Iron acetate mordant prepared using sugarcane molasses instead of palm jaggery.",
        local_term="nallamandu",
    )

    updated = await temp_glossary_store.add_regional_variation(
        term_id=kasim.id,
        variation=variation,
        actor_user_id=generate_uuid7(),
        expected_version=kasim.version,
    )

    assert len(updated.regional_variations) == 1
    assert updated.regional_variations[0].local_term == "nallamandu"
    assert updated.version == kasim.version + 1


# ==============================================================================
# 5. Versioning, Optimistic Concurrency & Deprecation
# ==============================================================================


@pytest.mark.asyncio
async def test_term_optimistic_concurrency_conflict(
    temp_glossary_store: VernacularGlossaryPrimaryStore,
) -> None:
    """Verify that update_term raises TermConcurrencyError on version mismatch."""
    karisal = await temp_glossary_store.get_by_original("கரிசல்")
    assert karisal is not None

    # Stale version supplied
    with pytest.raises(TermConcurrencyError, match="Version conflict"):
        await temp_glossary_store.update_term(
            term_id=karisal.id,
            updates={"context_description": "Updated sludge description."},
            actor_user_id=generate_uuid7(),
            expected_version=karisal.version + 5,  # Stale
            actor_role=UserRole.ARTISAN,
        )


@pytest.mark.asyncio
async def test_term_deprecation_and_supersession(
    temp_glossary_store: VernacularGlossaryPrimaryStore,
) -> None:
    """Verify deprecating a term sets SUPERSEDED status and links to replacement."""
    old_term = VernacularTerm(
        term_original="பழைய சொல்",
        language_code="tam",
        gloss_english="Old term",
        status=TermStatus.APPROVED,
    )
    saved_old = await temp_glossary_store.create_term(old_term)

    new_term = VernacularTerm(
        term_original="புதிய சொல்",
        language_code="tam",
        gloss_english="New precise term",
        status=TermStatus.APPROVED,
    )
    saved_new = await temp_glossary_store.create_term(new_term)

    superseded = await temp_glossary_store.deprecate_term(
        term_id=saved_old.id,
        superseded_by_id=saved_new.id,
        actor_user_id=generate_uuid7(),
        expected_version=saved_old.version,
        reason="Updated to more precise craft lineage term.",
        actor_role=UserRole.CURATOR,
    )

    assert superseded.status == TermStatus.SUPERSEDED
    assert superseded.superseded_by_id == saved_new.id
    assert superseded.version == saved_old.version + 1


# ==============================================================================
# 6. Unicode NFC Normalization & Grantha Preservation
# ==============================================================================


def test_unicode_nfc_and_grantha_preservation(multilingual_service: MultilingualService) -> None:
    """Verify Unicode NFC normalization and preservation of Grantha consonants (ஜ, ஷ, ஸ, ஹ)."""
    import unicodedata

    decomposed = unicodedata.normalize("NFD", "காஸீம்")
    normalized = multilingual_service.normalize_text(decomposed)

    assert "ஸ" in normalized  # Grantha preserved
    assert normalized == "காஸீம்"  # Canonical NFC compose

    # Technical craft loanword terms with Grantha
    jaggery = multilingual_service.normalize_text("ஜாகிரி")
    assert "ஜ" in jaggery

    harithali = multilingual_service.normalize_text("ஹரிதாளி")
    assert "ஹ" in harithali


# ==============================================================================
# 7. Non-Destructive Translation & Terminology Preservation
# ==============================================================================


@pytest.mark.asyncio
async def test_translation_preserves_registered_vernacular_terms(
    multilingual_service: MultilingualService,
) -> None:
    """Verify that registered craft terms (e.g. கலம்) are preserved verbatim in translation."""
    source_text = "கைவினைஞர் கலம் கொண்டு பருத்தி துணியில் வரைகிறார்."
    result = await multilingual_service.translate_text(
        text=source_text,
        source_lang="tam",
        target_lang="eng",
    )

    # Output must retain 'kalam' / 'கலம்' without translating it into 'pen'
    assert "kalam" in result.translated_text.lower() or "கலம்" in result.translated_text
    assert result.preserved_terms_verified is True


@pytest.mark.asyncio
async def test_translation_fails_when_registered_term_is_translated_away(
    multilingual_service: MultilingualService,
) -> None:
    """Verify TerminologyPreservationError is raised if an adapter translates away a craft term."""

    class BadTranslationAdapter:
        async def translate(self, text: str, source_lang: str, target_lang: str) -> str:
            # Erroneously translates 'கலம்' to 'bamboo pen'
            return "The artisan draws with a bamboo pen on cloth."

    bad_service = MultilingualService(
        translation_provider=BadTranslationAdapter(),
        transliteration_provider=MockTransliterationAdapter(),
        glossary_store=multilingual_service.glossary_store,
    )

    with pytest.raises(TerminologyPreservationError, match="translated away or corrupted"):
        await bad_service.translate_text(
            text="கைவினைஞர் கலம் பயன்படுத்துகிறார்.",
            source_lang="tam",
            target_lang="eng",
        )


@pytest.mark.asyncio
async def test_translation_empty_and_identity_shortcuts(
    multilingual_service: MultilingualService,
) -> None:
    """Verify empty text and identical source/target languages return safely."""
    empty_res = await multilingual_service.translate_text("", "tam", "eng")
    assert empty_res.translated_text == ""

    same_lang_res = await multilingual_service.translate_text("மரபு கைவினை", "tam", "tam")
    assert same_lang_res.translated_text == "மரபு கைவினை"


@pytest.mark.asyncio
async def test_unsupported_language_pair_rejected(
    multilingual_service: MultilingualService,
) -> None:
    """Verify unsupported languages raise UnsupportedLanguageError."""
    with pytest.raises(UnsupportedLanguageError, match="Unsupported language pair"):
        await multilingual_service.translate_text("Text", "fra", "deu")


# ==============================================================================
# 8. Transliteration Strictly Decoupled from Translation
# ==============================================================================


@pytest.mark.asyncio
async def test_transliteration_distinct_from_translation(
    multilingual_service: MultilingualService,
) -> None:
    """Verify transliteration maps script representation without semantic translation."""
    iso_res = await multilingual_service.transliterate_text(
        text="கலம்",
        source_script="Taml",
        target_scheme=TransliterationScheme.ISO_15919,
    )
    assert iso_res.transliterated_text == "kalam"
    assert iso_res.scheme == TransliterationScheme.ISO_15919

    learner_res = await multilingual_service.transliterate_text(
        text="சாயங்கள்",
        source_script="Taml",
        target_scheme=TransliterationScheme.LEARNER_PHONETIC,
    )
    assert learner_res.transliterated_text == "sayangal"
    # Must NOT return English meaning "Natural Dyes"
    assert learner_res.transliterated_text != "Natural Dyes"


# ==============================================================================
# 9. Propositional Translation Fidelity Evaluation
# ==============================================================================


def test_propositional_fidelity_detects_modality_shift() -> None:
    """Verify detection of modality shift (optional 'may' converted to mandatory 'must')."""
    validator = PropositionalFidelityValidator()
    # Source expresses optionality; target asserts strict requirement
    source = "சில நேரங்களில் பனை வெல்லம் சேர்க்கலாம்."
    target = "Palm jaggery must be added without exception."

    report = validator.validate_fidelity(source, target)
    assert report.status == TranslationFidelityStatus.VIOLATION
    assert FidelityViolationType.MODALITY_SHIFT in report.violations


def test_propositional_fidelity_detects_negation_reversal() -> None:
    """Verify detection of negation reversal (prohibition converted to affirmative)."""
    validator = PropositionalFidelityValidator()
    source = "துணியை வெயிலில் காயவைக்கக் கூடாது."
    target = "The cloth should be dried directly in the sun."

    report = validator.validate_fidelity(source, target)
    assert report.status == TranslationFidelityStatus.VIOLATION
    assert FidelityViolationType.NEGATION_REVERSAL in report.violations


def test_propositional_fidelity_detects_quantity_drift() -> None:
    """Verify detection of quantity precision drift ('approx' converted to 'exactly')."""
    validator = PropositionalFidelityValidator()
    source = "சுமார் 21 நாட்கள் ஊறவைக்கப்படும்."
    target = "It is fermented for exactly 21 days."

    report = validator.validate_fidelity(source, target)
    assert report.status == TranslationFidelityStatus.VIOLATION
    assert FidelityViolationType.QUANTITY_DRIFT in report.violations


def test_propositional_fidelity_detects_condition_elimination() -> None:
    """Verify detection of dropped environmental conditions (monsoon)."""
    validator = PropositionalFidelityValidator()
    source = "மழைக்காலத்தில் இது மாறுபடும்."
    target = "This formulation is standard throughout the entire year."

    report = validator.validate_fidelity(source, target)
    assert report.status == TranslationFidelityStatus.VIOLATION
    assert FidelityViolationType.CONDITION_ELIMINATION in report.violations


def test_propositional_fidelity_detects_terminology_corruption() -> None:
    """Verify detection when a registered craft term is translated into generic English."""
    validator = PropositionalFidelityValidator()
    source = "கலம் கொண்டு எழுத வேண்டும்."
    target = "One must write with a bamboo pen."

    report = validator.validate_fidelity(source, target, preserved_terms=["கலம்"])
    assert report.status == TranslationFidelityStatus.VIOLATION
    assert FidelityViolationType.TERMINOLOGY_CORRUPTION in report.violations
    assert "கலம்" in report.missing_terms


# ==============================================================================
# 10. Presentation Formatting & Tanglish Query Processing
# ==============================================================================


@pytest.mark.asyncio
async def test_dual_script_display_rendering(
    multilingual_service: MultilingualService,
) -> None:
    """Verify dual-script, native-only, and transliterated-only presentation formatting."""
    # DUAL_SCRIPT
    dual = await multilingual_service.render_dual_script_display(
        "காசிம்", display_policy=DisplayPolicy.DUAL_SCRIPT
    )
    assert "Kasim / காசிம்" in dual

    # NATIVE_ONLY
    native = await multilingual_service.render_dual_script_display(
        "காசிம்", display_policy=DisplayPolicy.NATIVE_ONLY
    )
    assert native == "காசிம்"

    # TRANSLITERATED_ONLY
    translit = await multilingual_service.render_dual_script_display(
        "காசிம்", display_policy=DisplayPolicy.TRANSLITERATED_ONLY
    )
    assert translit == "kasim"


@pytest.mark.asyncio
async def test_tanglish_query_processing_preserves_raw_query(
    multilingual_service: MultilingualService,
) -> None:
    """Verify Tanglish query analysis maps known craft terms while preserving raw query verbatim."""
    raw_query = "indha kalam epdi seiyuranga?"
    res = await multilingual_service.process_tanglish_query(raw_query)

    assert res["raw_query"] == raw_query  # Verbatim preservation invariant
    assert res["language_tag"]["code_mix_mode"] == "TRANSLITERATED"
    mapped = res["mapped_vernacular_terms"]
    assert any(m["raw_token"] == "kalam" and m["canonical_term"] == "கலம்" for m in mapped)


# ==============================================================================
# 11. Cultural Restrictions Gating
# ==============================================================================


@pytest.mark.asyncio
async def test_cultural_restrictions_block_unauthorized_access(
    temp_glossary_store: VernacularGlossaryPrimaryStore,
) -> None:
    """Verify culturally restricted terms reject unauthorized access fail-closed."""
    sacred_term = VernacularTerm(
        term_original="ரகசிய முறை",
        language_code="tam",
        gloss_english="Sacred temple dye technique",
        cultural_restrictions=["SACRED_RITUAL", "COMMUNITY_ONLY"],
        status=TermStatus.APPROVED,
    )
    saved = await temp_glossary_store.create_term(sacred_term)

    # Public learner context
    learner_context = SecurityContext(
        user_id=generate_uuid7(),
        email="learner@example.com",
        username="learner_one",
        role=UserRole.LEARNER,
    )

    with pytest.raises(TermCulturalRestrictionError, match="cultural restrictions"):
        await temp_glossary_store.get_term(saved.id, security_context=learner_context)

    # Unauthenticated context (security_context=None) must FAIL CLOSED
    with pytest.raises(
        TermCulturalRestrictionError, match="requires an authorized security context"
    ):
        await temp_glossary_store.get_term(saved.id, security_context=None)

    # Admin context has zero craft epistemic authority over sacred terms
    admin_context = SecurityContext(
        user_id=generate_uuid7(),
        email="admin@example.com",
        username="admin_one",
        role=UserRole.ADMIN,
    )
    with pytest.raises(
        TermCulturalRestrictionError,
        match="Platform administrators possess zero craft epistemic authority",
    ):
        await temp_glossary_store.get_term(saved.id, security_context=admin_context)

    # Artisan context
    artisan_context = SecurityContext(
        user_id=generate_uuid7(),
        email="artisan@example.com",
        username="artisan_one",
        role=UserRole.ARTISAN,
    )
    term = await temp_glossary_store.get_term(saved.id, security_context=artisan_context)
    assert term is not None
    assert term.term_original == "ரகசிய முறை"


# ==============================================================================
# 12. Process Restart Durability & Atomic Flush
# ==============================================================================


@pytest.mark.asyncio
async def test_process_restart_persistence_and_atomic_durability(tmp_path: Path) -> None:
    """Verify terms written to VernacularGlossaryPrimaryStore survive process restarts."""
    glossary_file = tmp_path / "persistent_glossary.json"

    # Process 1: Initialize store and approve a term
    store1 = VernacularGlossaryPrimaryStore(data_path=glossary_file)
    kalam = await store1.get_by_original("கலம்")
    assert kalam is not None

    artisan_id = generate_uuid7()
    await store1.update_term(
        term_id=kalam.id,
        updates={
            "status": TermStatus.APPROVED,
            "authority": TermApprovalAuthority.ARTISAN_APPROVED,
            "gloss_english": "Durable bamboo drawing instrument with compressed wool reservoir",
        },
        actor_user_id=artisan_id,
        expected_version=kalam.version,
        actor_role=UserRole.ARTISAN,
    )

    # Verify JSON file exists and is valid UTF-8
    assert glossary_file.exists()
    content = glossary_file.read_text(encoding="utf-8")
    assert "Durable bamboo drawing instrument" in content

    # Process 2: Fresh instance (simulating application restart)
    store2 = VernacularGlossaryPrimaryStore(data_path=glossary_file)
    reloaded_kalam = await store2.get_by_original("கலம்")
    assert reloaded_kalam is not None
    assert reloaded_kalam.status == TermStatus.APPROVED
    assert reloaded_kalam.authority == TermApprovalAuthority.ARTISAN_APPROVED
    assert (
        reloaded_kalam.gloss_english
        == "Durable bamboo drawing instrument with compressed wool reservoir"
    )
    assert reloaded_kalam.version == 2
    assert len(reloaded_kalam.change_history) >= 2
    assert reloaded_kalam.change_history[-1].action == "UPDATED"


@pytest.mark.asyncio
async def test_multi_instance_concurrency_and_staleness_detection(tmp_path: Path) -> None:
    """Verify separate store instances sharing a file detect external updates and enforce optimistic concurrency."""
    glossary_file = tmp_path / "shared_glossary.json"

    # Both instances initialized simultaneously from the same backing file
    store1 = VernacularGlossaryPrimaryStore(data_path=glossary_file)
    store2 = VernacularGlossaryPrimaryStore(data_path=glossary_file)

    kalam1 = await store1.get_by_original("கலம்")
    assert kalam1 is not None
    assert kalam1.version == 1

    # Instance 1 updates "கலம்" to version 2
    artisan_id = generate_uuid7()
    updated_kalam1 = await store1.update_term(
        term_id=kalam1.id,
        updates={
            "status": TermStatus.APPROVED,
            "authority": TermApprovalAuthority.ARTISAN_APPROVED,
            "gloss_english": "Instance 1 approved kalam description",
        },
        actor_user_id=artisan_id,
        expected_version=1,
        actor_role=UserRole.ARTISAN,
    )
    assert updated_kalam1.version == 2

    # Instance 2 attempts to update using stale version 1 (which it saw at boot time)
    # Instance 2 must reload from disk, see version 2, and reject the stale update with TermConcurrencyError
    with pytest.raises(TermConcurrencyError, match="Version conflict for term 'கலம்'"):
        await store2.update_term(
            term_id=kalam1.id,
            updates={
                "gloss_english": "Instance 2 conflicting stale update",
            },
            actor_user_id=generate_uuid7(),
            expected_version=1,  # Stale!
            actor_role=UserRole.ARTISAN,
        )

    # Instance 2 now updates with the correct version 2 -> succeeds to version 3
    updated_kalam2 = await store2.update_term(
        term_id=kalam1.id,
        updates={
            "gloss_english": "Instance 2 synchronized update",
        },
        actor_user_id=generate_uuid7(),
        expected_version=2,
        actor_role=UserRole.ARTISAN,
    )
    assert updated_kalam2.version == 3

    # Instance 1 now reads and sees version 3
    fresh_kalam1 = await store1.get_term(kalam1.id)
    assert fresh_kalam1 is not None
    assert fresh_kalam1.version == 3
    assert fresh_kalam1.gloss_english == "Instance 2 synchronized update"
