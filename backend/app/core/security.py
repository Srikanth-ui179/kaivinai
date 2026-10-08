"""Core cryptographic security primitives.

Implements:
- Memory-hard password hashing and constant-time verification via scrypt (RFC 7914).
- Standard RFC 7519 / RFC 7515 compliant HS256 JWT token issuance and validation.
- Zero external C-dependencies, adhering to Phase 12 credential protection standards.
"""

import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid
from typing import Any, cast

from app.core.config import get_settings
from app.core.errors import AuthenticationError

# Scrypt Work Factors (RFC 7914 memory-hard KDF)
SCRYPT_N = 16384  # CPU/memory cost parameter (2^14)
SCRYPT_R = 8  # Block size parameter
SCRYPT_P = 1  # Parallelization parameter
SCRYPT_MAXMEM = 32 * 1024 * 1024  # 32 MB max memory limit
SCRYPT_SALT_BYTES = 16
SCRYPT_HASH_BYTES = 64


def hash_password(password: str) -> str:
    """Hash password using scrypt with a cryptographically secure random salt.

    Returns:
        Formatted string: $scrypt$n=16384,r=8,p=1$<salt_hex>$<hash_hex>
    """
    if not password:
        raise ValueError("Password cannot be empty.")
    salt = secrets.token_bytes(SCRYPT_SALT_BYTES)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        maxmem=SCRYPT_MAXMEM,
        dklen=SCRYPT_HASH_BYTES,
    )
    return f"$scrypt$n={SCRYPT_N},r={SCRYPT_R},p={SCRYPT_P}${salt.hex()}${derived.hex()}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify password against scrypt hash in constant time."""
    if not plain_password or not hashed_password:
        return False

    try:
        parts = hashed_password.split("$")
        # Format: ["", "scrypt", "n=16384,r=8,p=1", salt_hex, hash_hex]
        if len(parts) != 5 or parts[1] != "scrypt":
            return False

        # Parse parameters
        params_str = parts[2]
        params: dict[str, int] = {}
        for param in params_str.split(","):
            k, v = param.split("=")
            params[k] = int(v)

        n = params.get("n", SCRYPT_N)
        r = params.get("r", SCRYPT_R)
        p = params.get("p", SCRYPT_P)

        salt = bytes.fromhex(parts[3])
        expected_hash = bytes.fromhex(parts[4])

        derived = hashlib.scrypt(
            plain_password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            maxmem=SCRYPT_MAXMEM,
            dklen=len(expected_hash),
        )

        return hmac.compare_digest(derived, expected_hash)
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    """Encode bytes to URL-safe base64 without padding."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    """Decode URL-safe base64 string with optional padding."""
    rem = len(data) % 4
    if rem > 0:
        data += "=" * (4 - rem)
    return base64.urlsafe_b64decode(data.encode("ascii"))


def create_jwt_token(
    payload: dict[str, Any],
    secret_key: str | None = None,
    algorithm: str | None = None,
) -> str:
    """Create a standard RFC 7519 HS256 signed JSON Web Token."""
    settings = get_settings()
    key = (secret_key or settings.SECRET_KEY).encode("utf-8")
    alg = algorithm or settings.JWT_ALGORITHM

    if alg != "HS256":
        raise ValueError(f"Unsupported JWT algorithm: {alg}. Only HS256 is supported.")

    header = {"alg": "HS256", "typ": "JWT"}
    header_json = json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_json = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")

    header_b64 = _b64url_encode(header_json)
    payload_b64 = _b64url_encode(payload_json)

    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = hmac.new(key, signing_input, hashlib.sha256).digest()
    signature_b64 = _b64url_encode(signature)

    return f"{header_b64}.{payload_b64}.{signature_b64}"


def decode_jwt_token(
    token: str,
    secret_key: str | None = None,
    algorithm: str | None = None,
) -> dict[str, Any]:
    """Decode and verify a standard RFC 7519 HS256 JSON Web Token.

    Raises:
        AuthenticationError: If token is malformed, has invalid signature, or is expired.
    """
    settings = get_settings()
    key = (secret_key or settings.SECRET_KEY).encode("utf-8")
    alg = algorithm or settings.JWT_ALGORITHM

    parts = token.split(".")
    if len(parts) != 3:
        raise AuthenticationError(
            message="Malformed authentication token structure",
            code="TOKEN_MALFORMED",
        )

    header_b64, payload_b64, signature_b64 = parts

    try:
        header_bytes = _b64url_decode(header_b64)
        header = json.loads(header_bytes.decode("utf-8"))
    except Exception as exc:
        raise AuthenticationError(
            message="Invalid authentication token header",
            code="TOKEN_MALFORMED",
        ) from exc

    if header.get("alg") != alg:
        raise AuthenticationError(
            message=f"Invalid token signature algorithm: expected {alg}",
            code="TOKEN_ALGORITHM_MISMATCH",
        )

    # Verify HMAC-SHA256 signature in constant time
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(key, signing_input, hashlib.sha256).digest()

    try:
        actual_sig = _b64url_decode(signature_b64)
    except Exception as exc:
        raise AuthenticationError(
            message="Invalid token signature encoding",
            code="INVALID_TOKEN_SIGNATURE",
        ) from exc

    if not hmac.compare_digest(actual_sig, expected_sig):
        raise AuthenticationError(
            message="Token signature verification failed",
            code="INVALID_TOKEN_SIGNATURE",
        )

    try:
        payload_bytes = _b64url_decode(payload_b64)
        payload = json.loads(payload_bytes.decode("utf-8"))
    except Exception as exc:
        raise AuthenticationError(
            message="Invalid authentication token payload",
            code="TOKEN_MALFORMED",
        ) from exc

    # Enforce expiration
    exp = payload.get("exp")
    if exp is not None:
        now = int(time.time())
        if now >= int(exp):
            raise AuthenticationError(
                message="Authentication token has expired",
                code="TOKEN_EXPIRED",
            )

    return cast(dict[str, Any], payload)


def create_access_token(
    user_id: uuid.UUID,
    email: str,
    username: str,
    role: str,
    scopes: list[str] | None = None,
    expires_minutes: int | None = None,
) -> tuple[str, str, int]:
    """Create a signed access token.

    Returns:
        tuple[token, jti, exp_unix_timestamp]
    """
    settings = get_settings()
    now = int(time.time())
    ttl_seconds = (expires_minutes or settings.ACCESS_TOKEN_EXPIRE_MINUTES) * 60
    exp = now + ttl_seconds
    jti = str(uuid.uuid4())

    payload = {
        "sub": str(user_id),
        "email": email,
        "username": username,
        "role": role,
        "scopes": scopes or ["PUBLIC"],
        "iat": now,
        "exp": exp,
        "jti": jti,
        "type": "access",
    }
    token = create_jwt_token(payload)
    return token, jti, exp


def create_refresh_token(
    user_id: uuid.UUID,
    expires_days: int = 7,
) -> tuple[str, str, int]:
    """Create a signed refresh token.

    Returns:
        tuple[token, jti, exp_unix_timestamp]
    """
    now = int(time.time())
    ttl_seconds = expires_days * 86400
    exp = now + ttl_seconds
    jti = str(uuid.uuid4())

    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": exp,
        "jti": jti,
        "type": "refresh",
    }
    token = create_jwt_token(payload)
    return token, jti, exp
