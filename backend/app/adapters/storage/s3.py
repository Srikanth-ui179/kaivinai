"""S3-Compatible Object Storage Adapter implementing AWS SigV4 signing.

Provides secure, asynchronous object storage interactions for MinIO and AWS S3:
- Presigned PUT URL generation for client-direct uploads.
- Presigned GET URL generation for streaming and evidence delivery.
- Asynchronous HEAD, GET, PUT, and DELETE operations via httpx.
- Promotion from staging/ to master-vault/ with SHA-256 verification.
- Completely decoupled from external cloud SDKs using pure-Python SigV4.
"""

import hashlib
import hmac
import logging
import urllib.parse
import uuid
from datetime import UTC, datetime
from pathlib import Path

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

logger = logging.getLogger(__name__)

# Authoritative object storage prefixes
STAGING_PREFIX = "staging/"
VAULT_PREFIX = "master-vault/"
DERIVATIVES_PREFIX = "derivatives/"
EVALUATION_PREFIX = "evaluation/"


def _sign(key: bytes, msg: str) -> bytes:
    """Compute HMAC-SHA256 signature for message bytes."""
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _get_signature_key(key: str, date_stamp: str, region_name: str, service_name: str) -> bytes:
    """Derive AWS SigV4 4-stage signing key."""
    k_date = _sign(("AWS4" + key).encode("utf-8"), date_stamp)
    k_region = _sign(k_date, region_name)
    k_service = _sign(k_region, service_name)
    k_signing = _sign(k_service, "aws4_request")
    return k_signing


class S3StorageAdapter(StorageAdapter):
    """Asynchronous S3-compatible storage client implementing pure AWS SigV4 signing."""

    def __init__(
        self,
        endpoint_url: str,
        bucket_name: str,
        access_key_id: str,
        secret_access_key: str,
        region: str = "us-east-1",
        use_ssl: bool = False,
        default_put_ttl_seconds: int = 900,
        default_get_ttl_seconds: int = 300,
    ) -> None:
        self.endpoint_url = endpoint_url.rstrip("/")
        self.bucket_name = bucket_name
        self.access_key_id = access_key_id
        self.secret_access_key = secret_access_key
        self.region = region
        self.use_ssl = use_ssl
        self.default_put_ttl_seconds = default_put_ttl_seconds
        self.default_get_ttl_seconds = default_get_ttl_seconds

        parsed = urllib.parse.urlparse(self.endpoint_url)
        self.host = parsed.netloc

    @classmethod
    def from_settings(cls) -> "S3StorageAdapter":
        """Instantiate S3StorageAdapter using current application settings."""
        from app.core.config import get_settings

        settings = get_settings()
        if not settings.is_storage_configured:
            raise StorageError("Object storage vault is not configured in this environment.")
        assert settings.S3_ACCESS_KEY_ID is not None
        assert settings.S3_SECRET_ACCESS_KEY is not None
        return cls(
            endpoint_url=settings.S3_ENDPOINT_URL,
            bucket_name=settings.S3_BUCKET_NAME,
            access_key_id=settings.S3_ACCESS_KEY_ID,
            secret_access_key=settings.S3_SECRET_ACCESS_KEY,
            region=settings.S3_REGION,
            use_ssl=settings.S3_USE_SSL,
        )

    def _get_canonical_uri(self, key: str) -> str:
        """Construct URL-encoded canonical URI path for the bucket object."""
        clean_key = key.lstrip("/")
        # URL encode each segment of the path
        segments = [urllib.parse.quote(part, safe="-_.~") for part in clean_key.split("/")]
        encoded_key = "/".join(segments)
        return f"/{self.bucket_name}/{encoded_key}"

    def generate_presigned_put_url(
        self,
        key: str,
        content_type: str = "application/octet-stream",
        expires_in_seconds: int | None = None,
    ) -> PresignedUrlResult:
        """Generate a time-limited pre-signed PUT URL for direct client upload."""
        if key.startswith(VAULT_PREFIX):
            raise StorageImmutableObjectError(
                f"Direct client presigned upload to master vault is prohibited: {key}",
                details={"key": key},
            )
        ttl = expires_in_seconds or self.default_put_ttl_seconds
        return self._generate_presigned_url(
            http_method="PUT",
            key=key,
            expires_in_seconds=ttl,
            extra_query_params={},
            required_headers={"host": self.host},
        )

    def generate_presigned_get_url(
        self,
        key: str,
        expires_in_seconds: int | None = None,
        response_content_disposition: str | None = None,
    ) -> PresignedUrlResult:
        """Generate a time-limited pre-signed GET URL for secure media access/streaming."""
        ttl = expires_in_seconds or self.default_get_ttl_seconds
        extra_query_params: dict[str, str] = {}
        if response_content_disposition:
            extra_query_params["response-content-disposition"] = response_content_disposition

        return self._generate_presigned_url(
            http_method="GET",
            key=key,
            expires_in_seconds=ttl,
            extra_query_params=extra_query_params,
            required_headers={"host": self.host},
        )

    def _generate_presigned_url(
        self,
        http_method: str,
        key: str,
        expires_in_seconds: int,
        extra_query_params: dict[str, str],
        required_headers: dict[str, str],
    ) -> PresignedUrlResult:
        """Construct AWS SigV4 query-parameter signed presigned URL."""
        now = datetime.now(UTC)
        date_stamp = now.strftime("%Y%m%d")
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")

        canonical_uri = self._get_canonical_uri(key)
        credential_scope = f"{date_stamp}/{self.region}/s3/aws4_request"

        query_params: dict[str, str] = {
            "X-Amz-Algorithm": "AWS4-HMAC-SHA256",
            "X-Amz-Credential": f"{self.access_key_id}/{credential_scope}",
            "X-Amz-Date": amz_date,
            "X-Amz-Expires": str(expires_in_seconds),
            "X-Amz-SignedHeaders": "host",
        }
        query_params.update(extra_query_params)

        # Canonical query string must be sorted alphabetically by parameter name
        canonical_query_string = urllib.parse.urlencode(
            sorted(query_params.items()), quote_via=urllib.parse.quote
        )
        canonical_headers = f"host:{self.host}\n"
        signed_headers = "host"
        payload_hash = "UNSIGNED-PAYLOAD"

        canonical_request = (
            f"{http_method}\n"
            f"{canonical_uri}\n"
            f"{canonical_query_string}\n"
            f"{canonical_headers}\n"
            f"{signed_headers}\n"
            f"{payload_hash}"
        )

        canonical_request_hash = hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()

        string_to_sign = (
            f"AWS4-HMAC-SHA256\n{amz_date}\n{credential_scope}\n{canonical_request_hash}"
        )

        signing_key = _get_signature_key(self.secret_access_key, date_stamp, self.region, "s3")
        signature = hmac.new(
            signing_key, string_to_sign.encode("utf-8"), hashlib.sha256
        ).hexdigest()

        query_params["X-Amz-Signature"] = signature
        final_query_string = urllib.parse.urlencode(query_params, quote_via=urllib.parse.quote)

        full_url = f"{self.endpoint_url}{canonical_uri}?{final_query_string}"

        return PresignedUrlResult(
            url=full_url,
            expires_in_seconds=expires_in_seconds,
            http_method=http_method,
            headers=required_headers,
        )

    def _sign_headers(
        self,
        method: str,
        canonical_uri: str,
        payload: bytes = b"",
        extra_headers: dict[str, str] | None = None,
    ) -> dict[str, str]:
        """Generate AWS SigV4 headers for direct REST calls."""
        now = datetime.now(UTC)
        date_stamp = now.strftime("%Y%m%d")
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        payload_hash = hashlib.sha256(payload).hexdigest()

        headers: dict[str, str] = {
            "host": self.host,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": amz_date,
        }
        if extra_headers:
            for k, v in extra_headers.items():
                headers[k.lower()] = v

        sorted_headers = sorted(headers.items())
        canonical_headers = "".join(f"{k}:{v}\n" for k, v in sorted_headers)
        signed_headers = ";".join(k for k, _ in sorted_headers)

        canonical_request = (
            f"{method}\n{canonical_uri}\n\n{canonical_headers}\n{signed_headers}\n{payload_hash}"
        )

        canonical_request_hash = hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()
        credential_scope = f"{date_stamp}/{self.region}/s3/aws4_request"

        string_to_sign = (
            f"AWS4-HMAC-SHA256\n{amz_date}\n{credential_scope}\n{canonical_request_hash}"
        )

        signing_key = _get_signature_key(self.secret_access_key, date_stamp, self.region, "s3")
        signature = hmac.new(
            signing_key, string_to_sign.encode("utf-8"), hashlib.sha256
        ).hexdigest()

        auth_header = (
            f"AWS4-HMAC-SHA256 Credential={self.access_key_id}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        headers["authorization"] = auth_header
        return headers

    async def head_object(self, key: str) -> StorageObjectMetadata | None:
        """Retrieve object metadata without downloading object body."""
        canonical_uri = self._get_canonical_uri(key)
        headers = self._sign_headers("HEAD", canonical_uri)
        url = f"{self.endpoint_url}{canonical_uri}"

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.head(url, headers=headers)
                if resp.status_code == 404:
                    return None
                if resp.status_code != 200:
                    raise StorageError(
                        f"HEAD object failed with status {resp.status_code}: {resp.text}",
                        details={"status": resp.status_code, "key": key},
                    )

                content_len = int(resp.headers.get("content-length", "0"))
                content_type = resp.headers.get("content-type", "application/octet-stream")
                etag = resp.headers.get("etag", "").strip('"')

                return StorageObjectMetadata(
                    key=key,
                    content_length=content_len,
                    content_type=content_type,
                    etag=etag,
                    last_modified=datetime.now(UTC),
                )
        except httpx.RequestError as exc:
            raise StorageError(
                f"Storage connection error during HEAD: {exc}", details={"key": key}
            ) from exc

    async def get_object(self, key: str) -> StorageObject:
        """Download object body and metadata."""
        canonical_uri = self._get_canonical_uri(key)
        headers = self._sign_headers("GET", canonical_uri)
        url = f"{self.endpoint_url}{canonical_uri}"

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 404:
                    raise ObjectNotFoundError(
                        f"Storage object not found: {key}", details={"key": key}
                    )
                if resp.status_code != 200:
                    raise StorageError(
                        f"GET object failed with status {resp.status_code}: {resp.text}",
                        details={"status": resp.status_code, "key": key},
                    )

                content = resp.content
                content_len = len(content)
                content_type = resp.headers.get("content-type", "application/octet-stream")
                etag = resp.headers.get("etag", "").strip('"')
                sha256_hash = hashlib.sha256(content).hexdigest()

                metadata = StorageObjectMetadata(
                    key=key,
                    content_length=content_len,
                    content_type=content_type,
                    etag=etag,
                    last_modified=datetime.now(UTC),
                    sha256_checksum=sha256_hash,
                )
                return StorageObject(metadata=metadata, content=content)
        except httpx.RequestError as exc:
            raise StorageError(
                f"Storage connection error during GET: {exc}", details={"key": key}
            ) from exc

    async def put_object(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> StorageObjectMetadata:
        """Store raw bytes directly into the specified storage key.

        Direct writes to master-vault keys are prohibited. Master media must be validated
        and promoted via promote_staging_to_vault to guarantee checksum verification and
        atomic create-if-absent immutability.
        """
        if key.startswith(VAULT_PREFIX):
            raise StorageImmutableObjectError(
                f"Direct write to master vault via put_object is prohibited: {key}. "
                "Master media must be validated and promoted via promote_staging_to_vault.",
                details={"key": key},
            )

        canonical_uri = self._get_canonical_uri(key)
        extra_headers = {"content-type": content_type}
        headers = self._sign_headers(
            "PUT", canonical_uri, payload=data, extra_headers=extra_headers
        )
        url = f"{self.endpoint_url}{canonical_uri}"

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.put(url, content=data, headers=headers)
                if resp.status_code not in (200, 201):
                    raise StorageError(
                        f"PUT object failed with status {resp.status_code}: {resp.text}",
                        details={"status": resp.status_code, "key": key},
                    )

                etag = resp.headers.get("etag", "").strip('"')
                sha256_hash = hashlib.sha256(data).hexdigest()

                return StorageObjectMetadata(
                    key=key,
                    content_length=len(data),
                    content_type=content_type,
                    etag=etag,
                    last_modified=datetime.now(UTC),
                    sha256_checksum=sha256_hash,
                )
        except httpx.RequestError as exc:
            raise StorageError(
                f"Storage connection error during PUT: {exc}", details={"key": key}
            ) from exc

    async def delete_object(self, key: str) -> bool:
        """Delete an object by key.

        Master-vault objects are strictly immutable and cannot be deleted through this adapter.
        """
        if key.startswith(VAULT_PREFIX):
            raise StorageImmutableObjectError(
                f"Master vault object is immutable and cannot be deleted: {key}",
                details={"key": key},
            )

        canonical_uri = self._get_canonical_uri(key)
        headers = self._sign_headers("DELETE", canonical_uri)
        url = f"{self.endpoint_url}{canonical_uri}"

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.delete(url, headers=headers)
                # 204 or 404 both indicate object is not present
                if resp.status_code in (200, 204, 404):
                    return True
                raise StorageError(
                    f"DELETE object failed with status {resp.status_code}: {resp.text}",
                    details={"status": resp.status_code, "key": key},
                )
        except httpx.RequestError as exc:
            raise StorageError(
                f"Storage connection error during DELETE: {exc}", details={"key": key}
            ) from exc

    async def _atomic_put_vault_object(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> StorageObjectMetadata:
        """Store raw bytes into master-vault with atomic create-if-absent conditional semantics.

        Uses HTTP/S3 conditional write header If-None-Match: * to ensure that concurrent
        promotions or duplicate writes cannot overwrite an existing master-vault object.
        Precondition failures (HTTP 412) or conflicts (HTTP 409) fail closed as StorageImmutableObjectError.
        """
        canonical_uri = self._get_canonical_uri(key)
        extra_headers = {
            "content-type": content_type,
            "if-none-match": "*",
        }
        headers = self._sign_headers(
            "PUT", canonical_uri, payload=data, extra_headers=extra_headers
        )
        url = f"{self.endpoint_url}{canonical_uri}"

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.put(url, content=data, headers=headers)
                if resp.status_code in (412, 409):
                    raise StorageImmutableObjectError(
                        f"Master vault object already exists at {key} and cannot be overwritten (conditional write conflict).",
                        details={"key": key, "status": resp.status_code},
                    )
                if resp.status_code not in (200, 201):
                    raise StorageError(
                        f"PUT vault object failed with status {resp.status_code}: {resp.text}",
                        details={"status": resp.status_code, "key": key},
                    )

                etag = resp.headers.get("etag", "").strip('"')
                sha256_hash = hashlib.sha256(data).hexdigest()

                return StorageObjectMetadata(
                    key=key,
                    content_length=len(data),
                    content_type=content_type,
                    etag=etag,
                    last_modified=datetime.now(UTC),
                    sha256_checksum=sha256_hash,
                )
        except httpx.RequestError as exc:
            raise StorageError(
                f"Storage connection error during PUT vault object: {exc}", details={"key": key}
            ) from exc

    async def promote_staging_to_vault(
        self,
        staging_key: str,
        vault_key: str,
        expected_sha256: str | None = None,
    ) -> StorageObjectMetadata:
        """Promote validated staging upload to master vault and purge staging file.

        Guarantees master media immutability:
        1. Fast-path check: immediately checks if vault_key exists.
        2. Whole-file SHA-256 verification: staging content must match expected_sha256.
        3. Atomic create-if-absent: issues conditional PUT (If-None-Match: *) to eliminate
           check-then-write race conditions.
        4. Fails closed with StorageIntegrityError if checksum mismatches.
        5. Fails closed with StorageImmutableObjectError if target vault object already exists.
        6. Purges staging object only upon confirmed atomic placement.
        """
        if not vault_key.startswith(VAULT_PREFIX):
            raise ValueError(f"Target vault key must start with {VAULT_PREFIX}: {vault_key}")

        # 1. Early collision check (fast path)
        existing_vault = await self.head_object(vault_key)
        if existing_vault is not None:
            raise StorageImmutableObjectError(
                f"Master vault object already exists at {vault_key} and cannot be overwritten (duplicate promotion).",
                details={
                    "vault_key": vault_key,
                    "staging_key": staging_key,
                    "existing_size": existing_vault.content_length,
                },
            )

        # 2. Download from staging to verify integrity
        staging_obj = await self.get_object(staging_key)

        # 3. Verify whole-file SHA-256 digest
        actual_sha256 = (
            staging_obj.metadata.sha256_checksum or hashlib.sha256(staging_obj.content).hexdigest()
        )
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

        # 4. Atomic conditional write to master-vault (eliminates check-then-write race)
        vault_meta = await self._atomic_put_vault_object(
            key=vault_key,
            data=staging_obj.content,
            content_type=staging_obj.metadata.content_type,
        )

        # 5. Purge staging object
        try:
            await self.delete_object(staging_key)
        except StorageError as exc:
            logger.warning("Failed to purge staging key %s after promotion: %s", staging_key, exc)

        return vault_meta


def build_staging_key(artisan_id: uuid.UUID, filename: str) -> str:
    """Generate ephemeral staging object key with unique prefix and sanitized filename."""
    base_name = Path(filename).name or "upload.bin"
    safe_name = urllib.parse.quote(base_name, safe="-_.~")
    unique_id = uuid.uuid4().hex[:12]
    return f"{STAGING_PREFIX}{artisan_id}/{unique_id}_{safe_name}"


def build_vault_key(artisan_id: uuid.UUID, sha256_hash: str, ext: str = "bin") -> str:
    """Generate canonical protected master-vault key keyed by whole-file SHA-256."""
    clean_hash = sha256_hash.strip().lower()
    if len(clean_hash) != 64 or not all(c in "0123456789abcdef" for c in clean_hash):
        raise ValueError("Invalid SHA-256 hash for vault key: must be 64 hexadecimal characters.")
    clean_ext = Path(ext).name.lstrip(".").lower() or "bin"
    clean_ext = "".join(c for c in clean_ext if c.isalnum() or c in "-_")
    return f"{VAULT_PREFIX}{artisan_id}/{clean_hash}.{clean_ext}"


def build_derivative_key(asset_id: uuid.UUID, derivative_name: str) -> str:
    """Generate derivative storage key for normalized media or keyframes."""
    base_name = Path(derivative_name).name or "derivative.bin"
    safe_name = urllib.parse.quote(base_name, safe="-_.~")
    return f"{DERIVATIVES_PREFIX}{asset_id}/{safe_name}"
