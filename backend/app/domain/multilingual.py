"""Pure domain entities for Multilingual Engine & Vernacular Glossary Primary Store (Stage 23).

Enforces:
1. Strict separation between translation (natural language) and transliteration (script rendering).
2. Authoritative vernacular craft terminology preservation across languages and scripts.
3. Vernacular glossary primacy: machine translation cannot overwrite or invent canonical terms.
4. Propositional translation fidelity evaluation (checking modality, negation, quantity, condition shifts).
5. Regional craft variation preservation without synthetic consensus.
6. Pure domain models with zero SQLAlchemy, database, or vendor SDK dependencies.
"""

import unicodedata
import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.base import generate_uuid7, utc_now

# ==============================================================================
# Domain Enums
# ==============================================================================


class TermStatus(StrEnum):
    """Lifecycle and approval status of a vernacular craft term."""

    APPROVED = "APPROVED"  # Authoritative, approved by artisan/community authority
    PROVISIONAL = "PROVISIONAL"  # Machine suggestion or unverified candidate
    REJECTED = "REJECTED"  # Formally rejected by curatorial/artisan review
    SUPERSEDED = "SUPERSEDED"  # Deprecated in favor of a newer/more precise term


class TermCategory(StrEnum):
    """Craft domain taxonomy classification for vernacular terms."""

    MATERIAL = "MATERIAL"  # Raw materials, minerals, pigments, mordants, binders
    TOOL = "TOOL"  # Instruments, implements, vessels, pens, brushes
    PROCESS = "PROCESS"  # Distinct multi-step procedural stages (e.g. Surai, Padam)
    TECHNIQUE = "TECHNIQUE"  # Specific artisan physical handling or drawing gestures
    MOTIF = "MOTIF"  # Ancestral visual patterns, border designs, iconography
    MEASURE = "MEASURE"  # Traditional units of proportion, time, temperature, or volume
    PHILOSOPHY = "PHILOSOPHY"  # Spiritual intent, tacit ethics, ritual observances
    GENERAL = "GENERAL"  # General craft terminology


class TermApprovalAuthority(StrEnum):
    """Authority source governing the epistemic status of a term."""

    ARTISAN_APPROVED = "ARTISAN_APPROVED"  # Directly validated by master artisan
    CURATOR_REVIEWED = "CURATOR_REVIEWED"  # Verified by authorized domain curator
    COMMUNITY_VALIDATED = "COMMUNITY_VALIDATED"  # Validated through guild consensus
    PROVISIONAL_SUGGESTION = "PROVISIONAL_SUGGESTION"  # Machine/AI-generated hypothesis


class LanguageCode(StrEnum):
    """Supported language codes (ISO 639-3)."""

    TAM = "tam"  # Tamil (Primary vernacular anchor)
    ENG = "eng"  # English (Bridging lingua franca)
    TEL = "tel"  # Telugu (Andhra Kalamkari / regional connection)
    KAN = "kan"  # Kannada (Regional southern craft)
    MAL = "mal"  # Malayalam (Regional craft connection)
    HIN = "hin"  # Hindi (Pan-Indian reach)


class ScriptCode(StrEnum):
    """Supported script codes (ISO 15924)."""

    TAML = "Taml"  # Tamil script
    LATN = "Latn"  # Latin script
    TELU = "Telu"  # Telugu script
    KNDA = "Knda"  # Kannada script
    MLYM = "Mlym"  # Malayalam script
    DEVA = "Deva"  # Devanagari script


class DisplayPolicy(StrEnum):
    """Learner-facing presentation display policy for vernacular terms."""

    DUAL_SCRIPT = "DUAL_SCRIPT"  # e.g. "Kasim / காசிம்"
    NATIVE_ONLY = "NATIVE_ONLY"  # e.g. "காசிம்"
    TRANSLITERATED_ONLY = "TRANSLITERATED_ONLY"  # e.g. "Kasim"


class TranslationFidelityStatus(StrEnum):
    """Evaluation verdict for cross-lingual propositional translation fidelity."""

    FAITHFUL = "FAITHFUL"  # Preserves all propositional properties accurately
    VIOLATION = "VIOLATION"  # One or more propositional properties distorted
    UNVERIFIABLE = "UNVERIFIABLE"  # Insufficient detail to verify cross-language fidelity


class FidelityViolationType(StrEnum):
    """Specific categories of cross-language propositional distortion."""

    MODALITY_SHIFT = "MODALITY_SHIFT"  # e.g. optional "may" converted to mandatory "must"
    NEGATION_REVERSAL = "NEGATION_REVERSAL"  # e.g. "do not dry in sun" -> "dry in sun"
    QUANTITY_DRIFT = "QUANTITY_DRIFT"  # e.g. "approx. 21 days" -> "exactly 21 days"
    CONDITION_ELIMINATION = "CONDITION_ELIMINATION"  # e.g. monsoon condition dropped
    TERMINOLOGY_CORRUPTION = "TERMINOLOGY_CORRUPTION"  # e.g. "kalam" translated to "pen"
    INVENTED_DETAIL = "INVENTED_DETAIL"  # Adding assertions absent from source evidence
    ATTRIBUTION_DRIFT = "ATTRIBUTION_DRIFT"  # Changing artisan or tradition lineage


# ==============================================================================
# Domain Exceptions
# ==============================================================================


class MultilingualDomainError(Exception):
    """Base domain exception for multilingual and vernacular glossary operations."""


class TerminologyPreservationError(MultilingualDomainError):
    """Raised when translation corrupts or translates away a registered craft term."""


class TermAuthorityError(MultilingualDomainError):
    """Raised when an unapproved source attempts to overwrite canonical craft terms."""


class TermConcurrencyError(MultilingualDomainError):
    """Raised when concurrent glossary modifications detect a version conflict."""


class UnsupportedLanguageError(MultilingualDomainError):
    """Raised when an unsupported language pair or transformation is requested."""


class FidelityViolationError(MultilingualDomainError):
    """Raised when translated content fails propositional fidelity verification."""


class TermCulturalRestrictionError(MultilingualDomainError):
    """Raised when unauthorized access attempts to read culturally restricted terms."""


# ==============================================================================
# Domain Entities
# ==============================================================================


class RegionalVariation(BaseModel):
    """Divergent regional or lineage-specific terminology meaning or formulation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    region: str
    variation_description: str
    local_term: str | None = None
    artisan_id: uuid.UUID | None = None


class TermHistoryEntry(BaseModel):
    """Immutable audit record of a modification to a vernacular glossary term."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int
    timestamp: datetime = Field(default_factory=utc_now)
    actor_user_id: uuid.UUID | None = None
    action: str  # "CREATED", "UPDATED", "APPROVED", "SUPERSEDED", "CORRECTED"
    notes: str | None = None


class VernacularTerm(BaseModel):
    """Authoritative vernacular craft term entity preserving script, glosses, and lineage."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID = Field(default_factory=generate_uuid7)
    term_original: str
    language_code: str = "tam"
    script_code: str = "Taml"
    transliteration_iso15919: str | None = None
    transliteration_learner: str | None = None
    gloss_english: str | None = None
    context_description: str | None = None
    tradition_id: uuid.UUID | None = None
    category: TermCategory = TermCategory.GENERAL
    status: TermStatus = TermStatus.APPROVED
    authority: TermApprovalAuthority = TermApprovalAuthority.ARTISAN_APPROVED
    artisan_id: uuid.UUID | None = None
    curator_id: uuid.UUID | None = None
    validated_aliases: list[str] = Field(default_factory=list)
    candidate_retrieval_aliases: list[str] = Field(default_factory=list)
    regional_variations: list[RegionalVariation] = Field(default_factory=list)
    conflicting_meanings: list[str] = Field(default_factory=list)
    cultural_restrictions: list[str] = Field(default_factory=list)
    evidence_anchor_ids: list[uuid.UUID] = Field(default_factory=list)
    claim_ids: list[uuid.UUID] = Field(default_factory=list)
    version: int = 1
    superseded_by_id: uuid.UUID | None = None
    change_history: list[TermHistoryEntry] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("term_original", "language_code")
    @classmethod
    def validate_non_empty(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Field must not be empty.")
        # Normalize to Unicode NFC upon ingestion
        return unicodedata.normalize("NFC", stripped)

    @property
    def is_canonical(self) -> bool:
        """True if the term is formally approved and canonical."""
        return self.status == TermStatus.APPROVED

    @property
    def all_known_forms(self) -> set[str]:
        """Set of all recognized strings (native script, transliterations, validated aliases)."""
        forms = {self.term_original}
        if self.transliteration_iso15919:
            forms.add(self.transliteration_iso15919)
        if self.transliteration_learner:
            forms.add(self.transliteration_learner)
        forms.update(self.validated_aliases)
        return forms


class LanguageIdentityTag(BaseModel):
    """Structured identity classification for text fragments, queries, or media speech."""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    language_code: str = "tam"
    script_code: str = "Taml"
    locale_region: str = "IN"
    variety_tag: str = "standard"
    register_type: str = Field(default="COLLOQUIAL_ARTISAN", alias="register")
    code_mix_mode: str = "MONOLINGUAL"  # "MONOLINGUAL", "CODE_MIXED", "TRANSLITERATED"


class PropositionFidelityReport(BaseModel):
    """Cross-language proposition fidelity verification report."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_text: str
    target_text: str
    status: TranslationFidelityStatus
    violations: list[FidelityViolationType] = Field(default_factory=list)
    preserved_terms_verified: bool = True
    missing_terms: list[str] = Field(default_factory=list)
    explanation: str | None = None


class MultilingualTracePayload(BaseModel):
    """Diagnostic trace record emitted during multilingual and glossary operations."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    trace_id: str
    source_language: str
    target_language: str
    input_text_length: int
    output_text_length: int
    preserved_terms_count: int
    fidelity_status: TranslationFidelityStatus
    execution_duration_ms: int = 0


__all__ = [
    "DisplayPolicy",
    "FidelityViolationError",
    "FidelityViolationType",
    "LanguageCode",
    "LanguageIdentityTag",
    "MultilingualDomainError",
    "MultilingualTracePayload",
    "PropositionFidelityReport",
    "RegionalVariation",
    "ScriptCode",
    "TermApprovalAuthority",
    "TermAuthorityError",
    "TermCategory",
    "TermConcurrencyError",
    "TermCulturalRestrictionError",
    "TermHistoryEntry",
    "TermStatus",
    "TerminologyPreservationError",
    "TranslationFidelityStatus",
    "UnsupportedLanguageError",
    "VernacularTerm",
]
