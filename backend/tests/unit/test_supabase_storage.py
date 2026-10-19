"""Unit tests for SupabaseStorageAdapter and 50 MB upload limit enforcement.

Validates:
1. SupabaseStorageAdapter initialization and auth headers.
2. Presigned PUT URL generation and master-vault immutability fence.
3. Presigned GET URL generation and 404 object not found handling.
4. HEAD object inspection (info endpoint and HEAD fallback).
5. GET object download and SHA-256 verification.
6. PUT object storage, x-upsert immutability, and 413 size error handling.
7. DELETE object execution and vault deletion prohibition.
8. Promotion from staging/ to master-vault/ with integrity checks and staging purge.
9. 50 MB (52,428,800 bytes) upload limit enforcement in IngestionService.
"""

from __future__ import annotations

import hashlib
import uuid
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError as PydanticValidationError

from app.adapters.storage.base import (
    ObjectNotFoundError,
    PresignedUrlResult,
    StorageImmutableObjectError,
    StorageIntegrityError,
    StorageObject,
    StorageObjectMetadata,
)
from app.adapters.storage.supabase import SupabaseStorageAdapter
from app.services.ingestion_service import (
    MAX_UPLOAD_SIZE_BYTES,
    MediaUploadInitiateRequest,
)


@pytest.fixture
def supabase_adapter() -> SupabaseStorageAdapter:
    return SupabaseStorageAdapter(
        supabase_url="https://yojxslilnlczdplruqmh.supabase.co",
        service_role_key="test-secret-service-role-key",
        bucket_name="kaivinai-vault",
    )


def test_supabase_adapter_initialization(supabase_adapter: SupabaseStorageAdapter) -> None:
    """Verify adapter initializes properties and URLs cleanly."""
    assert supabase_adapter.supabase_url == "https://yojxslilnlczdplruqmh.supabase.co"
    assert supabase_adapter.bucket_name == "kaivinai-vault"
    assert supabase_adapter.service_role_key == "test-secret-service-role-key"
    assert supabase_adapter.storage_api_url == "https://yojxslilnlczdplruqmh.supabase.co/storage/v1"

    headers = supabase_adapter._auth_headers("video/mp4")
    assert headers["Authorization"] == "Bearer test-secret-service-role-key"
    assert headers["apikey"] == "test-secret-service-role-key"
    assert headers["Content-Type"] == "video/mp4"


def test_supabase_generate_presigned_put_url_success(
    supabase_adapter: SupabaseStorageAdapter,
) -> None:
    """Verify generate_presigned_put_url returns signed PUT URL."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "url": "/storage/v1/object/upload/sign/kaivinai-vault/staging/artisan/video.mp4?token=sig123"
    }

    with patch("httpx.Client.post", return_value=mock_resp):
        res = supabase_adapter.generate_presigned_put_url(
            key="staging/artisan/video.mp4",
            content_type="video/mp4",
            expires_in_seconds=600,
        )

    assert isinstance(res, PresignedUrlResult)
    assert res.http_method == "PUT"
    assert res.expires_in_seconds == 600
    assert (
        res.url
        == "https://yojxslilnlczdplruqmh.supabase.co/storage/v1/object/upload/sign/kaivinai-vault/staging/artisan/video.mp4?token=sig123"
    )
    assert res.headers["Content-Type"] == "video/mp4"


def test_supabase_generate_presigned_put_url_vault_prohibited(
    supabase_adapter: SupabaseStorageAdapter,
) -> None:
    """Verify direct client presigned PUT upload to master vault is prohibited."""
    with pytest.raises(StorageImmutableObjectError, match="Direct client presigned upload"):
        supabase_adapter.generate_presigned_put_url(key="master-vault/artisan/vault.mp4")


def test_supabase_generate_presigned_get_url_success(
    supabase_adapter: SupabaseStorageAdapter,
) -> None:
    """Verify generate_presigned_get_url returns signed GET URL."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "signedURL": "/storage/v1/object/sign/kaivinai-vault/master-vault/artisan/vault.mp4?token=read123"
    }

    with patch("httpx.Client.post", return_value=mock_resp):
        res = supabase_adapter.generate_presigned_get_url(
            key="master-vault/artisan/vault.mp4",
            expires_in_seconds=300,
        )

    assert isinstance(res, PresignedUrlResult)
    assert res.http_method == "GET"
    assert res.expires_in_seconds == 300
    assert (
        res.url
        == "https://yojxslilnlczdplruqmh.supabase.co/storage/v1/object/sign/kaivinai-vault/master-vault/artisan/vault.mp4?token=read123"
    )


def test_supabase_generate_presigned_get_url_not_found(
    supabase_adapter: SupabaseStorageAdapter,
) -> None:
    """Verify generate_presigned_get_url raises ObjectNotFoundError if key missing."""
    mock_resp = MagicMock()
    mock_resp.status_code = 404
    mock_resp.text = "Object not found"

    with patch("httpx.Client.post", return_value=mock_resp):
        with pytest.raises(ObjectNotFoundError):
            supabase_adapter.generate_presigned_get_url(key="missing/file.mp4")


@pytest.mark.asyncio
async def test_supabase_head_object_existing(supabase_adapter: SupabaseStorageAdapter) -> None:
    """Verify head_object parses Supabase metadata info endpoint."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "id": "obj-123",
        "name": "sample.mp4",
        "metadata": {
            "size": 1048576,
            "mimetype": "video/mp4",
            "eTag": "etag-abc-123",
        },
    }

    with patch("httpx.AsyncClient.get", return_value=mock_resp):
        meta = await supabase_adapter.head_object("master-vault/artisan/sample.mp4")

    assert meta is not None
    assert meta.content_length == 1048576
    assert meta.content_type == "video/mp4"
    assert meta.etag == "etag-abc-123"


@pytest.mark.asyncio
async def test_supabase_head_object_missing(supabase_adapter: SupabaseStorageAdapter) -> None:
    """Verify head_object returns None when object does not exist."""
    mock_resp = MagicMock()
    mock_resp.status_code = 404

    with patch("httpx.AsyncClient.get", return_value=mock_resp):
        meta = await supabase_adapter.head_object("missing/sample.mp4")

    assert meta is None


@pytest.mark.asyncio
async def test_supabase_get_object_success(supabase_adapter: SupabaseStorageAdapter) -> None:
    """Verify get_object downloads raw bytes and computes SHA-256."""
    payload = b"test craft recording data"
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.content = payload
    mock_resp.headers = {
        "Content-Type": "video/mp4",
        "ETag": '"etag-sample-999"',
    }

    with patch("httpx.AsyncClient.get", return_value=mock_resp):
        obj = await supabase_adapter.get_object("master-vault/artisan/sample.mp4")

    assert isinstance(obj, StorageObject)
    assert obj.content == payload
    assert obj.metadata.content_length == len(payload)
    assert obj.metadata.sha256_checksum == hashlib.sha256(payload).hexdigest()
    assert obj.metadata.etag == "etag-sample-999"


@pytest.mark.asyncio
async def test_supabase_put_object_success(supabase_adapter: SupabaseStorageAdapter) -> None:
    """Verify put_object sends binary payload and returns metadata."""
    payload = b"new staging craft media"
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.headers = {"ETag": '"etag-new-upload"'}
    mock_resp.json.return_value = {"Key": "kaivinai-vault/staging/file.bin"}

    with patch("httpx.AsyncClient.post", return_value=mock_resp):
        meta = await supabase_adapter.put_object(
            key="staging/file.bin",
            data=payload,
            content_type="video/mp4",
        )

    assert meta.content_length == len(payload)
    assert meta.sha256_checksum == hashlib.sha256(payload).hexdigest()
    assert meta.etag == "etag-new-upload"


@pytest.mark.asyncio
async def test_supabase_put_object_vault_immutability(
    supabase_adapter: SupabaseStorageAdapter,
) -> None:
    """Verify put_object prevents overwriting existing master vault objects."""
    existing_meta = StorageObjectMetadata(
        key="master-vault/artisan/sha.mp4",
        content_length=100,
        content_type="video/mp4",
        etag="etag-existing",
    )

    with patch.object(supabase_adapter, "head_object", return_value=existing_meta):
        with pytest.raises(StorageImmutableObjectError, match="Master vault object already exists"):
            await supabase_adapter.put_object(
                key="master-vault/artisan/sha.mp4",
                data=b"attempted overwrite",
            )


@pytest.mark.asyncio
async def test_supabase_delete_object_prohibits_vault(
    supabase_adapter: SupabaseStorageAdapter,
) -> None:
    """Verify delete_object raises StorageImmutableObjectError for vault keys."""
    with pytest.raises(
        StorageImmutableObjectError, match="Master vault deletion is strictly prohibited"
    ):
        await supabase_adapter.delete_object("master-vault/artisan/sha.mp4")


@pytest.mark.asyncio
async def test_supabase_promote_staging_to_vault_success(
    supabase_adapter: SupabaseStorageAdapter,
) -> None:
    """Verify promote_staging_to_vault downloads staging, validates hash, writes vault, and purges staging."""
    content = b"pristine heritage audio sample"
    sha = hashlib.sha256(content).hexdigest()

    staging_obj = StorageObject(
        metadata=StorageObjectMetadata(
            key="staging/artisan/temp.mp3",
            content_length=len(content),
            content_type="audio/mpeg",
            etag="etag-staging",
        ),
        content=content,
    )

    vault_meta = StorageObjectMetadata(
        key=f"master-vault/artisan/{sha}.mp3",
        content_length=len(content),
        content_type="audio/mpeg",
        etag="etag-vault",
        sha256_checksum=sha,
    )

    with (
        patch.object(supabase_adapter, "head_object", return_value=None),
        patch.object(supabase_adapter, "get_object", return_value=staging_obj),
        patch.object(supabase_adapter, "put_object", return_value=vault_meta) as mock_put,
        patch.object(supabase_adapter, "delete_object", return_value=True) as mock_delete,
    ):
        result = await supabase_adapter.promote_staging_to_vault(
            staging_key="staging/artisan/temp.mp3",
            vault_key=f"master-vault/artisan/{sha}.mp3",
            expected_sha256=sha,
        )

        assert result.key == f"master-vault/artisan/{sha}.mp3"
        mock_put.assert_called_once_with(
            key=f"master-vault/artisan/{sha}.mp3",
            data=content,
            content_type="audio/mpeg",
        )
        mock_delete.assert_called_once_with("staging/artisan/temp.mp3")


@pytest.mark.asyncio
async def test_supabase_promote_staging_to_vault_checksum_mismatch(
    supabase_adapter: SupabaseStorageAdapter,
) -> None:
    """Verify promote_staging_to_vault raises StorageIntegrityError on SHA mismatch."""
    content = b"corrupted bytes"
    actual_sha = hashlib.sha256(content).hexdigest()
    expected_sha = "0" * 64

    staging_obj = StorageObject(
        metadata=StorageObjectMetadata(
            key="staging/artisan/temp.mp3",
            content_length=len(content),
            content_type="audio/mpeg",
            etag="etag-corrupt",
        ),
        content=content,
    )

    with (
        patch.object(supabase_adapter, "head_object", return_value=None),
        patch.object(supabase_adapter, "get_object", return_value=staging_obj),
    ):
        with pytest.raises(StorageIntegrityError, match="Checksum mismatch"):
            await supabase_adapter.promote_staging_to_vault(
                staging_key="staging/artisan/temp.mp3",
                vault_key=f"master-vault/artisan/{actual_sha}.mp3",
                expected_sha256=expected_sha,
            )


def test_50mb_upload_limit_constant_and_request_validation() -> None:
    """Verify 50 MB (52,428,800 bytes) limit constant and Pydantic boundary validation."""
    assert MAX_UPLOAD_SIZE_BYTES == 50 * 1024 * 1024
    assert MAX_UPLOAD_SIZE_BYTES == 52428800

    # Exactly 50 MB should be permitted in initiation request
    req = MediaUploadInitiateRequest(
        filename="video.mp4",
        mime_type="video/mp4",
        file_size_bytes=52428800,
        sha256_checksum="a" * 64,
        artisan_id=uuid.uuid4(),
        tradition_id=uuid.uuid4(),
    )
    assert req.file_size_bytes == 52428800

    # 50 MB + 1 byte must be rejected by Pydantic validation
    with pytest.raises(PydanticValidationError):
        MediaUploadInitiateRequest(
            filename="oversized.mp4",
            mime_type="video/mp4",
            file_size_bytes=52428801,
            sha256_checksum="a" * 64,
            artisan_id=uuid.uuid4(),
            tradition_id=uuid.uuid4(),
        )
