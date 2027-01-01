"""Unit & contract tests for /v1/consent/* explicit consent deed API."""

import uuid
from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import status
from fastapi.testclient import TestClient

from app.api.deps import (
    get_audit_repository,
    get_consent_repository,
    get_craft_repository,
    get_security_context,
)
from app.domain.consent import AccessScope, ConsentDeed, UsageRights
from app.domain.craft import ArtisanProfile, CraftTradition
from app.domain.identity import SecurityContext, UserRole
from app.main import app
from app.repositories.audit_repo import AuditRepository
from app.repositories.consent_repo import ConsentRepository
from app.repositories.craft_repo import CraftRepository


def _ctx(role: UserRole, user_id: uuid.UUID | None = None) -> SecurityContext:
    uid = user_id or uuid.uuid4()
    return SecurityContext(
        user_id=uid,
        email=f"{role.value.lower()}@kaivinai.test",
        username=f"{role.value.lower()}_user",
        role=role,
        scopes=["PUBLIC"],
    )


def _artisan(user_id: uuid.UUID, tradition_id: uuid.UUID | None = None) -> ArtisanProfile:
    return ArtisanProfile(
        id=uuid.uuid4(),
        tradition_id=tradition_id or uuid.UUID("0192a000-0000-7000-8000-000000000004"),
        user_id=user_id,
        full_name="Test Artisan",
    )


@pytest.fixture
def consent_test_deps() -> Generator[
    tuple[TestClient, MagicMock, MagicMock, MagicMock], None, None
]:
    consent_repo = MagicMock(spec=ConsentRepository)
    craft_repo = MagicMock(spec=CraftRepository)
    audit_repo = MagicMock(spec=AuditRepository)
    audit_repo.record_audit_event = AsyncMock()

    app.dependency_overrides[get_consent_repository] = lambda: consent_repo
    app.dependency_overrides[get_craft_repository] = lambda: craft_repo
    app.dependency_overrides[get_audit_repository] = lambda: audit_repo

    yield TestClient(app), consent_repo, craft_repo, audit_repo
    app.dependency_overrides.clear()


def test_create_consent_deed_succeeds_and_audits(
    consent_test_deps: tuple[TestClient, MagicMock, MagicMock, MagicMock],
) -> None:
    client, consent_repo, craft_repo, audit_repo = consent_test_deps
    ctx = _ctx(UserRole.ARTISAN)
    profile = _artisan(ctx.user_id)
    app.dependency_overrides[get_security_context] = lambda: ctx
    craft_repo.get_artisan_by_user_id = AsyncMock(return_value=profile)

    created = ConsentDeed(
        artisan_id=profile.id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
        allows_ai_processing=True,
        allows_evaluation_use=False,
        terms_text="Workshop recording for educational archive only.",
    )
    consent_repo.create_deed = AsyncMock(return_value=created)

    resp = client.post(
        "/v1/consent/deeds",
        json={
            "access_scope": "PUBLIC",
            "usage_rights": "EDUCATIONAL_NON_COMMERCIAL",
            "allows_ai_processing": True,
            "allows_evaluation_use": False,
            "affirmative_consent_confirmed": True,
            "terms_text": "Workshop recording for educational archive only.",
        },
    )
    assert resp.status_code == status.HTTP_201_CREATED
    body = resp.json()
    assert body["id"] == str(created.id)
    assert body["artisan_id"] == str(profile.id)
    assert body["allows_ai_processing"] is True
    assert body["allows_evaluation_use"] is False
    assert body["is_revoked"] is False
    consent_repo.create_deed.assert_awaited_once()
    audit_repo.record_audit_event.assert_awaited_once()
    assert audit_repo.record_audit_event.await_args.kwargs["action_type"] == "CONSENT_DEED_CREATED"


def test_create_consent_deed_requires_explicit_booleans(
    consent_test_deps: tuple[TestClient, MagicMock, MagicMock, MagicMock],
) -> None:
    client, consent_repo, _, _ = consent_test_deps
    app.dependency_overrides[get_security_context] = lambda: _ctx(UserRole.ARTISAN)
    resp = client.post(
        "/v1/consent/deeds",
        json={
            "access_scope": "PUBLIC",
            "usage_rights": "EDUCATIONAL_NON_COMMERCIAL",
            "affirmative_consent_confirmed": True,
        },
    )
    assert resp.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    consent_repo.create_deed.assert_not_called()


def test_create_consent_deed_rejects_unconfirmed(
    consent_test_deps: tuple[TestClient, MagicMock, MagicMock, MagicMock],
) -> None:
    client, consent_repo, _, _ = consent_test_deps
    app.dependency_overrides[get_security_context] = lambda: _ctx(UserRole.ARTISAN)
    resp = client.post(
        "/v1/consent/deeds",
        json={
            "access_scope": "PUBLIC",
            "usage_rights": "EDUCATIONAL_NON_COMMERCIAL",
            "allows_ai_processing": False,
            "allows_evaluation_use": False,
            "affirmative_consent_confirmed": False,
        },
    )
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
    assert resp.json()["error"]["code"] == "CONSENT_CONFIRMATION_REQUIRED"
    consent_repo.create_deed.assert_not_called()


def test_learner_cannot_create_list_or_revoke_deeds(
    consent_test_deps: tuple[TestClient, MagicMock, MagicMock, MagicMock],
) -> None:
    client, _, _, _ = consent_test_deps
    app.dependency_overrides[get_security_context] = lambda: _ctx(UserRole.LEARNER)

    r1 = client.post(
        "/v1/consent/deeds",
        json={
            "access_scope": "PUBLIC",
            "usage_rights": "EDUCATIONAL_NON_COMMERCIAL",
            "allows_ai_processing": True,
            "allows_evaluation_use": False,
            "affirmative_consent_confirmed": True,
        },
    )
    r2 = client.get("/v1/consent/deeds")
    r3 = client.post(f"/v1/consent/deeds/{uuid.uuid4()}/revoke")
    assert r1.status_code == status.HTTP_403_FORBIDDEN
    assert r2.status_code == status.HTTP_403_FORBIDDEN
    assert r3.status_code == status.HTTP_403_FORBIDDEN


def test_curator_cannot_forge_or_revoke_artisan_deeds(
    consent_test_deps: tuple[TestClient, MagicMock, MagicMock, MagicMock],
) -> None:
    client, consent_repo, _, _ = consent_test_deps
    app.dependency_overrides[get_security_context] = lambda: _ctx(UserRole.CURATOR)

    r1 = client.post(
        "/v1/consent/deeds",
        json={
            "access_scope": "PUBLIC",
            "usage_rights": "EDUCATIONAL_NON_COMMERCIAL",
            "allows_ai_processing": True,
            "allows_evaluation_use": True,
            "affirmative_consent_confirmed": True,
        },
    )
    r2 = client.post(f"/v1/consent/deeds/{uuid.uuid4()}/revoke")
    assert r1.status_code == status.HTTP_403_FORBIDDEN
    assert r2.status_code == status.HTTP_403_FORBIDDEN
    consent_repo.create_deed.assert_not_called()


def test_artisan_cannot_access_other_artisans_deeds(
    consent_test_deps: tuple[TestClient, MagicMock, MagicMock, MagicMock],
) -> None:
    client, consent_repo, craft_repo, _ = consent_test_deps
    ctx = _ctx(UserRole.ARTISAN)
    own_profile = _artisan(ctx.user_id)
    other_artisan_id = uuid.uuid4()
    app.dependency_overrides[get_security_context] = lambda: ctx
    craft_repo.get_artisan_by_user_id = AsyncMock(return_value=own_profile)

    r_list = client.get(f"/v1/consent/deeds?artisan_id={other_artisan_id}")
    assert r_list.status_code == status.HTTP_403_FORBIDDEN

    other_deed = ConsentDeed(
        artisan_id=other_artisan_id,
        access_scope=AccessScope.PUBLIC,
        usage_rights=UsageRights.ALL_RIGHTS_RESERVED,
    )
    consent_repo.get_deed = AsyncMock(return_value=other_deed)
    r_revoke = client.post(f"/v1/consent/deeds/{other_deed.id}/revoke")
    assert r_revoke.status_code == status.HTTP_403_FORBIDDEN


def test_artisan_initializes_profile_on_first_deed_and_revokes(
    consent_test_deps: tuple[TestClient, MagicMock, MagicMock, MagicMock],
) -> None:
    client, consent_repo, craft_repo, audit_repo = consent_test_deps
    ctx = _ctx(UserRole.ARTISAN)
    tradition_id = uuid.UUID("0192a000-0000-7000-8000-000000000004")
    created_profile = _artisan(ctx.user_id, tradition_id)
    app.dependency_overrides[get_security_context] = lambda: ctx

    craft_repo.get_artisan_by_user_id = AsyncMock(return_value=None)
    craft_repo.get_tradition = AsyncMock(
        return_value=CraftTradition(
            id=tradition_id,
            name="Sikalnayakanpet Kalamkari",
            code="sikalnayakanpet_kalamkari",
        )
    )
    craft_repo.create_artisan = AsyncMock(return_value=created_profile)

    deed = ConsentDeed(
        artisan_id=created_profile.id,
        access_scope=AccessScope.RESEARCH_ONLY,
        usage_rights=UsageRights.CUSTOM_TERMS,
        allows_ai_processing=False,
        allows_evaluation_use=True,
    )
    consent_repo.create_deed = AsyncMock(return_value=deed)
    consent_repo.get_deed = AsyncMock(return_value=deed)
    revoked_deed = deed.revoke()
    consent_repo.revoke_deed = AsyncMock(return_value=revoked_deed)

    r_create = client.post(
        "/v1/consent/deeds",
        json={
            "access_scope": "RESEARCH_ONLY",
            "usage_rights": "CUSTOM_TERMS",
            "allows_ai_processing": False,
            "allows_evaluation_use": True,
            "affirmative_consent_confirmed": True,
            "tradition_id": str(tradition_id),
        },
    )
    assert r_create.status_code == status.HTTP_201_CREATED
    craft_repo.create_artisan.assert_awaited_once()

    craft_repo.get_artisan_by_user_id = AsyncMock(return_value=created_profile)
    r_revoke = client.post(f"/v1/consent/deeds/{deed.id}/revoke")
    assert r_revoke.status_code == status.HTTP_200_OK
    assert r_revoke.json()["is_revoked"] is True
    assert audit_repo.record_audit_event.await_count == 2
    assert audit_repo.record_audit_event.await_args.kwargs["action_type"] == "CONSENT_DEED_REVOKED"
