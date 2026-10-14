"""Multilingual Engine & Vernacular Glossary Primary Store Service (Stage 23).

Enforces:
1. Primary Authority of the Vernacular Glossary:
   - Canonical Tamil craft terms (native script, transliterations, functional glosses).
   - Machine translation cannot overwrite or invent canonical craft terminology.
   - Preserves regional/artisan divergences without collapsing them into synthetic consensus.
   - Concurrency control via version checking and immutable change history.
2. Multilingual Engine Capabilities:
   - Unicode NFC normalization and Grantha character preservation.
   - Non-destructive translation preserving registered craft terms.
   - Decoupled transliteration (ISO 15919 vs learner-friendly) distinct from translation.
   - Propositional translation fidelity evaluation (detecting modality, negation, quantity, and condition shifts).
   - Tanglish & code-mixed query token analysis preserving raw queries verbatim.
3. Strict Stage Boundaries:
   - Zero database schema modifications and zero new migrations (22-table schema invariant preserved).
   - Persistent file-backed storage for the authoritative glossary primary store.
   - Provider-agnostic capability adapter integration (TranslationProvider, TransliterationProvider).
"""

import asyncio
import json
import logging
import os
import re
import unicodedata
import uuid
from pathlib import Path
from typing import Any, cast

from app.adapters.interfaces import (
    TranslationProvider,
    TranslationResult,
    TransliterationProvider,
    TransliterationResult,
    TransliterationScheme,
)
from app.domain.base import utc_now
from app.domain.identity import SecurityContext, UserRole
from app.domain.multilingual import (
    DisplayPolicy,
    FidelityViolationType,
    LanguageIdentityTag,
    PropositionFidelityReport,
    RegionalVariation,
    TermApprovalAuthority,
    TermAuthorityError,
    TermCategory,
    TermConcurrencyError,
    TermCulturalRestrictionError,
    TermHistoryEntry,
    TerminologyPreservationError,
    TermStatus,
    TranslationFidelityStatus,
    UnsupportedLanguageError,
    VernacularTerm,
)
from app.services.policy_service import PolicyAction, PolicyService

logger = logging.getLogger(__name__)

# Default canonical persistent glossary data path
DEFAULT_GLOSSARY_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "glossary" / "craft_glossary.json"
)

# Supported language codes
SUPPORTED_LANGUAGES = {"tam", "eng", "tel", "kan", "mal", "hin"}

# Canonical baseline candidate seed terms for Sikalnayakanpet Kalamkari.
# NOTE: Pre-loaded baseline terms are provisionally cataloged from ethnographic field research
# and remain PROVISIONAL until formally approved by authenticated master artisans during workshop workflows.
CANONICAL_KALAMKARI_SEEDS: list[dict[str, Any]] = [
    {
        "term_original": "கலம்",
        "language_code": "tam",
        "script_code": "Taml",
        "transliteration_iso15919": "kalam",
        "transliteration_learner": "kalam",
        "gloss_english": "Bamboo drawing instrument with compressed wool reservoir",
        "context_description": "Crafted from mature bamboo with animal hair/wool yarn wrapped as ink reservoir for fine freehand outlines.",
        "category": TermCategory.TOOL,
        "status": TermStatus.PROVISIONAL,
        "authority": TermApprovalAuthority.PROVISIONAL_SUGGESTION,
        "validated_aliases": ["qalam", "kalam-pen"],
        "candidate_retrieval_aliases": ["kalamm", "kaalam"],
        "cultural_restrictions": [],
    },
    {
        "term_original": "காசிம்",
        "language_code": "tam",
        "script_code": "Taml",
        "transliteration_iso15919": "kāsim",
        "transliteration_learner": "kasim",
        "gloss_english": "Fermented iron-acetate black mordant",
        "context_description": "Scrap iron, rusted horseshoe nails, palm jaggery, and water fermented in earthen pots for 21 days.",
        "category": TermCategory.MATERIAL,
        "status": TermStatus.PROVISIONAL,
        "authority": TermApprovalAuthority.PROVISIONAL_SUGGESTION,
        "validated_aliases": ["kaasim", "qasim"],
        "candidate_retrieval_aliases": ["gaasim", "kashim"],
        "cultural_restrictions": [],
    },
    {
        "term_original": "கரிசல்",
        "language_code": "tam",
        "script_code": "Taml",
        "transliteration_iso15919": "karisal",
        "transliteration_learner": "karisal",
        "gloss_english": "Black alluvial iron bath reaction sludge",
        "context_description": "Dark precipitate forming at the bottom of the iron mordant vat used for deepening solid black sections.",
        "category": TermCategory.MATERIAL,
        "status": TermStatus.PROVISIONAL,
        "authority": TermApprovalAuthority.PROVISIONAL_SUGGESTION,
        "validated_aliases": ["karisal-bath"],
        "candidate_retrieval_aliases": ["karisall"],
        "cultural_restrictions": [],
    },
    {
        "term_original": "கடுக்காய்",
        "language_code": "tam",
        "script_code": "Taml",
        "transliteration_iso15919": "kaṭukkāy",
        "transliteration_learner": "kadukkai",
        "gloss_english": "Myrobalan nut used for tannin pre-treatment",
        "context_description": "Dried Terminalia chebula fruits ground and mixed with buffalo milk to mordant unbleached cotton before drawing.",
        "category": TermCategory.MATERIAL,
        "status": TermStatus.PROVISIONAL,
        "authority": TermApprovalAuthority.PROVISIONAL_SUGGESTION,
        "validated_aliases": ["kadukkai", "kadukai"],
        "candidate_retrieval_aliases": ["kadukkay", "harda"],
        "cultural_restrictions": [],
    },
    {
        "term_original": "பொங்கல் பனை",
        "language_code": "tam",
        "script_code": "Taml",
        "transliteration_iso15919": "poṅkal panai",
        "transliteration_learner": "pongal panai",
        "gloss_english": "Traditional earthen boiling vessel used for alum dye fixing",
        "context_description": "Large unglazed terracotta cauldron placed over wood fire for developing red alizarin madder colors.",
        "category": TermCategory.TOOL,
        "status": TermStatus.PROVISIONAL,
        "authority": TermApprovalAuthority.PROVISIONAL_SUGGESTION,
        "validated_aliases": ["pongal-pot", "panai"],
        "candidate_retrieval_aliases": ["pongal_panai"],
        "cultural_restrictions": [],
    },
    {
        "term_original": "கருப்பு மை",
        "language_code": "tam",
        "script_code": "Taml",
        "transliteration_iso15919": "karuppu mai",
        "transliteration_learner": "karuppu mai",
        "gloss_english": "Fermented iron black outline dye",
        "context_description": "Active black pigment drawn directly on myrobalan-treated cloth yielding permanent chemical bond.",
        "category": TermCategory.MATERIAL,
        "status": TermStatus.PROVISIONAL,
        "authority": TermApprovalAuthority.PROVISIONAL_SUGGESTION,
        "validated_aliases": ["karuppu-mai", "black-dye"],
        "candidate_retrieval_aliases": ["karupu mai"],
        "cultural_restrictions": [],
    },
    {
        "term_original": "சூரை",
        "language_code": "tam",
        "script_code": "Taml",
        "transliteration_iso15919": "sūrai",
        "transliteration_learner": "surai",
        "gloss_english": "River-running water washing and natural riverbank bleaching",
        "context_description": "Washing treated cloth in flowing river waters of the Cauvery followed by open-sun bleaching on sandbanks.",
        "category": TermCategory.PROCESS,
        "status": TermStatus.PROVISIONAL,
        "authority": TermApprovalAuthority.PROVISIONAL_SUGGESTION,
        "validated_aliases": ["soorai"],
        "candidate_retrieval_aliases": ["shoorai"],
        "cultural_restrictions": [],
    },
    {
        "term_original": "வெள்ளை துணி",
        "language_code": "tam",
        "script_code": "Taml",
        "transliteration_iso15919": "veḷḷai tuṇi",
        "transliteration_learner": "vellai thuni",
        "gloss_english": "Unbleached woven cotton base cloth",
        "context_description": "Handloom plain-weave cotton fabric sourced raw from local weavers before desizing and buffalo milk treatment.",
        "category": TermCategory.MATERIAL,
        "status": TermStatus.PROVISIONAL,
        "authority": TermApprovalAuthority.PROVISIONAL_SUGGESTION,
        "validated_aliases": ["vellai-thuni"],
        "candidate_retrieval_aliases": ["vella thuni"],
        "cultural_restrictions": [],
    },
    {
        "term_original": "படாம் செய்தல்",
        "language_code": "tam",
        "script_code": "Taml",
        "transliteration_iso15919": "paṭām ceytal",
        "transliteration_learner": "padam seithal",
        "gloss_english": "Fabric sizing, cow dung scouring, and buffalo milk preparation",
        "context_description": "Initial multi-day preparatory treatment of raw cotton ensuring black ink does not bleed across fabric fibers.",
        "category": TermCategory.PROCESS,
        "status": TermStatus.PROVISIONAL,
        "authority": TermApprovalAuthority.PROVISIONAL_SUGGESTION,
        "validated_aliases": ["padam-seithal", "padam-seidal"],
        "candidate_retrieval_aliases": ["padam"],
        "cultural_restrictions": [],
    },
]


# ==============================================================================
# Vernacular Glossary Primary Store
# ==============================================================================


class VernacularGlossaryPrimaryStore:
    """Authoritative primary repository and persistent store for vernacular craft terminology.

    Guarantees:
    - Thread-safe, persistent storage with atomic write-rename guarantees.
    - Zero schema migration requirements (persisted in structured JSON data vault).
    - Prevents machine-generated translations from overwriting canonical artisan definitions.
    - Preserves regional/artisan divergences without collapsing into synthetic consensus.
    - Optimistic version concurrency control (`TermConcurrencyError` on conflicts).
    """

    def __init__(
        self,
        data_path: Path | None = None,
        policy_service: PolicyService | None = None,
    ) -> None:
        self.data_path = data_path or DEFAULT_GLOSSARY_PATH
        self.policy_service = policy_service
        self._lock = asyncio.Lock()
        self._terms_by_id: dict[uuid.UUID, VernacularTerm] = {}
        self._terms_by_original: dict[str, uuid.UUID] = {}
        self._last_loaded_mtime_ns: int = 0
        self._load_and_seed()

    def _reload_if_modified_sync(self) -> None:
        """Reload terms from disk if an external process updated the backing file."""
        if not self.data_path.exists():
            return
        try:
            current_mtime = self.data_path.stat().st_mtime_ns
            if current_mtime <= self._last_loaded_mtime_ns:
                return
            content = self.data_path.read_text(encoding="utf-8")
            raw_data = json.loads(content)
            self._terms_by_id.clear()
            self._terms_by_original.clear()
            for item in raw_data:
                term = VernacularTerm.model_validate(item)
                self._terms_by_id[term.id] = term
                self._terms_by_original[term.term_original] = term.id
            self._last_loaded_mtime_ns = current_mtime
            logger.info(
                "Refreshed %d terms from updated file %s", len(self._terms_by_id), self.data_path
            )
        except Exception as e:
            logger.warning("Failed to refresh glossary from %s: %s", self.data_path, e)

    def _load_and_seed(self) -> None:
        """Synchronously load existing persisted terms or initialize with provisional seeds."""
        if self.data_path.exists():
            try:
                content = self.data_path.read_text(encoding="utf-8")
                raw_data = json.loads(content)
                for item in raw_data:
                    term = VernacularTerm.model_validate(item)
                    self._terms_by_id[term.id] = term
                    self._terms_by_original[term.term_original] = term.id
                self._last_loaded_mtime_ns = self.data_path.stat().st_mtime_ns
                logger.info(
                    "Loaded %d vernacular terms from %s", len(self._terms_by_id), self.data_path
                )
                return
            except Exception as e:
                logger.warning(
                    "Failed to read existing glossary from %s (%s); reseeding.", self.data_path, e
                )

        # Seed with provisional baseline Kalamkari terms with explicit candidate provenance
        for seed in CANONICAL_KALAMKARI_SEEDS:
            seed_data = dict(seed)
            seed_data["change_history"] = [
                TermHistoryEntry(
                    version=1,
                    actor_user_id=None,
                    action="SEEDED_PROVISIONAL",
                    notes=(
                        "Baseline ethnographic craft candidate term cataloged from field research; "
                        "provisional pending formal master artisan workshop review and sign-off."
                    ),
                )
            ]
            term = VernacularTerm(**seed_data)
            self._terms_by_id[term.id] = term
            self._terms_by_original[term.term_original] = term.id

        self._flush_sync()

    def _flush_sync(self) -> None:
        """Write current terms to persistent storage atomically and durably."""
        self.data_path.parent.mkdir(parents=True, exist_ok=True)
        # Use unique temporary filename to avoid multi-process write collisions
        temp_file = self.data_path.with_suffix(f".{uuid.uuid4().hex}.tmp")
        data = [term.model_dump(mode="json") for term in self._terms_by_id.values()]
        payload = json.dumps(data, indent=2, ensure_ascii=False)
        try:
            with open(temp_file, "w", encoding="utf-8") as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            temp_file.replace(self.data_path)
            if self.data_path.exists():
                self._last_loaded_mtime_ns = self.data_path.stat().st_mtime_ns
        finally:
            if temp_file.exists():
                try:
                    temp_file.unlink()
                except OSError:
                    pass

    async def _flush(self) -> None:
        """Write current terms to storage asynchronously."""
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._flush_sync)

    async def get_term(
        self,
        term_id: uuid.UUID,
        security_context: SecurityContext | None = None,
    ) -> VernacularTerm | None:
        """Retrieve a vernacular term by UUID, verifying cultural restriction access fail-closed."""
        async with self._lock:
            self._reload_if_modified_sync()
            term = self._terms_by_id.get(term_id)
            if term is None:
                return None

            if term.cultural_restrictions:
                # 1. Fail closed if unauthenticated or missing context
                if security_context is None:
                    raise TermCulturalRestrictionError(
                        f"Term '{term.term_original}' has cultural restrictions ({term.cultural_restrictions}) "
                        "and requires an authorized security context."
                    )

                # 2. Inactive account rejection
                if not security_context.is_active:
                    raise TermCulturalRestrictionError(
                        f"User account '{security_context.username}' is inactive or suspended."
                    )

                # 3. Contextual authorization evaluation if policy service is configured
                if self.policy_service is not None:
                    decision = self.policy_service.evaluate_contextual_policy(
                        context=security_context,
                        action=PolicyAction.VIEW_CLAIM,
                    )
                    if not decision.allowed:
                        raise TermCulturalRestrictionError(
                            f"Term '{term.term_original}' cultural access denied: {decision.reason}"
                        )

                # 4. Epistemic boundaries: Admins possess zero craft authority over sacred craft secrets
                if security_context.role == UserRole.ADMIN:
                    raise TermCulturalRestrictionError(
                        "Platform administrators possess zero craft epistemic authority to access culturally restricted terms."
                    )

                # 5. Learners cannot access sacred or community-restricted rituals
                if security_context.role == UserRole.LEARNER:
                    raise TermCulturalRestrictionError(
                        f"Term '{term.term_original}' has cultural restrictions ({term.cultural_restrictions}) "
                        f"and cannot be accessed by role '{security_context.role}'."
                    )

            return term

    async def get_by_original(
        self,
        term_original: str,
        tradition_id: uuid.UUID | None = None,
    ) -> VernacularTerm | None:
        """Fetch term by exact original native text."""
        norm = unicodedata.normalize("NFC", term_original.strip())
        async with self._lock:
            self._reload_if_modified_sync()
            term_id = self._terms_by_original.get(norm)
            if not term_id:
                return None
            term = self._terms_by_id[term_id]
            if tradition_id and term.tradition_id and term.tradition_id != tradition_id:
                return None
            return term

    async def resolve_term(
        self,
        token: str,
        tradition_id: uuid.UUID | None = None,
    ) -> VernacularTerm | None:
        """Resolve a query token or string to an authoritative approved term.

        Resolution order:
        1. Exact match on canonical native script (`term_original`).
        2. Exact match on approved `validated_aliases`.
        3. Match on `transliteration_iso15919` or `transliteration_learner`.
        Note: `candidate_retrieval_aliases` are NOT resolved to canonical identity!
        """
        clean_token = unicodedata.normalize("NFC", token.strip()).lower()
        if not clean_token:
            return None

        async with self._lock:
            self._reload_if_modified_sync()
            for term in self._terms_by_id.values():
                if tradition_id and term.tradition_id and term.tradition_id != tradition_id:
                    continue

                # 1. Canonical native script
                if term.term_original.lower() == clean_token:
                    return term

                # 2. Validated aliases
                if any(alias.lower() == clean_token for alias in term.validated_aliases):
                    return term

                # 3. Transliterations
                if (
                    term.transliteration_iso15919
                    and term.transliteration_iso15919.lower() == clean_token
                ):
                    return term
                if (
                    term.transliteration_learner
                    and term.transliteration_learner.lower() == clean_token
                ):
                    return term

            return None

    async def list_terms(
        self,
        tradition_id: uuid.UUID | None = None,
        category: TermCategory | None = None,
        status: TermStatus | None = None,
    ) -> list[VernacularTerm]:
        """List glossary terms filtered by tradition, category, and approval status."""
        async with self._lock:
            self._reload_if_modified_sync()
            results: list[VernacularTerm] = []
            for term in self._terms_by_id.values():
                if tradition_id and term.tradition_id and term.tradition_id != tradition_id:
                    continue
                if category and term.category != category:
                    continue
                if status and term.status != status:
                    continue
                results.append(term)
            return sorted(results, key=lambda t: t.term_original)

    async def create_term(
        self,
        term: VernacularTerm,
        actor_user_id: uuid.UUID | None = None,
        is_machine_generated: bool = False,
    ) -> VernacularTerm:
        """Register a new vernacular craft term.

        Enforces:
        - Machine suggestions cannot be created as APPROVED canonical terms.
        - Unapproved suggestions cannot overwrite existing approved canonical terms.
        - Idempotent submission: duplicate identical submissions return the existing term.
        """
        async with self._lock:
            self._reload_if_modified_sync()
            norm_orig = term.term_original

            # 1. Machine generation authority gate
            if is_machine_generated:
                if (
                    term.status == TermStatus.APPROVED
                    or term.authority != TermApprovalAuthority.PROVISIONAL_SUGGESTION
                ):
                    # Force provisional state
                    term = term.model_copy(
                        update={
                            "status": TermStatus.PROVISIONAL,
                            "authority": TermApprovalAuthority.PROVISIONAL_SUGGESTION,
                        }
                    )

            # 2. Duplicate / authority check
            existing_id = self._terms_by_original.get(norm_orig)
            if existing_id:
                existing = self._terms_by_id[existing_id]
                # If existing is already approved, machine or provisional output cannot overwrite it
                if existing.status == TermStatus.APPROVED and term.status != TermStatus.APPROVED:
                    logger.info(
                        "Ignoring unapproved suggestion for already approved term '%s'.", norm_orig
                    )
                    return existing

                # Idempotent match
                if (
                    existing.term_original == term.term_original
                    and existing.gloss_english == term.gloss_english
                    and existing.status == term.status
                ):
                    return existing

            # 3. Append creation history
            entry = TermHistoryEntry(
                version=term.version,
                actor_user_id=actor_user_id,
                action="CREATED",
                notes=f"Term registered with status {term.status} via {term.authority}.",
            )
            term = term.model_copy(update={"change_history": [entry]})

            self._terms_by_id[term.id] = term
            self._terms_by_original[term.term_original] = term.id
            await self._flush()
            return term

    async def update_term(
        self,
        term_id: uuid.UUID,
        updates: dict[str, Any],
        actor_user_id: uuid.UUID,
        expected_version: int,
        actor_role: UserRole | str,
    ) -> VernacularTerm:
        """Update an existing term with version concurrency control and role gating."""
        async with self._lock:
            self._reload_if_modified_sync()
            existing = self._terms_by_id.get(term_id)
            if not existing:
                raise KeyError(f"Term with ID {term_id} not found.")

            # Concurrency check
            if existing.version != expected_version:
                raise TermConcurrencyError(
                    f"Version conflict for term '{existing.term_original}': "
                    f"expected {expected_version}, but found {existing.version}."
                )

            # Role authority check: only Artisan or Curator can approve or modify approved terms
            new_status = updates.get("status", existing.status)
            if (
                new_status == TermStatus.APPROVED
                or existing.status == TermStatus.APPROVED
                or updates.get("authority") == TermApprovalAuthority.ARTISAN_APPROVED
            ):
                role_str = actor_role.value if isinstance(actor_role, UserRole) else str(actor_role)
                if role_str not in ("ARTISAN", "CURATOR"):
                    raise TermAuthorityError(
                        f"Actor with role '{role_str}' lacks authority to approve or modify "
                        f"canonical term '{existing.term_original}'."
                    )

            new_version = existing.version + 1
            history_entry = TermHistoryEntry(
                version=new_version,
                actor_user_id=actor_user_id,
                action="UPDATED",
                notes=updates.get("change_note", "Term fields updated."),
            )

            updated_data = existing.model_dump()
            updates_clean = {
                k: v for k, v in updates.items() if k not in ("id", "created_at", "change_note")
            }
            updated_data.update(updates_clean)
            updated_data["version"] = new_version
            updated_data["updated_at"] = utc_now()
            updated_data["change_history"] = existing.change_history + [history_entry]

            updated_term = VernacularTerm.model_validate(updated_data)
            self._terms_by_id[updated_term.id] = updated_term
            self._terms_by_original[updated_term.term_original] = updated_term.id
            await self._flush()
            return updated_term

    async def deprecate_term(
        self,
        term_id: uuid.UUID,
        superseded_by_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        expected_version: int,
        reason: str,
        actor_role: UserRole | str,
    ) -> VernacularTerm:
        """Deprecate a term and point to its canonical successor."""
        updates = {
            "status": TermStatus.SUPERSEDED,
            "superseded_by_id": superseded_by_id,
            "change_note": f"Superseded by {superseded_by_id}: {reason}",
        }
        return await self.update_term(
            term_id=term_id,
            updates=updates,
            actor_user_id=actor_user_id,
            expected_version=expected_version,
            actor_role=actor_role,
        )

    async def add_regional_variation(
        self,
        term_id: uuid.UUID,
        variation: RegionalVariation,
        actor_user_id: uuid.UUID,
        expected_version: int,
    ) -> VernacularTerm:
        """Record regional variation without collapsing multi-artisan differences."""
        async with self._lock:
            existing = self._terms_by_id.get(term_id)
            if not existing:
                raise KeyError(f"Term with ID {term_id} not found.")

            variations = existing.regional_variations + [variation]
            updates = {
                "regional_variations": variations,
                "change_note": f"Added regional variation for region '{variation.region}'.",
            }

        return await self.update_term(
            term_id=term_id,
            updates=updates,
            actor_user_id=actor_user_id,
            expected_version=expected_version,
            actor_role="CURATOR",
        )

    async def get_all_preserved_terms(
        self,
        tradition_id: uuid.UUID | None = None,
        include_provisional: bool = True,
    ) -> list[str]:
        """Collect all canonical and registered candidate terms, transliterations, and aliases that must be protected during translation."""
        async with self._lock:
            self._reload_if_modified_sync()
            protected: set[str] = set()
            for term in self._terms_by_id.values():
                if tradition_id and term.tradition_id and term.tradition_id != tradition_id:
                    continue
                if term.status == TermStatus.APPROVED or (
                    include_provisional and term.status == TermStatus.PROVISIONAL
                ):
                    protected.add(term.term_original)
                    if term.transliteration_iso15919:
                        protected.add(term.transliteration_iso15919)
                    if term.transliteration_learner:
                        protected.add(term.transliteration_learner)
                    protected.update(term.validated_aliases)
            return sorted(protected)


# ==============================================================================
# Propositional Translation Fidelity Validator
# ==============================================================================


class PropositionalFidelityValidator:
    """Validates cross-language propositional fidelity between source and target text.

    Checks:
    1. Modality/Certainty shifts (e.g. optional "may" converted to mandatory "must").
    2. Contradiction / Negation reversal (source has negation, target omits or asserts).
    3. Quantity / Precision drift (uncertain "approx 21" -> exact "21").
    4. Condition / Scope elimination (environmental condition dropped).
    5. Terminology corruption (registered craft terms translated away).
    """

    # Heuristic markers for modality, certainty, and negation shifts
    TAMIL_OPTIONAL_MARKERS = ["சில நேரங்களில்", "கூடலாம்", "சேர்க்கலாம்", "விருப்பப்பட்டால்"]
    ENGLISH_MANDATORY_MARKERS = ["must", "always", "strictly required", "mandatory"]

    TAMIL_NEGATION_MARKERS = ["கூடாது", "இல்லை", "வேண்டாம்", "தவிர்க்க"]
    ENGLISH_AFFIRMATIVE_DRIFT = ["should be", "must be done", "is required"]

    TAMIL_APPROXIMATE_MARKERS = ["சுமார்", "தோராயமாக", "கிட்டத்தட்ட"]
    ENGLISH_EXACT_MARKERS = ["exactly", "precisely", "without exception"]

    TAMIL_CONDITION_MARKERS = ["மழைக்காலத்தில்", "வெயில் காலத்தில்", "ஈரப்பதம் இருந்தால்"]

    def validate_fidelity(
        self,
        source_text: str,
        target_text: str,
        preserved_terms: list[str] | None = None,
    ) -> PropositionFidelityReport:
        """Evaluate cross-language propositional equivalence and identify defect categories."""
        violations: list[FidelityViolationType] = []
        source_clean = unicodedata.normalize("NFC", source_text).strip()
        target_clean = unicodedata.normalize("NFC", target_text).strip()

        if not source_clean or not target_clean:
            return PropositionFidelityReport(
                source_text=source_clean,
                target_text=target_clean,
                status=TranslationFidelityStatus.UNVERIFIABLE,
                explanation="Source or target text is empty.",
            )

        # 1. Check modality shift (optional -> mandatory)
        has_tamil_optional = any(m in source_clean for m in self.TAMIL_OPTIONAL_MARKERS)
        has_english_mandatory = any(
            re.search(r"\b" + re.escape(m) + r"\b", target_clean, re.IGNORECASE)
            for m in self.ENGLISH_MANDATORY_MARKERS
        )
        if has_tamil_optional and has_english_mandatory:
            violations.append(FidelityViolationType.MODALITY_SHIFT)

        # 2. Check negation reversal
        has_tamil_negation = any(m in source_clean for m in self.TAMIL_NEGATION_MARKERS)
        has_english_negation = bool(
            re.search(r"\b(not|never|no|avoid|neither)\b", target_clean, re.IGNORECASE)
        )
        if has_tamil_negation and not has_english_negation:
            violations.append(FidelityViolationType.NEGATION_REVERSAL)

        # 3. Check quantity drift (approximate -> exact)
        has_tamil_approx = any(m in source_clean for m in self.TAMIL_APPROXIMATE_MARKERS)
        has_english_exact = any(
            re.search(r"\b" + re.escape(m) + r"\b", target_clean, re.IGNORECASE)
            for m in self.ENGLISH_EXACT_MARKERS
        )
        if has_tamil_approx and has_english_exact:
            violations.append(FidelityViolationType.QUANTITY_DRIFT)

        # 4. Check condition elimination
        for cond in self.TAMIL_CONDITION_MARKERS:
            if cond in source_clean:
                # If monsoon mentioned in source but entirely absent from English
                if cond == "மழைக்காலத்தில்" and not re.search(
                    r"\b(monsoon|rain|rainy season)\b", target_clean, re.IGNORECASE
                ):
                    violations.append(FidelityViolationType.CONDITION_ELIMINATION)

        # 5. Check terminology preservation
        missing_terms: list[str] = []
        if preserved_terms:
            for term in preserved_terms:
                if term in source_clean and term not in target_clean:
                    missing_terms.append(term)
            if missing_terms:
                violations.append(FidelityViolationType.TERMINOLOGY_CORRUPTION)

        status = (
            TranslationFidelityStatus.VIOLATION
            if violations
            else TranslationFidelityStatus.FAITHFUL
        )

        return PropositionFidelityReport(
            source_text=source_clean,
            target_text=target_clean,
            status=status,
            violations=violations,
            preserved_terms_verified=len(missing_terms) == 0,
            missing_terms=missing_terms,
            explanation="Violations detected in translation properties."
            if violations
            else "Propositional fidelity verified.",
        )


# ==============================================================================
# Multilingual Service & Engine
# ==============================================================================


class MultilingualService:
    """Primary Multilingual Engine orchestrating translation, transliteration, and glossary lookup.

    Guarantees:
    - Vernacular Tamil primacy: source text and audio transcripts remain canonical evidence.
    - Non-destructive translation: translations are derived representations; original text is preserved.
    - Decoupled transliteration: writing script mapping is distinct from semantic translation.
    - Terminology protection: registered craft terms are never translated into generic approximations.
    - Code-mixed / Tanglish query parsing: maps candidate phonetics without fabricating claims.
    """

    def __init__(
        self,
        translation_provider: TranslationProvider,
        transliteration_provider: TransliterationProvider,
        glossary_store: VernacularGlossaryPrimaryStore,
        policy_service: PolicyService | None = None,
    ) -> None:
        self.translation_provider = translation_provider
        self.transliteration_provider = transliteration_provider
        self.glossary_store = glossary_store
        self.policy_service = policy_service
        self.fidelity_validator = PropositionalFidelityValidator()

    def normalize_text(self, text: str) -> str:
        """Strictly normalize text to Unicode NFC form while preserving Grantha characters."""
        if not text:
            return ""
        # Normalization Form C preserves Tamil ligatures and Grantha letters (ஜ, ஷ, ஸ, ஹ, க்ஷ)
        return unicodedata.normalize("NFC", text.strip())

    def detect_language_and_script(self, text: str) -> LanguageIdentityTag:
        """Identify language, script, and code-mixing mode from text tokens."""
        clean = self.normalize_text(text)
        if not clean:
            return LanguageIdentityTag(
                language_code="tam",
                script_code="Taml",
                code_mix_mode="MONOLINGUAL",
            )

        tamil_chars = sum(1 for c in clean if "\u0b80" <= c <= "\u0bff")
        latin_chars = sum(1 for c in clean if "a" <= c.lower() <= "z")
        total_letters = tamil_chars + latin_chars

        # Check for Tanglish markers in Latin text
        tanglish_markers = {
            "epdi",
            "panranga",
            "seithal",
            "thuni",
            "kalam",
            "kadukkai",
            "kasim",
            "panai",
            "padam",
            "romba",
            "indha",
            "adhu",
            "enna",
        }
        tokens = [t.strip(".,;:!?()").lower() for t in clean.split()]
        has_tanglish_tokens = any(t in tanglish_markers for t in tokens)

        if total_letters == 0:
            return LanguageIdentityTag(
                language_code="tam",
                script_code="Taml",
                code_mix_mode="MONOLINGUAL",
            )

        tamil_ratio = tamil_chars / total_letters
        if tamil_ratio > 0.7:
            return LanguageIdentityTag(
                language_code="tam",
                script_code="Taml",
                code_mix_mode="MONOLINGUAL",
            )
        elif tamil_ratio > 0.2:
            return LanguageIdentityTag(
                language_code="tam",
                script_code="Taml",
                code_mix_mode="CODE_MIXED",
            )
        elif has_tanglish_tokens:
            return LanguageIdentityTag(
                language_code="tam",
                script_code="Latn",
                code_mix_mode="TRANSLITERATED",
            )
        else:
            return LanguageIdentityTag(
                language_code="eng",
                script_code="Latn",
                code_mix_mode="MONOLINGUAL",
            )

    async def translate_text(
        self,
        text: str,
        source_lang: str,
        target_lang: str,
        tradition_id: uuid.UUID | None = None,
        security_context: SecurityContext | None = None,
    ) -> TranslationResult:
        """Translate text preserving registered craft terms and propositional fidelity."""
        clean_text = self.normalize_text(text)

        # 1. Edge cases
        if not clean_text:
            return TranslationResult(
                translated_text="",
                preserved_terms_verified=True,
                missing_preserved_terms=[],
            )

        if source_lang == target_lang:
            return TranslationResult(
                translated_text=clean_text,
                preserved_terms_verified=True,
                missing_preserved_terms=[],
            )

        # 2. Supported language validation
        if source_lang not in SUPPORTED_LANGUAGES or target_lang not in SUPPORTED_LANGUAGES:
            raise UnsupportedLanguageError(
                f"Unsupported language pair: '{source_lang}' -> '{target_lang}'."
            )

        # 3. Contextual authorization
        if self.policy_service is not None and security_context is not None:
            decision = self.policy_service.evaluate_contextual_policy(
                context=security_context,
                action=PolicyAction.PROCESS_AI,
            )
            if not decision.allowed:
                raise TermCulturalRestrictionError(
                    f"Security context '{security_context.role}' lacks authorization to translate content: {decision.reason}"
                )

        # 4. Fetch registered terms that must be preserved
        all_protected_terms = await self.glossary_store.get_all_preserved_terms(tradition_id)
        protected_terms = [t for t in all_protected_terms if t in clean_text]

        # 5. Execute translation via capability adapter
        if hasattr(self.translation_provider, "translate_with_verification"):
            provider_res = await self.translation_provider.translate_with_verification(
                text=clean_text,
                source_lang=source_lang,
                target_lang=target_lang,
                preserved_terms=protected_terms,
            )
            result = cast(TranslationResult, provider_res)
        else:
            translated = await self.translation_provider.translate(
                text=clean_text,
                source_lang=source_lang,
                target_lang=target_lang,
            )
            # Verify terms preservation independently
            missing = [t for t in protected_terms if t in clean_text and t not in translated]
            result = TranslationResult(
                translated_text=translated,
                preserved_terms_verified=len(missing) == 0,
                missing_preserved_terms=missing,
            )

        # 6. Verify terminology preservation invariant
        if not result.preserved_terms_verified or result.missing_preserved_terms:
            raise TerminologyPreservationError(
                f"Translation violated vernacular terminology preservation: "
                f"terms {result.missing_preserved_terms} were translated away or corrupted."
            )

        return result

    async def transliterate_text(
        self,
        text: str,
        source_script: str,
        target_scheme: TransliterationScheme | str,
    ) -> TransliterationResult:
        """Transliterate text between writing schemes without semantic transformation."""
        clean_text = self.normalize_text(text)
        if not clean_text:
            return TransliterationResult(
                transliterated_text="",
                scheme=str(target_scheme),
                canonical_term=None,
            )

        scheme_str = (
            target_scheme.value
            if isinstance(target_scheme, TransliterationScheme)
            else str(target_scheme)
        )

        if hasattr(self.transliteration_provider, "transliterate_result"):
            translit_res = await self.transliteration_provider.transliterate_result(
                text=clean_text,
                source_script=source_script,
                target_scheme=scheme_str,
            )
            return cast(TransliterationResult, translit_res)

        transliterated = await self.transliteration_provider.transliterate(
            text=clean_text,
            source_script=source_script,
            target_scheme=scheme_str,
        )
        return TransliterationResult(
            transliterated_text=transliterated,
            scheme=scheme_str,
        )

    def validate_proposition_fidelity(
        self,
        source_text: str,
        target_text: str,
        preserved_terms: list[str] | None = None,
    ) -> PropositionFidelityReport:
        """Evaluate cross-language propositional equivalence and identify defect categories."""
        return self.fidelity_validator.validate_fidelity(
            source_text=source_text,
            target_text=target_text,
            preserved_terms=preserved_terms,
        )

    async def render_dual_script_display(
        self,
        term_original: str,
        tradition_id: uuid.UUID | None = None,
        display_policy: DisplayPolicy = DisplayPolicy.DUAL_SCRIPT,
    ) -> str:
        """Render presentation text for a craft term according to learner display policy."""
        term = await self.glossary_store.resolve_term(term_original, tradition_id)
        if not term:
            return term_original

        translit = (
            term.transliteration_learner or term.transliteration_iso15919 or term.term_original
        )

        if display_policy == DisplayPolicy.NATIVE_ONLY:
            return term.term_original
        elif display_policy == DisplayPolicy.TRANSLITERATED_ONLY:
            return translit
        else:
            # DUAL_SCRIPT: e.g. "Kasim / காசிம்"
            return f"{translit.capitalize()} / {term.term_original}"

    async def process_tanglish_query(
        self,
        query: str,
        tradition_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        """Analyze a Tanglish or code-mixed query preserving raw text verbatim."""
        raw_query = query
        clean_query = self.normalize_text(query)
        lang_tag = self.detect_language_and_script(clean_query)

        tokens = clean_query.split()
        mapped_terms: list[dict[str, Any]] = []
        candidate_hypotheses: list[str] = []

        for token in tokens:
            clean_token = token.strip(".,;:!?()")
            resolved = await self.glossary_store.resolve_term(clean_token, tradition_id)
            if resolved:
                mapped_terms.append(
                    {
                        "raw_token": clean_token,
                        "canonical_term": resolved.term_original,
                        "transliteration": resolved.transliteration_learner,
                        "alias_type": "VALIDATED",
                    }
                )
            else:
                candidate_hypotheses.append(clean_token)

        return {
            "raw_query": raw_query,
            "normalized_query": clean_query,
            "language_tag": lang_tag.model_dump(),
            "mapped_vernacular_terms": mapped_terms,
            "unresolved_tokens": candidate_hypotheses,
        }


__all__ = [
    "CANONICAL_KALAMKARI_SEEDS",
    "MultilingualService",
    "PropositionalFidelityValidator",
    "VernacularGlossaryPrimaryStore",
]
