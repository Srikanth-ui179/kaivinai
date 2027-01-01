"""Supabase Storage Adapter implementing direct REST API client.

Fulfills Phase 12 Security & Governance and Phase 14 Stage 11 requirements:
- Implements StorageAdapter interface for native Supabase Storage v1.
- Supports time-limited signed upload and download URLs.
- Asynchronous HEAD, GET, PUT, and DELETE operations via httpx.
- Promotion from staging/ to master-vault/ with whole-file SHA-256 verification.
- Enforces master-vault immutability (overwrites and deletions prohibited).
- Uses server-side service-role key exclusively; secrets are never leaked.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime
from typing import Any

import httpx

from app.adapters.storage.base import (
    ObjectNotFoundError,
    PresignedUrlResult,
    StorageAdapter,
    StorageError,
    StorageImmutableObjectError,
    StorageIntegrityError,
    StorageObject,
    StorageObjectMetadata,
)
from app.adapters.storage.s3 import VAULT_PREFIX

logger = logging.getLogger(__name__)


class SupabaseStorageAdapter(StorageAdapter):
    """Asynchronous Supabase Storage adapter communicating via standard Storage v1 REST API."""

    def __init__(
        self,
        supabase_url: str,
        service_role_key: str,
        bucket_name: str = "kaivinai-vault",
        default_put_ttl_seconds: int = 900,
        default_get_ttl_seconds: int = 300,
    ) -> None:
        self.supabase_url = supabase_url.rstrip("/")
        self.service_role_key = service_role_key
        self.bucket_name = bucket_name
        self.default_put_ttl_seconds = default_put_ttl_seconds
        self.default_get_ttl_seconds = default_get_ttl_seconds
        self.storage_api_url = f"{self.supabase_url}/storage/v1"

    def _auth_headers(self, content_type: str | None = None) -> dict[str, str]:
        """Construct server-side authenticated headers using service-role credentials."""
        headers: dict[str, str] = {
            "Authorization": f"Bearer {self.service_role_key}",
            "apikey": self.service_role_key,
        }
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def generate_presigned_put_url(
        self,
        key: str,
        content_type: str = "application/octet-stream",
        expires_in_seconds: int = 900,
    ) -> PresignedUrlResult:
        """Generate a time-limited signed PUT URL for direct client upload into staging."""
        clean_key = key.lstrip("/")
        if clean_key.startswith(VAULT_PREFIX):
            raise StorageImmutableObjectError(
                f"Direct client presigned upload to master vault is prohibited: {key}",
                details={"key": key},
            )
        ttl = expires_in_seconds or self.default_put_ttl_seconds
        url = f"{self.storage_api_url}/object/upload/sign/{self.bucket_name}/{clean_key}"
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(
                    url,
                    headers=self._auth_headers("application/json"),
                )
                if resp.status_code not in (200, 201):
                    raise StorageError(
                        f"Supabase generate_presigned_put_url failed with status {resp.status_code}: {resp.text}",
                        details={"status": resp.status_code, "key": key},
                    )
                data = resp.json()
                signed_path = (
                    data.get("url") or data.get("signedUrl") or data.get("signedURL") or ""
                )
                if not signed_path:
                    raise StorageError(
                        "Supabase sign upload response missing 'url' field", details=data
                    )
                full_url = (
                    signed_path
                    if signed_path.startswith("http")
                    else f"{self.supabase_url}{signed_path if signed_path.startswith('/') else '/' + signed_path}"
                )
                return PresignedUrlResult(
                    url=full_url,
                    expires_in_seconds=ttl,
                    http_method="PUT",
                    headers={"Content-Type": content_type},
                )
        except httpx.RequestError as exc:
            raise StorageError(
                f"Connection error requesting Supabase upload signed URL: {exc}",
                details={"key": key},
            ) from exc

    def generate_presigned_get_url(
        self,
        key: str,
        expires_in_seconds: int = 300,
        response_content_disposition: str | None = None,
    ) -> PresignedUrlResult:
        """Generate a time-limited signed GET URL for media streaming or download."""
        clean_key = key.lstrip("/")
        ttl = expires_in_seconds or self.default_get_ttl_seconds
        url = f"{self.storage_api_url}/object/sign/{self.bucket_name}/{clean_key}"
        payload: dict[str, Any] = {"expiresIn": ttl}
        if response_content_disposition:
            payload["download"] = True
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(
                    url,
                    json=payload,
                    headers=self._auth_headers("application/json"),
                )
                if resp.status_code == 404:
                    raise ObjectNotFoundError(
                        f"Object not found in storage: {key}", details={"key": key}
                    )
                if resp.status_code not in (200, 201):
                    raise StorageError(
                        f"Supabase generate_presigned_get_url failed with status {resp.status_code}: {resp.text}",
                        details={"status": resp.status_code, "key": key},
                    )
                data = resp.json()
                signed_path = (
                    data.get("signedURL") or data.get("signedUrl") or data.get("url") or ""
                )
                if not signed_path:
                    raise StorageError(
                        "Supabase sign download response missing 'signedURL' field", details=data
                    )
                full_url = (
                    signed_path
                    if signed_path.startswith("http")
                    else f"{self.supabase_url}{signed_path if signed_path.startswith('/') else '/' + signed_path}"
                )
                return PresignedUrlResult(
                    url=full_url,
                    expires_in_seconds=ttl,
                    http_method="GET",
                    headers={},
                )
        except httpx.RequestError as exc:
            raise StorageError(
                f"Connection error requesting Supabase download signed URL: {exc}",
                details={"key": key},
            ) from exc

    async def head_object(self, key: str) -> StorageObjectMetadata | None:
        """Inspect object metadata in private bucket without downloading body. Returns None if absent."""
        clean_key = key.lstrip("/")
        info_url = (
            f"{self.storage_api_url}/object/info/authenticated/{self.bucket_name}/{clean_key}"
        )
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(info_url, headers=self._auth_headers())
                if resp.status_code == 404:
                    return None
                if resp.status_code == 400 and (
                    "not found" in resp.text.lower() or "not_found" in resp.text.lower()
                ):
                    return None
                if resp.status_code in (200, 201):
                    data = resp.json()
                    meta = data.get("metadata", {})
                    content_length = int(meta.get("size") or data.get("size") or 0)
                    content_type = meta.get("mimetype") or "application/octet-stream"
                    etag = meta.get("eTag") or meta.get("etag") or data.get("id") or ""
                    return StorageObjectMetadata(
                        key=clean_key,
                        content_length=content_length,
                        content_type=content_type,
                        etag=str(etag).strip('"'),
                        last_modified=datetime.now(UTC),
                        sha256_checksum=None,
                    )

                # Fallback: HEAD /object/authenticated/{bucket}/{clean_key}
                head_url = (
                    f"{self.storage_api_url}/object/authenticated/{self.bucket_name}/{clean_key}"
                )
                head_resp = await client.head(head_url, headers=self._auth_headers())
                if head_resp.status_code == 404:
                    return None
                if head_resp.status_code in (200, 206):
                    return StorageObjectMetadata(
                        key=clean_key,
                        content_length=int(head_resp.headers.get("Content-Length", 0)),
                        content_type=head_resp.headers.get(
                            "Content-Type", "application/octet-stream"
                        ),
                        etag=head_resp.headers.get("ETag", "").strip('"'),
                        last_modified=datetime.now(UTC),
                        sha256_checksum=None,
                    )
                raise StorageError(
                    f"Supabase head_object failed with status {head_resp.status_code}: {head_resp.text}",
                    details={
                        "status": head_resp.status_code,
                        "info_status": resp.status_code,
                        "key": key,
                    },
                )
        except httpx.RequestError as exc:
            raise StorageError(
                f"Connection error during Supabase head_object: {exc}", details={"key": key}
            ) from exc

    async def get_object(self, key: str) -> StorageObject:
        """Download object body and metadata from private bucket. Raises ObjectNotFoundError if absent."""
        clean_key = key.lstrip("/")
        url = f"{self.storage_api_url}/object/authenticated/{self.bucket_name}/{clean_key}"
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(url, headers=self._auth_headers())
                if resp.status_code == 404:
                    raise ObjectNotFoundError(
                        f"Object not found in storage: {key}", details={"key": key}
                    )
                if resp.status_code not in (200, 206):
                    raise StorageError(
                        f"Supabase get_object failed with status {resp.status_code}: {resp.text}",
                        details={"status": resp.status_code, "key": key},
                    )
                content = resp.content
                sha256_hash = hashlib.sha256(content).hexdigest()
                etag = resp.headers.get("ETag", "").strip('"')
                content_type = resp.headers.get("Content-Type", "application/octet-stream")
                metadata = StorageObjectMetadata(
                    key=clean_key,
                    content_length=len(content),
                    content_type=content_type,
                    etag=etag,
                    last_modified=datetime.now(UTC),
                    sha256_checksum=sha256_hash,
                )
                return StorageObject(metadata=metadata, content=content)
        except httpx.RequestError as exc:
            raise StorageError(
                f"Connection error during Supabase get_object: {exc}", details={"key": key}
            ) from exc

    async def put_object(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> StorageObjectMetadata:
        """Store raw bytes directly into specified storage key with immutability guarantees."""
        clean_key = key.lstrip("/")
        if clean_key.startswith(VAULT_PREFIX):
            existing = await self.head_object(clean_key)
            if existing is not None:
                raise StorageImmutableObjectError(
                    f"Master vault object already exists at {key} and cannot be overwritten.",
                    details={"key": key},
                )

        url = f"{self.storage_api_url}/object/{self.bucket_name}/{clean_key}"
        headers = self._auth_headers(content_type)
        headers["x-upsert"] = "false"

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, content=data, headers=headers)
                if resp.status_code in (400, 409, 412) and (
                    "already exists" in resp.text.lower() or "duplicate" in resp.text.lower()
                ):
                    if clean_key.startswith(VAULT_PREFIX):
                        raise StorageImmutableObjectError(
                            f"Master vault object already exists at {key} and cannot be overwritten.",
                            details={"key": key, "status": resp.status_code},
                        )
                    raise StorageError(
                        f"Object already exists at {key}: {resp.text}",
                        details={"key": key, "status": resp.status_code},
                    )
                if resp.status_code == 413:
                    raise StorageError(
                        f"Payload too large: exceeds Supabase storage maximum upload limit: {resp.text}",
                        details={"key": key, "status": 413},
                    )
                if resp.status_code not in (200, 201):
                    raise StorageError(
                        f"Supabase put_object failed with status {resp.status_code}: {resp.text}",
                        details={"status": resp.status_code, "key": key},
                    )
                sha256_hash = hashlib.sha256(data).hexdigest()
                etag = resp.headers.get("ETag", "").strip('"')
                return StorageObjectMetadata(
                    key=clean_key,
                    content_length=len(data),
                    content_type=content_type,
                    etag=etag,
                    last_modified=datetime.now(UTC),
                    sha256_checksum=sha256_hash,
                )
        except httpx.RequestError as exc:
            raise StorageError(
                f"Connection error during Supabase put_object: {exc}", details={"key": key}
            ) from exc

    async def delete_object(self, key: str) -> bool:
        """Delete an object by key. Fails closed with StorageImmutableObjectError for vault keys."""
        clean_key = key.lstrip("/")
        if clean_key.startswith(VAULT_PREFIX):
            raise StorageImmutableObjectError(
                f"Master vault deletion is strictly prohibited: {key}",
                details={"key": key},
            )
        url = f"{self.storage_api_url}/object/{self.bucket_name}"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.request(
                    "DELETE",
                    url,
                    json={"prefixes": [clean_key]},
                    headers=self._auth_headers("application/json"),
                )
                if resp.status_code in (200, 204, 404):
                    return True
                # Fallback to direct DELETE /object/{bucket}/{key}
                single_url = f"{self.storage_api_url}/object/{self.bucket_name}/{clean_key}"
                resp2 = await client.delete(single_url, headers=self._auth_headers())
                return resp2.status_code in (200, 204, 404)
        except httpx.RequestError as exc:
            logger.warning("Connection error deleting Supabase object %s: %s", key, exc)
            return False

    async def promote_staging_to_vault(
        self,
        staging_key: str,
        vault_key: str,
        expected_sha256: str | None = None,
    ) -> StorageObjectMetadata:
        """Promote validated staging upload to master vault with checksum and immutability verification."""
        clean_staging = staging_key.lstrip("/")
        clean_vault = vault_key.lstrip("/")

        # 1. Fast-path check: does vault object already exist?
        existing_vault = await self.head_object(clean_vault)
        if existing_vault is not None:
            raise StorageImmutableObjectError(
                f"Master vault object already exists at {clean_vault} and cannot be overwritten.",
                details={"vault_key": clean_vault},
            )

        # 2. Download from staging to verify integrity
        staging_obj = await self.get_object(clean_staging)

        # 3. Verify whole-file SHA-256 digest
        actual_sha256 = hashlib.sha256(staging_obj.content).hexdigest()
        if expected_sha256:
            clean_expected = expected_sha256.strip().lower()
            if actual_sha256 != clean_expected:
                raise StorageIntegrityError(
                    f"Checksum mismatch promoting {staging_key}: "
                    f"expected {clean_expected}, computed {actual_sha256}",
                    details={
                        "staging_key": staging_key,
                        "expected_sha256": clean_expected,
                        "actual_sha256": actual_sha256,
                    },
                )

        # 4. Write to master vault with immutability protection
        vault_meta = await self.put_object(
            key=clean_vault,
            data=staging_obj.content,
            content_type=staging_obj.metadata.content_type,
        )

        # 5. Purge staging object
        try:
            await self.delete_object(clean_staging)
        except Exception as exc:
            logger.warning("Failed to purge staging key %s after promotion: %s", clean_staging, exc)

        return vault_meta
