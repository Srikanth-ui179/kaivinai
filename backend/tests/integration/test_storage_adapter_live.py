"""Live Integration Tests for S3StorageAdapter against running MinIO container.

Verifies end-to-end S3-compatible object storage operations:
1. Direct asynchronous PUT, HEAD, GET, and DELETE operations.
2. Direct client upload via Pre-signed PUT URL using httpx.
3. Secure media streaming/download via Pre-signed GET URL using httpx.
4. Staging-to-Vault promotion with SHA-256 verification and staging cleanup.
"""

import asyncio
import hashlib
import uuid

import httpx
import pytest

from app.adapters.storage import (
    ObjectNotFoundError,
    S3StorageAdapter,
    StorageImmutableObjectError,
    StorageIntegrityError,
    build_staging_key,
    build_vault_key,
)
from app.core.config import get_settings


async def _raw_test_cleanup_key(adapter: S3StorageAdapter, key: str) -> None:
    """Direct low-level HTTP DELETE for test harness teardown only, bypassing application adapter."""
    canonical_uri = adapter._get_canonical_uri(key)
    headers = adapter._sign_headers("DELETE", canonical_uri)
    url = f"{adapter.endpoint_url}{canonical_uri}"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.delete(url, headers=headers)
    except httpx.RequestError:
        pass


@pytest.fixture
def live_storage_adapter() -> S3StorageAdapter:
    """Fixture providing S3StorageAdapter configured for local development MinIO stack."""
    settings = get_settings()
    try:
        with httpx.Client(timeout=1.0) as client:
            client.get(settings.S3_ENDPOINT_URL)
    except httpx.RequestError:
        pytest.skip(
            f"Local MinIO/S3 backing service is offline at {settings.S3_ENDPOINT_URL}; "
            "skipping live storage test."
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


@pytest.mark.asyncio
async def test_live_put_head_get_delete_cycle(live_storage_adapter: S3StorageAdapter) -> None:
    """Verify live asynchronous PUT, HEAD, GET, and DELETE against MinIO."""
    test_key = f"test/live_cycle_{uuid.uuid4().hex[:8]}.txt"
    payload = b"Live storage test payload for Kaivinai Stage 11."
    expected_sha256 = hashlib.sha256(payload).hexdigest()

    try:
        # 1. PUT
        put_meta = await live_storage_adapter.put_object(
            key=test_key,
            data=payload,
            content_type="text/plain",
        )
        assert put_meta.key == test_key
        assert put_meta.content_length == len(payload)
        assert put_meta.sha256_checksum == expected_sha256

        # 2. HEAD
        head_meta = await live_storage_adapter.head_object(key=test_key)
        assert head_meta is not None
        assert head_meta.content_length == len(payload)
        assert head_meta.content_type == "text/plain"

        # 3. GET
        obj = await live_storage_adapter.get_object(key=test_key)
        assert obj.content == payload
        assert obj.metadata.sha256_checksum == expected_sha256

        # 4. DELETE
        deleted = await live_storage_adapter.delete_object(key=test_key)
        assert deleted is True

        # 5. Verify deletion
        assert await live_storage_adapter.head_object(key=test_key) is None
        with pytest.raises(ObjectNotFoundError):
            await live_storage_adapter.get_object(key=test_key)

    finally:
        await live_storage_adapter.delete_object(key=test_key)


@pytest.mark.asyncio
async def test_live_presigned_put_and_get_http_flow(live_storage_adapter: S3StorageAdapter) -> None:
    """Verify client-direct upload via presigned PUT and subsequent access via presigned GET."""
    artisan_id = uuid.uuid4()
    staging_key = build_staging_key(artisan_id, "artisan_technique.raw")
    upload_bytes = b"Simulated raw artisanal video bytes for upload test."

    try:
        # 1. Generate Presigned PUT URL
        put_result = live_storage_adapter.generate_presigned_put_url(
            key=staging_key,
            content_type="application/octet-stream",
            expires_in_seconds=300,
        )

        # 2. Execute direct client upload using standard HTTP client (emulating Next.js client)
        async with httpx.AsyncClient() as client:
            put_resp = await client.put(
                put_result.url,
                content=upload_bytes,
                headers=put_result.headers,
            )
            assert put_resp.status_code in (200, 204), (
                f"PUT upload failed: {put_resp.status_code} {put_resp.text}"
            )

        # 3. Verify object now exists in storage
        head_meta = await live_storage_adapter.head_object(staging_key)
        assert head_meta is not None
        assert head_meta.content_length == len(upload_bytes)

        # 4. Generate Presigned GET URL
        get_result = live_storage_adapter.generate_presigned_get_url(
            key=staging_key,
            expires_in_seconds=300,
        )

        # 5. Execute secure playback/download using standard HTTP client
        async with httpx.AsyncClient() as client:
            get_resp = await client.get(
                get_result.url,
                headers=get_result.headers,
            )
            assert get_resp.status_code == 200, (
                f"GET streaming failed: {get_resp.status_code} {get_resp.text}"
            )
            assert get_resp.content == upload_bytes

    finally:
        await live_storage_adapter.delete_object(staging_key)


@pytest.mark.asyncio
async def test_live_staging_to_vault_promotion(live_storage_adapter: S3StorageAdapter) -> None:
    """Verify promotion from staging/ to master-vault/ with SHA-256 integrity check and staging purge."""
    artisan_id = uuid.uuid4()
    staging_key = build_staging_key(artisan_id, "master_craft.mp4")
    video_bytes = b"High-definition kalamkari master recording binary data."
    sha256 = hashlib.sha256(video_bytes).hexdigest()
    vault_key = build_vault_key(artisan_id, sha256, ext="mp4")

    try:
        # 1. Upload to staging
        await live_storage_adapter.put_object(
            key=staging_key,
            data=video_bytes,
            content_type="video/mp4",
        )

        # 2. Test promotion with mismatched hash fails closed
        with pytest.raises(StorageIntegrityError):
            await live_storage_adapter.promote_staging_to_vault(
                staging_key=staging_key,
                vault_key=vault_key,
                expected_sha256="c" * 64,  # mismatched hash
            )

        # Staging file must still exist after failed promotion
        assert await live_storage_adapter.head_object(staging_key) is not None
        # Vault file must not have been created
        assert await live_storage_adapter.head_object(vault_key) is None

        # 3. Promote with matching hash succeeds
        vault_meta = await live_storage_adapter.promote_staging_to_vault(
            staging_key=staging_key,
            vault_key=vault_key,
            expected_sha256=sha256,
        )
        assert vault_meta.key == vault_key
        assert vault_meta.content_length == len(video_bytes)

        # 4. Verify vault object exists and staging object was purged
        vault_obj = await live_storage_adapter.get_object(vault_key)
        assert vault_obj.content == video_bytes
        assert await live_storage_adapter.head_object(staging_key) is None

        # 5. Duplicate promotion prevention: re-uploading staging and attempting duplicate promotion fails
        await live_storage_adapter.put_object(
            key=staging_key,
            data=video_bytes,
            content_type="video/mp4",
        )
        with pytest.raises(StorageImmutableObjectError):
            await live_storage_adapter.promote_staging_to_vault(
                staging_key=staging_key,
                vault_key=vault_key,
                expected_sha256=sha256,
            )

        # 6. Direct overwrite of existing vault object via put_object is blocked
        with pytest.raises(StorageImmutableObjectError):
            await live_storage_adapter.put_object(
                key=vault_key,
                data=b"Tampered payload",
                content_type="video/mp4",
            )

        # 7. Presigned PUT to vault namespace is blocked
        with pytest.raises(StorageImmutableObjectError):
            live_storage_adapter.generate_presigned_put_url(key=vault_key)

        # 8. Deletion of vault object is strictly blocked
        with pytest.raises(StorageImmutableObjectError):
            await live_storage_adapter.delete_object(vault_key)

        # 9. Invariant: Existing vault object preserved completely after all rejected attempts
        persisted_obj = await live_storage_adapter.get_object(vault_key)
        assert persisted_obj.content == video_bytes
        assert persisted_obj.metadata.sha256_checksum == sha256

    finally:
        await live_storage_adapter.delete_object(staging_key)
        await _raw_test_cleanup_key(live_storage_adapter, vault_key)


@pytest.mark.asyncio
async def test_live_concurrent_duplicate_promotions_identical_content(
    live_storage_adapter: S3StorageAdapter,
) -> None:
    """Adversarial Invariant: Concurrent promotions of identical content must not race or overwrite.

    Simulates multiple parallel workers simultaneously promoting the same asset.
    Exactly one must succeed; the other must receive StorageImmutableObjectError
    via atomic conditional write (If-None-Match: *) rejection.
    """
    artisan_id = uuid.uuid4()
    content = b"Artisanal bronze casting technique recording."
    sha256 = hashlib.sha256(content).hexdigest()
    vault_key = build_vault_key(artisan_id, sha256, ext="mp4")

    staging_1 = build_staging_key(artisan_id, "upload_worker_1.mp4")
    staging_2 = build_staging_key(artisan_id, "upload_worker_2.mp4")

    try:
        # Upload both staging objects
        await live_storage_adapter.put_object(staging_1, content, "video/mp4")
        await live_storage_adapter.put_object(staging_2, content, "video/mp4")

        # Execute concurrent promotions
        results = await asyncio.gather(
            live_storage_adapter.promote_staging_to_vault(
                staging_1, vault_key, expected_sha256=sha256
            ),
            live_storage_adapter.promote_staging_to_vault(
                staging_2, vault_key, expected_sha256=sha256
            ),
            return_exceptions=True,
        )

        successes = [r for r in results if not isinstance(r, Exception)]
        failures = [r for r in results if isinstance(r, Exception)]

        # Invariant: Exactly one promotion succeeds
        assert len(successes) == 1, f"Expected exactly 1 success, got {len(successes)}"
        assert len(failures) == 1, f"Expected exactly 1 failure, got {len(failures)}"
        assert isinstance(failures[0], StorageImmutableObjectError)

        # Invariant: Vault object is intact and matches content
        vault_obj = await live_storage_adapter.get_object(vault_key)
        assert vault_obj.content == content
        assert vault_obj.metadata.sha256_checksum == sha256

    finally:
        await live_storage_adapter.delete_object(staging_1)
        await live_storage_adapter.delete_object(staging_2)
        await _raw_test_cleanup_key(live_storage_adapter, vault_key)


@pytest.mark.asyncio
async def test_live_concurrent_different_content_promotions_to_same_vault_key(
    live_storage_adapter: S3StorageAdapter,
) -> None:
    """Adversarial Invariant: Concurrent promotions of different content targeting the same vault key.

    Verifies that an atomic conditional create (If-None-Match: *) prevents race corruption:
    the losing concurrent write fails closed with StorageImmutableObjectError,
    and the winner's data is never overwritten or corrupted.
    """
    artisan_id = uuid.uuid4()
    content_a = b"First distinct artisanal video payload."
    content_b = b"Second distinct artisanal video payload."

    sha_a = hashlib.sha256(content_a).hexdigest()
    sha_b = hashlib.sha256(content_b).hexdigest()

    # Target key collision scenario
    vault_key = f"master-vault/{artisan_id}/collision_target.mp4"
    staging_a = build_staging_key(artisan_id, "artisan_a.mp4")
    staging_b = build_staging_key(artisan_id, "artisan_b.mp4")

    try:
        await live_storage_adapter.put_object(staging_a, content_a, "video/mp4")
        await live_storage_adapter.put_object(staging_b, content_b, "video/mp4")

        # Concurrent promotion race targeting the same vault key
        results = await asyncio.gather(
            live_storage_adapter.promote_staging_to_vault(
                staging_a, vault_key, expected_sha256=sha_a
            ),
            live_storage_adapter.promote_staging_to_vault(
                staging_b, vault_key, expected_sha256=sha_b
            ),
            return_exceptions=True,
        )

        successes = [r for r in results if not isinstance(r, Exception)]
        failures = [r for r in results if isinstance(r, Exception)]

        assert len(successes) == 1, f"Expected 1 winner, got {len(successes)}"
        assert len(failures) == 1, f"Expected 1 conflict rejection, got {len(failures)}"
        assert isinstance(failures[0], StorageImmutableObjectError)

        # Invariant: Target object matches whichever content won; was never corrupted
        vault_obj = await live_storage_adapter.get_object(vault_key)
        assert vault_obj.content in (content_a, content_b)

    finally:
        await live_storage_adapter.delete_object(staging_a)
        await live_storage_adapter.delete_object(staging_b)
        await _raw_test_cleanup_key(live_storage_adapter, vault_key)
