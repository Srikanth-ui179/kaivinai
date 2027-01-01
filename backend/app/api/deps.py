"""Authoritative FastAPI dependency injection primitives.

Provides database sessions, repositories, authentication services,
and SecurityContext resolution conforming to Phase 10 and Phase 12 architecture.
"""

import inspect
import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Annotated, Any, cast

import redis.asyncio as aioredis
from fastapi import Depends, Header, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.embeddings import GeminiEmbeddingAdapter, MockEmbeddingAdapter
from app.adapters.generation import (
    GeminiConfigurationError,
    GeminiGroundedGenerationAdapter,
    MockGroundedGenerationAdapter,
)
from app.adapters.interfaces import (
    EmbeddingProvider,
    GroundedGenerationProvider,
    GroundingValidatorProvider,
)
from app.adapters.storage import S3StorageAdapter, StorageAdapter
from app.adapters.storage.base import StorageError
from app.adapters.translation import MockTranslationAdapter
from app.adapters.transliteration import MockTransliterationAdapter
from app.adapters.validation import (
    DeterministicGroundingValidatorAdapter,
    MockGroundingValidatorAdapter,
)
from app.core.config import get_settings
from app.core.errors import (
    AppError,
    AuthenticationError,
    AuthorizationError,
    ErrorCategory,
)
from app.core.redis import get_redis_client
from app.db.session import get_async_session
from app.domain.identity import SecurityContext, User, UserRole
from app.repositories.audit_repo import AuditRepository
from app.repositories.claim_repo import ClaimRepository
from app.repositories.consent_repo import ConsentRepository
from app.repositories.craft_repo import CraftRepository
from app.repositories.embedding_repo import EmbeddingRepository
from app.repositories.evidence_repo import EvidenceRepository
from app.repositories.lesson_repo import LessonRepository
from app.repositories.user_repo import UserRepository
from app.services.auth_service import AuthService
from app.services.evidence_service import EvidenceService
from app.services.grounded_qa_service import GroundedQAService
from app.services.ingestion_service import IngestionService
from app.services.pdf_service import (
    LessonManualRetrievalService,
    LessonQAService,
    ManualIngestionService,
)
from app.services.policy_service import PolicyService
from app.services.retrieval_service import RetrievalService
from app.services.review_service import ReviewService
from app.services.terms_service import MultilingualService, VernacularGlossaryPrimaryStore

# Optional HTTPBearer to cleanly support Swagger UI / OpenTelemetry headers
http_bearer = HTTPBearer(auto_error=False)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Provide an asynchronous database session with clean commit/rollback/close lifecycle."""
    async for session in get_async_session():
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_user_repository(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> UserRepository:
    """Provide UserRepository instance bound to the request database session."""
    return UserRepository(session)


async def get_consent_repository(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ConsentRepository:
    """Provide ConsentRepository instance bound to the request database session."""
    return ConsentRepository(session)


async def get_claim_repository(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ClaimRepository:
    """Provide ClaimRepository instance bound to the request database session."""
    return ClaimRepository(session)


async def get_craft_repository(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CraftRepository:
    """Provide CraftRepository instance bound to the request database session."""
    return CraftRepository(session)


async def get_evidence_repository(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> EvidenceRepository:
    """Provide EvidenceRepository instance bound to the request database session."""
    return EvidenceRepository(session)


async def get_audit_repository(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AuditRepository:
    """Provide AuditRepository instance bound to the request database session."""
    return AuditRepository(session)


async def get_lesson_repository(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> LessonRepository:
    """Provide LessonRepository instance bound to the request database session."""
    return LessonRepository(session)


class StorageNotConfiguredError(StorageError, AppError):
    """Raised when object storage is unconfigured in the current environment."""

    def __init__(
        self,
        message: str = "Object storage vault is not configured in this environment.",
        code: str = "STORAGE_NOT_CONFIGURED",
        details: dict[str, Any] | None = None,
    ) -> None:
        StorageError.__init__(self, message=message, details=details)
        AppError.__init__(
            self,
            message=message,
            code=code,
            category=ErrorCategory.SERVICE_UNAVAILABLE,
            http_status=status.HTTP_503_SERVICE_UNAVAILABLE,
            details=details,
        )


def get_storage_adapter() -> StorageAdapter:
    """Provide configured StorageAdapter instance from application settings.

    Supports both SupabaseStorageAdapter and S3StorageAdapter.
    Fails closed with structured HTTP 503 (STORAGE_NOT_CONFIGURED) if storage
    credentials are not configured in this environment.
    """
    settings = get_settings()
    if not settings.is_storage_configured:
        raise StorageNotConfiguredError()

    if settings.effective_storage_backend == "supabase":
        if not settings.is_supabase_storage_configured:
            raise StorageNotConfiguredError(
                message="Supabase object storage vault is not configured in this environment."
            )
        assert settings.SUPABASE_URL is not None
        assert settings.SUPABASE_SERVICE_ROLE_KEY is not None
        from app.adapters.storage.supabase import SupabaseStorageAdapter

        return SupabaseStorageAdapter(
            supabase_url=settings.SUPABASE_URL,
            service_role_key=settings.SUPABASE_SERVICE_ROLE_KEY,
            bucket_name=settings.SUPABASE_STORAGE_BUCKET,
        )

    if not settings.is_s3_storage_configured:
        raise StorageNotConfiguredError(
            message="Object storage vault is not configured in this environment."
        )
    assert settings.S3_ACCESS_KEY_ID is not None
    assert settings.S3_SECRET_ACCESS_KEY is not None
    return S3StorageAdapter(
        endpoint_url=settings.S3_ENDPOINT_URL,
        bucket_name=settings.S3_BUCKET_NAME,
        access_key_id=settings.S3_ACCESS_KEY_ID,
        secret_access_key=settings.S3_SECRET_ACCESS_KEY,
        region=settings.S3_REGION,
        use_ssl=settings.S3_USE_SSL,
    )


async def get_policy_service(
    consent_repo: Annotated[ConsentRepository, Depends(get_consent_repository)],
    claim_repo: Annotated[ClaimRepository, Depends(get_claim_repository)],
    craft_repo: Annotated[CraftRepository, Depends(get_craft_repository)],
) -> PolicyService:
    """Provide PolicyService instance bound to repositories for contextual authorization."""
    return PolicyService(
        consent_repo=consent_repo,
        claim_repo=claim_repo,
        craft_repo=craft_repo,
    )


async def get_redis() -> AsyncGenerator[aioredis.Redis, None]:
    """Provide an asynchronous Redis client with clean connection closure."""
    client = get_redis_client()
    try:
        yield client
    finally:
        await client.aclose()


async def get_auth_service(
    user_repo: Annotated[UserRepository, Depends(get_user_repository)],
    redis_client: Annotated[aioredis.Redis, Depends(get_redis)],
    craft_repo: Annotated[CraftRepository, Depends(get_craft_repository)],
) -> AuthService:
    """Provide AuthService instance bound to current session and Redis with strict shared revocation."""
    return AuthService(
        user_repo=user_repo,
        redis_client=redis_client,
        allow_in_memory_fallback=False,
        craft_repo=craft_repo,
    )


async def get_ingestion_service(
    evidence_repo: Annotated[EvidenceRepository, Depends(get_evidence_repository)],
    craft_repo: Annotated[CraftRepository, Depends(get_craft_repository)],
    consent_repo: Annotated[ConsentRepository, Depends(get_consent_repository)],
    policy_service: Annotated[PolicyService, Depends(get_policy_service)],
    storage_adapter: Annotated[StorageAdapter, Depends(get_storage_adapter)],
    redis_client: Annotated[aioredis.Redis, Depends(get_redis)],
) -> IngestionService:
    """Provide IngestionService instance bound to session repositories, storage, and redis."""
    return IngestionService(
        evidence_repo=evidence_repo,
        craft_repo=craft_repo,
        consent_repo=consent_repo,
        policy_service=policy_service,
        storage_adapter=storage_adapter,
        redis_client=redis_client,
    )


async def get_review_service(
    claim_repo: Annotated[ClaimRepository, Depends(get_claim_repository)],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repository)],
    consent_repo: Annotated[ConsentRepository, Depends(get_consent_repository)],
    craft_repo: Annotated[CraftRepository, Depends(get_craft_repository)],
    evidence_repo: Annotated[EvidenceRepository, Depends(get_evidence_repository)],
    policy_service: Annotated[PolicyService, Depends(get_policy_service)],
) -> ReviewService:
    """Provide ReviewService instance bound to session repositories and policy engine."""
    return ReviewService(
        claim_repo=claim_repo,
        audit_repo=audit_repo,
        consent_repo=consent_repo,
        craft_repo=craft_repo,
        evidence_repo=evidence_repo,
        policy_service=policy_service,
    )


async def get_embedding_repository(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> EmbeddingRepository:
    """Provide EmbeddingRepository instance bound to the request database session."""
    return EmbeddingRepository(session)


async def get_retrieval_service(
    claim_repo: Annotated[ClaimRepository, Depends(get_claim_repository)],
    embedding_repo: Annotated[EmbeddingRepository, Depends(get_embedding_repository)],
    consent_repo: Annotated[ConsentRepository, Depends(get_consent_repository)],
    evidence_repo: Annotated[EvidenceRepository, Depends(get_evidence_repository)],
    policy_service: Annotated[PolicyService, Depends(get_policy_service)],
) -> RetrievalService:
    """Provide RetrievalService instance bound to session repositories and policy engine."""
    settings = get_settings()
    embedding_provider = (
        GeminiEmbeddingAdapter(
            api_key=settings.effective_gemini_api_key,
            model_id=settings.GEMINI_EMBEDDING_MODEL,
            dimension=settings.EMBEDDING_DIMENSION,
        )
        if settings.EMBEDDING_PROVIDER == "gemini"
        else MockEmbeddingAdapter(
            dimension=settings.EMBEDDING_DIMENSION,
            model_id=f"mock-embedding-{settings.EMBEDDING_DIMENSION}-v1",
        )
    )
    return RetrievalService(
        claim_repo=claim_repo,
        embedding_repo=embedding_repo,
        consent_repo=consent_repo,
        evidence_repo=evidence_repo,
        policy_service=policy_service,
        embedding_provider=embedding_provider,
        default_model_dimension=settings.EMBEDDING_DIMENSION,
    )


async def get_evidence_service(
    claim_repo: Annotated[ClaimRepository, Depends(get_claim_repository)],
    evidence_repo: Annotated[EvidenceRepository, Depends(get_evidence_repository)],
    consent_repo: Annotated[ConsentRepository, Depends(get_consent_repository)],
    policy_service: Annotated[PolicyService, Depends(get_policy_service)],
    craft_repo: Annotated[CraftRepository, Depends(get_craft_repository)],
) -> EvidenceService:
    """Provide EvidenceService instance bound to session repositories and policy engine."""
    return EvidenceService(
        claim_repo=claim_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        policy_service=policy_service,
        craft_repo=craft_repo,
    )


def get_embedding_provider() -> EmbeddingProvider:
    """Provide configured EmbeddingProvider based on application settings."""
    settings = get_settings()
    if settings.EMBEDDING_PROVIDER == "gemini":
        from app.adapters.embeddings import GeminiEmbeddingConfigurationError

        if not settings.effective_gemini_api_key:
            raise GeminiEmbeddingConfigurationError(
                "Gemini embeddings are selected but GEMINI_API_KEY is not configured."
            )
        return GeminiEmbeddingAdapter(
            api_key=settings.effective_gemini_api_key,
            model_id=settings.GEMINI_EMBEDDING_MODEL,
            dimension=settings.EMBEDDING_DIMENSION,
        )
    return MockEmbeddingAdapter(
        dimension=settings.EMBEDDING_DIMENSION,
        model_id=f"mock-embedding-{settings.EMBEDDING_DIMENSION}-v1",
    )


async def get_manual_ingestion_service(
    lesson_repo: Annotated[LessonRepository, Depends(get_lesson_repository)],
    evidence_repo: Annotated[EvidenceRepository, Depends(get_evidence_repository)],
    consent_repo: Annotated[ConsentRepository, Depends(get_consent_repository)],
    embedding_repo: Annotated[EmbeddingRepository, Depends(get_embedding_repository)],
    storage_adapter: Annotated[StorageAdapter, Depends(get_storage_adapter)],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repository)],
    embedding_provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
) -> ManualIngestionService:
    """Provide configured ManualIngestionService instance."""
    settings = get_settings()
    return ManualIngestionService(
        lesson_repo=lesson_repo,
        evidence_repo=evidence_repo,
        consent_repo=consent_repo,
        embedding_repo=embedding_repo,
        storage_adapter=storage_adapter,
        embedding_provider=embedding_provider,
        audit_repo=audit_repo,
        default_model_name=(
            settings.GEMINI_EMBEDDING_MODEL
            if settings.EMBEDDING_PROVIDER == "gemini"
            else f"mock-embedding-{settings.EMBEDDING_DIMENSION}-v1"
        ),
        default_dimension=settings.EMBEDDING_DIMENSION,
    )


async def get_lesson_retrieval_service(
    lesson_repo: Annotated[LessonRepository, Depends(get_lesson_repository)],
    embedding_provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
) -> LessonManualRetrievalService:
    """Provide LessonManualRetrievalService instance."""
    settings = get_settings()
    return LessonManualRetrievalService(
        lesson_repo=lesson_repo,
        embedding_provider=embedding_provider,
        default_dimension=settings.EMBEDDING_DIMENSION,
    )


def get_generation_adapter() -> GroundedGenerationProvider:
    """Provide configured GroundedGenerationProvider instance.

    Defaults to MockGroundedGenerationAdapter for deterministic offline execution.
    When GENERATION_PROVIDER is explicitly set to 'gemini', initializes GeminiGroundedGenerationAdapter.
    If the API key is missing when 'gemini' is requested, fails clearly with GeminiConfigurationError.
    DOES NOT silently fall back to mock mode.
    """
    settings = get_settings()
    if settings.GENERATION_PROVIDER == "gemini":
        if not settings.is_gemini_configured:
            raise GeminiConfigurationError(
                message="Gemini provider is selected (GENERATION_PROVIDER='gemini'), but no API key is configured. "
                "Set GEMINI_API_KEY or GOOGLE_API_KEY in the environment."
            )
        return GeminiGroundedGenerationAdapter(
            api_key=settings.effective_gemini_api_key,
            model_id=settings.GEMINI_MODEL,
            timeout_seconds=settings.GEMINI_TIMEOUT_SECONDS,
        )
    return MockGroundedGenerationAdapter()


async def get_lesson_qa_service(
    lesson_repo: Annotated[LessonRepository, Depends(get_lesson_repository)],
    embedding_provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
    generation_provider: Annotated[GroundedGenerationProvider, Depends(get_generation_adapter)],
    retrieval_service: Annotated[
        LessonManualRetrievalService, Depends(get_lesson_retrieval_service)
    ],
    audit_repo: Annotated[AuditRepository, Depends(get_audit_repository)],
) -> LessonQAService:
    """Provide LessonQAService instance with retrieval, generation, validation, and audit tracking."""
    settings = get_settings()
    validator: GroundingValidatorProvider
    if settings.VALIDATION_PROVIDER == "mock":
        validator = MockGroundingValidatorAdapter()
    else:
        validator = DeterministicGroundingValidatorAdapter()
    min_sim = 0.15 if settings.EMBEDDING_PROVIDER == "mock" else 0.3
    return LessonQAService(
        lesson_repo=lesson_repo,
        embedding_provider=embedding_provider,
        generation_provider=generation_provider,
        validation_provider=validator,
        retrieval_service=retrieval_service,
        audit_repo=audit_repo,
        default_dimension=settings.EMBEDDING_DIMENSION,
        min_retrieval_similarity=min_sim,
    )


async def get_grounded_qa_service(
    policy_service: Annotated[PolicyService, Depends(get_policy_service)],
    generation_provider: Annotated[GroundedGenerationProvider, Depends(get_generation_adapter)],
) -> GroundedQAService:
    """Provide GroundedQAService instance with configured generation provider and policy engine."""
    settings = get_settings()
    validator: GroundingValidatorProvider
    if settings.VALIDATION_PROVIDER == "mock":
        validator = MockGroundingValidatorAdapter()
    else:
        validator = DeterministicGroundingValidatorAdapter()
    return GroundedQAService(
        generation_provider=generation_provider,
        validation_provider=validator,
        policy_service=policy_service,
    )


_glossary_store_instance: VernacularGlossaryPrimaryStore | None = None


def get_vernacular_glossary_store(
    policy_service: Annotated[PolicyService, Depends(get_policy_service)],
) -> VernacularGlossaryPrimaryStore:
    """Provide singleton VernacularGlossaryPrimaryStore instance configured with policy evaluation."""
    global _glossary_store_instance
    if _glossary_store_instance is None:
        _glossary_store_instance = VernacularGlossaryPrimaryStore(policy_service=policy_service)
    return _glossary_store_instance


async def get_multilingual_service(
    glossary_store: Annotated[
        VernacularGlossaryPrimaryStore, Depends(get_vernacular_glossary_store)
    ],
    policy_service: Annotated[PolicyService, Depends(get_policy_service)],
) -> MultilingualService:
    """Provide MultilingualService instance with deterministic capability adapters and glossary store."""
    translation_adapter = MockTranslationAdapter()
    transliteration_adapter = MockTransliterationAdapter()
    return MultilingualService(
        translation_provider=translation_adapter,
        transliteration_provider=transliteration_adapter,
        glossary_store=glossary_store,
        policy_service=policy_service,
    )


async def get_token_header(
    auth_credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(http_bearer)],
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> str:
    """Extract raw bearer token from Authorization header.

    Raises:
        AuthenticationError: If header is missing or malformed.
    """
    if auth_credentials is not None:
        return auth_credentials.credentials

    if authorization is not None:
        parts = authorization.strip().split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1]

    raise AuthenticationError(
        message="Authentication bearer token is required",
        code="AUTHENTICATION_REQUIRED",
    )


async def get_optional_token_header(
    auth_credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(http_bearer)],
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> str | None:
    """Extract raw bearer token if present; return None if completely absent.

    Raises:
        AuthenticationError: If header is present but malformed.
    """
    if auth_credentials is not None:
        return auth_credentials.credentials

    if authorization is not None:
        parts = authorization.strip().split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1]
        raise AuthenticationError(
            message="Malformed Authorization header: Bearer token expected",
            code="AUTHENTICATION_REQUIRED",
        )

    return None


async def get_current_user(
    token: Annotated[str, Depends(get_token_header)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    user_repo: Annotated[UserRepository, Depends(get_user_repository)],
) -> User:
    """Validate bearer token and resolve authenticated User domain entity.

    Raises:
        AuthenticationError: If token is invalid, expired, revoked, or user inactive.
    """
    payload = await auth_service.verify_token(token)
    if payload.get("type") != "access":
        raise AuthenticationError(
            message="Invalid token type: access token required",
            code="INVALID_TOKEN_TYPE",
        )

    user_id_str = payload.get("sub")
    if not user_id_str:
        raise AuthenticationError(
            message="Token payload lacks subject identity",
            code="INVALID_TOKEN_CLAIMS",
        )

    try:
        user_id = uuid.UUID(user_id_str)
    except ValueError as exc:
        raise AuthenticationError(
            message="Malformed user identifier in token",
            code="INVALID_TOKEN_CLAIMS",
        ) from exc

    user = await user_repo.get_user(user_id)
    if not user:
        raise AuthenticationError(
            message="User account no longer exists",
            code="USER_NOT_FOUND",
        )

    if not user.is_active:
        raise AuthenticationError(
            message="User account is inactive or suspended",
            code="ACCOUNT_INACTIVE",
        )

    return user


async def get_security_context(
    current_user: Annotated[User, Depends(get_current_user)],
    token: Annotated[str, Depends(get_token_header)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> SecurityContext:
    """Resolve immutable SecurityContext for the authenticated actor.

    IMPORTANT INVARIANT:
    Confers ZERO ambient resource permissions (AuthN != AuthZ).
    """
    try:
        payload = await auth_service.verify_token(token)
        jti = payload.get("jti")
        scopes = payload.get("scopes", ["PUBLIC"])
    except Exception:
        jti = None
        scopes = ["PUBLIC"]

    return auth_service.build_security_context(
        user=current_user,
        token_jti=jti,
        scopes=scopes,
    )


async def get_optional_security_context(
    request: Request,
    token: Annotated[str | None, Depends(get_optional_token_header)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    user_repo: Annotated[UserRepository, Depends(get_user_repository)],
) -> SecurityContext | None:
    """Resolve SecurityContext if bearer token is provided; return None for anonymous requests.

    Preserves compatibility with test harnesses that override get_security_context.
    """
    if get_security_context in request.app.dependency_overrides:
        override = request.app.dependency_overrides[get_security_context]
        res = override() if callable(override) else override
        if inspect.isawaitable(res):
            return cast(SecurityContext, await res)
        return cast(SecurityContext, res)

    if token is None:
        return None

    user = await get_current_user(token=token, auth_service=auth_service, user_repo=user_repo)
    try:
        payload = await auth_service.verify_token(token)
        jti = payload.get("jti")
        scopes = payload.get("scopes", ["PUBLIC"])
    except Exception:
        jti = None
        scopes = ["PUBLIC"]

    return auth_service.build_security_context(
        user=user,
        token_jti=jti,
        scopes=scopes,
    )


def require_role(
    *allowed_roles: UserRole,
) -> Callable[[SecurityContext], Awaitable[SecurityContext]]:
    """Dependency factory checking that authenticated caller has one of the allowed roles.

    Raises:
        AuthorizationError: If caller's role is not permitted.
    """

    async def _role_checker(
        security_context: Annotated[SecurityContext, Depends(get_security_context)],
    ) -> SecurityContext:
        if security_context.role not in allowed_roles:
            raise AuthorizationError(
                message=f"Role '{security_context.role.value}' has insufficient permissions for this operation",
                code="INSUFFICIENT_ROLE_PERMISSIONS",
            )
        return security_context

    return _role_checker
