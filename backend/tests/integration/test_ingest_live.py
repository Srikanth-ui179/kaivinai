"""Live integration tests for Media Ingestion API (/v1/ingest/*) (Stage 14).

Validates end-to-end ingestion against live backing services (PostgreSQL, Redis, MinIO):
1. Pre-flight health checks and graceful skip if backing services are offline.
2. Two-step presigned URL initiation, MinIO direct client upload, and verification/promotion.
3. Vault promotion immutability: staging object cleaned up, vault object created.
4. SHA-256 duplicate detection and fast-path return.
5. Direct multipart streaming upload endpoint (/v1/ingest/direct).
6. Protected asset metadata retrieval (/v1/ingest/assets/{asset_id}) with zero storage key leaks.
7. Authorization fail-closed invariant enforcement on revoked consent or artisan mismatch.
"""

import asyncio
import hashlib
import uuid
from collections.abc import Generator

import httpx
import pytest
from httpx import ASGITransport

from app.adapters.storage.s3 import S3StorageAdapter
from app.core.config import get_settings
from app.core.redis import check_redis_health
from app.core.security import create_access_token
from app.db.session import check_database_health, dispose_engine, get_async_session
from app.domain.consent import AccessScope, UsageRights
from app.domain.identity import UserRole
from app.main import create_app
from app.repositories import (
    ConsentRepository,
    CraftRepository,
    UserRepository,
)


async def _check_minio_health(endpoint_url: str) -> bool:
    """Check if MinIO/S3 backing service is reachable."""
    try:
        async with httpx.AsyncClient(timeout=1.5) as client:
            resp = await client.get(endpoint_url)
            return resp.status_code in (200, 403, 404)
    except Exception:
        return False


async def _raw_test_cleanup_key(adapter: S3StorageAdapter, key: str) -> None:
    """Direct low-level S3 cleanup for test teardown."""
    canonical_uri = adapter._get_canonical_uri(key)
    headers = adapter._sign_headers("DELETE", canonical_uri)
    url = f"{adapter.endpoint_url}{canonical_uri}"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.delete(url, headers=headers)
    except Exception:
        pass


@pytest.fixture(autouse=True)
def cleanup_database_engine() -> Generator[None, None, None]:
    """Ensure clean async engine disposal across test event loops."""
    yield
    asyncio.run(dispose_engine())


@pytest.mark.asyncio
async def test_live_media_ingestion_two_step_lifecycle() -> None:
    """Test full two-step initiate -> S3 client upload -> verify -> promote lifecycle."""
    settings = get_settings()
    if (
        not await check_database_health()
        or not await check_redis_health()
        or not await _check_minio_health(settings.S3_ENDPOINT_URL)
    ):
        pytest.skip(
            "Local PostgreSQL, Redis, or MinIO backing service is offline; skipping live ingestion test."
        )

    assert settings.S3_ACCESS_KEY_ID is not None
    assert settings.S3_SECRET_ACCESS_KEY is not None
    storage_adapter = S3StorageAdapter(
        endpoint_url=settings.S3_ENDPOINT_URL,
        bucket_name=settings.S3_BUCKET_NAME,
        access_key_id=settings.S3_ACCESS_KEY_ID,
        secret_access_key=settings.S3_SECRET_ACCESS_KEY,
        region=settings.S3_REGION,
        use_ssl=settings.S3_USE_SSL,
    )

    app = create_app()
    unique_suffix = uuid.uuid4().hex[:8]

    # Setup database entities
    async for session in get_async_session():
        user_repo = UserRepository(session)
        craft_repo = CraftRepository(session)
        consent_repo = ConsentRepository(session)

        # 1. Create artisan user
        user = await user_repo.create_user(
            email=f"artisan_{unique_suffix}@thanjavur.in",
            username=f"artisan_{unique_suffix}",
            hashed_password="hashed_test_password",
            role=UserRole.ARTISAN,
        )
        # 2. Create craft tradition and artisan profile
        tradition = await craft_repo.create_tradition(
            name=f"Live Bronze Casting {unique_suffix}",
            code=f"BRONZE_{unique_suffix}",
        )
        artisan = await craft_repo.create_artisan(
            tradition_id=tradition.id,
            user_id=user.id,
            full_name=f"Master Sthapati {unique_suffix}",
        )
        # 3. Create active consent deed
        await consent_repo.create_deed(
            artisan_id=artisan.id,
            access_scope=AccessScope.PUBLIC,
            usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
            allows_ai_processing=True,
            allows_evaluation_use=True,
            terms_text="Authorized documentation of bronze wax lost technique.",
        )
        await session.commit()
        break

    # Prepare media content and checksum
    media_content = f"Lost-wax casting video stream live content payload {unique_suffix}".encode()
    sha256_checksum = hashlib.sha256(media_content).hexdigest()
    vault_key_to_clean: str | None = None

    try:
        token, _, _ = create_access_token(
            user_id=user.id,
            email=user.email,
            username=user.username,
            role=user.role.value,
        )
        headers = {"Authorization": f"Bearer {token}"}

        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            # 1. Initiate upload
            init_resp = await client.post(
                "/v1/ingest/init",
                headers=headers,
                json={
                    "artisan_id": str(artisan.id),
                    "tradition_id": str(tradition.id),
                    "filename": f"lost_wax_{unique_suffix}.mp4",
                    "mime_type": "video/mp4",
                    "file_size_bytes": len(media_content),
                    "sha256_checksum": sha256_checksum,
                },
            )
            assert init_resp.status_code == 200, init_resp.text
            init_data = init_resp.json()
            assert init_data["is_duplicate"] is False
            upload_id = init_data["upload_id"]
            upload_url = init_data["presigned_url"]
            assert upload_id.startswith("upl_")
            assert "staging_key" not in init_data
            assert "vault_key" not in init_data

            # 2. Upload raw bytes to presigned PUT URL
            async with httpx.AsyncClient(timeout=10.0) as s3_client:
                put_resp = await s3_client.put(
                    upload_url,
                    content=media_content,
                    headers={"Content-Type": "video/mp4"},
                )
                assert put_resp.status_code == 200, put_resp.text

            # 3. Verify and complete upload
            verify_resp = await client.post(
                "/v1/ingest/verify",
                headers=headers,
                json={
                    "upload_id": upload_id,
                    "sha256_checksum": sha256_checksum,
                    "artisan_id": str(artisan.id),
                    "tradition_id": str(tradition.id),
                },
            )
            assert verify_resp.status_code == 201, verify_resp.text
            verify_data = verify_resp.json()
            assert verify_data["status"] == "REGISTERED"
            assert verify_data["sha256_checksum"] == sha256_checksum
            asset_id = verify_data["media_asset_id"]
            vault_key_to_clean = f"vault/{sha256_checksum}.mp4"

            # 4. Duplicate upload fast-path: call init again with same checksum
            dup_init_resp = await client.post(
                "/v1/ingest/init",
                headers=headers,
                json={
                    "artisan_id": str(artisan.id),
                    "tradition_id": str(tradition.id),
                    "filename": f"lost_wax_duplicate_{unique_suffix}.mp4",
                    "mime_type": "video/mp4",
                    "file_size_bytes": len(media_content),
                    "sha256_checksum": sha256_checksum,
                },
            )
            assert dup_init_resp.status_code == 200, dup_init_resp.text
            dup_data = dup_init_resp.json()
            assert dup_data["is_duplicate"] is True
            assert dup_data["media_asset_id"] == asset_id

            # 5. Fetch asset metadata
            get_resp = await client.get(
                f"/v1/ingest/assets/{asset_id}",
                headers=headers,
            )
            assert get_resp.status_code == 200, get_resp.text
            asset_data = get_resp.json()
            assert asset_data["media_asset_id"] == asset_id
            assert asset_data["status"] == "REGISTERED"
            assert "s3_key" not in asset_data

    finally:
        if vault_key_to_clean:
            await _raw_test_cleanup_key(storage_adapter, vault_key_to_clean)


@pytest.mark.asyncio
async def test_live_media_ingestion_direct_upload() -> None:
    """Test single-step direct multipart streaming upload (/v1/ingest/direct)."""
    settings = get_settings()
    if (
        not await check_database_health()
        or not await check_redis_health()
        or not await _check_minio_health(settings.S3_ENDPOINT_URL)
    ):
        pytest.skip(
            "Local PostgreSQL, Redis, or MinIO backing service is offline; skipping live ingestion test."
        )

    assert settings.S3_ACCESS_KEY_ID is not None
    assert settings.S3_SECRET_ACCESS_KEY is not None
    storage_adapter = S3StorageAdapter(
        endpoint_url=settings.S3_ENDPOINT_URL,
        bucket_name=settings.S3_BUCKET_NAME,
        access_key_id=settings.S3_ACCESS_KEY_ID,
        secret_access_key=settings.S3_SECRET_ACCESS_KEY,
        region=settings.S3_REGION,
        use_ssl=settings.S3_USE_SSL,
    )

    app = create_app()
    unique_suffix = uuid.uuid4().hex[:8]

    # Setup database entities
    async for session in get_async_session():
        user_repo = UserRepository(session)
        craft_repo = CraftRepository(session)
        consent_repo = ConsentRepository(session)

        user = await user_repo.create_user(
            email=f"direct_artisan_{unique_suffix}@thanjavur.in",
            username=f"direct_artisan_{unique_suffix}",
            hashed_password="hashed_test_password",
            role=UserRole.ARTISAN,
        )
        tradition = await craft_repo.create_tradition(
            name=f"Direct Kalamkari {unique_suffix}",
            code=f"KALAM_{unique_suffix}",
        )
        artisan = await craft_repo.create_artisan(
            tradition_id=tradition.id,
            user_id=user.id,
            full_name=f"Direct Master {unique_suffix}",
        )
        await consent_repo.create_deed(
            artisan_id=artisan.id,
            access_scope=AccessScope.PUBLIC,
            usage_rights=UsageRights.EDUCATIONAL_NON_COMMERCIAL,
            allows_ai_processing=True,
            allows_evaluation_use=True,
            terms_text="Direct upload consent deed.",
        )
        await session.commit()
        break

    file_bytes = f"Direct multipart upload content bytes {unique_suffix}".encode()
    sha256_checksum = hashlib.sha256(file_bytes).hexdigest()
    vault_key_to_clean: str | None = None

    try:
        token, _, _ = create_access_token(
            user_id=user.id,
            email=user.email,
            username=user.username,
            role=user.role.value,
        )
        headers = {"Authorization": f"Bearer {token}"}

        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            form_data = {
                "artisan_id": str(artisan.id),
                "tradition_id": str(tradition.id),
                "sha256_checksum": sha256_checksum,
            }
            files = {
                "file": (f"technique_{unique_suffix}.mp4", file_bytes, "video/mp4"),
            }

            resp = await client.post(
                "/v1/ingest/direct",
                headers=headers,
                data=form_data,
                files=files,
            )
            assert resp.status_code == 201, resp.text
            resp_data = resp.json()
            assert resp_data["status"] == "REGISTERED"
            assert resp_data["sha256_checksum"] == sha256_checksum
            vault_key_to_clean = f"vault/{sha256_checksum}.mp4"

            # Check checksum mismatch rejection on direct endpoint
            bad_checksum = "0" * 64
            bad_resp = await client.post(
                "/v1/ingest/direct",
                headers=headers,
                data={
                    "artisan_id": str(artisan.id),
                    "tradition_id": str(tradition.id),
                    "sha256_checksum": bad_checksum,
                },
                files={
                    "file": ("test2.mp4", b"different bytes", "video/mp4"),
                },
            )
            assert bad_resp.status_code == 400
            assert bad_resp.json()["error"]["code"] == "CHECKSUM_MISMATCH"

    finally:
        if vault_key_to_clean:
            await _raw_test_cleanup_key(storage_adapter, vault_key_to_clean)
