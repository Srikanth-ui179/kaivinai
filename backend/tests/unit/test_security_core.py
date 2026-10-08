"""Unit tests for core security and cryptographic primitives."""

import time
import uuid

import pytest

from app.core.errors import AuthenticationError
from app.core.security import (
    create_access_token,
    create_jwt_token,
    create_refresh_token,
    decode_jwt_token,
    hash_password,
    verify_password,
)


def test_password_hashing_and_verification() -> None:
    password = "CorrectCraftPassword123!"
    hashed = hash_password(password)

    assert hashed.startswith("$scrypt$")
    assert verify_password(password, hashed) is True
    assert verify_password("WrongPassword123!", hashed) is False
    assert verify_password("", hashed) is False


def test_password_hashing_uses_unique_salts() -> None:
    password = "IdenticalPassword456!"
    hash1 = hash_password(password)
    hash2 = hash_password(password)

    assert hash1 != hash2
    assert verify_password(password, hash1) is True
    assert verify_password(password, hash2) is True


def test_empty_password_raises_error() -> None:
    with pytest.raises(ValueError, match="Password cannot be empty"):
        hash_password("")


def test_verify_password_handles_malformed_hashes_safely() -> None:
    assert verify_password("password", "invalid_format") is False
    assert verify_password("password", "$bcrypt$unknown") is False
    assert verify_password("password", "$scrypt$bad_params$bad_salt$bad_hash") is False


def test_jwt_token_creation_and_decoding() -> None:
    user_id = uuid.uuid4()
    payload = {
        "sub": str(user_id),
        "role": "ARTISAN",
        "scopes": ["PUBLIC", "RESEARCH_ONLY"],
        "exp": int(time.time()) + 3600,
    }
    token = create_jwt_token(payload)
    decoded = decode_jwt_token(token)

    assert decoded["sub"] == str(user_id)
    assert decoded["role"] == "ARTISAN"
    assert decoded["scopes"] == ["PUBLIC", "RESEARCH_ONLY"]


def test_jwt_tampered_payload_rejected() -> None:
    payload = {"sub": "user_123", "role": "LEARNER", "exp": int(time.time()) + 3600}
    token = create_jwt_token(payload)

    parts = token.split(".")
    # Tamper with payload part
    tampered_token = f"{parts[0]}.eyJzdWIiOiAiaGFja2VyIn0.{parts[2]}"

    with pytest.raises(AuthenticationError) as exc_info:
        decode_jwt_token(tampered_token)
    assert exc_info.value.code == "INVALID_TOKEN_SIGNATURE"


def test_jwt_wrong_secret_key_rejected() -> None:
    payload = {"sub": "user_123", "exp": int(time.time()) + 3600}
    token = create_jwt_token(payload, secret_key="secret-key-one-min-32-chars-long!")

    with pytest.raises(AuthenticationError) as exc_info:
        decode_jwt_token(token, secret_key="different-secret-key-min-32-chars!")
    assert exc_info.value.code == "INVALID_TOKEN_SIGNATURE"


def test_jwt_expired_token_rejected() -> None:
    payload = {"sub": "user_123", "exp": int(time.time()) - 10}
    token = create_jwt_token(payload)

    with pytest.raises(AuthenticationError) as exc_info:
        decode_jwt_token(token)
    assert exc_info.value.code == "TOKEN_EXPIRED"


def test_jwt_malformed_structure_rejected() -> None:
    with pytest.raises(AuthenticationError) as exc_info:
        decode_jwt_token("only.two.parts.extra")
    assert exc_info.value.code == "TOKEN_MALFORMED"


def test_create_access_token_helper() -> None:
    user_id = uuid.uuid4()
    token, jti, exp = create_access_token(
        user_id=user_id,
        email="artisan@thanjavur.in",
        username="thanjavur_master",
        role="ARTISAN",
        scopes=["PUBLIC"],
        expires_minutes=15,
    )
    decoded = decode_jwt_token(token)

    assert decoded["sub"] == str(user_id)
    assert decoded["email"] == "artisan@thanjavur.in"
    assert decoded["username"] == "thanjavur_master"
    assert decoded["role"] == "ARTISAN"
    assert decoded["scopes"] == ["PUBLIC"]
    assert decoded["type"] == "access"
    assert decoded["jti"] == jti
    assert decoded["exp"] == exp


def test_create_refresh_token_helper() -> None:
    user_id = uuid.uuid4()
    token, jti, exp = create_refresh_token(user_id=user_id, expires_days=7)
    decoded = decode_jwt_token(token)

    assert decoded["sub"] == str(user_id)
    assert decoded["type"] == "refresh"
    assert decoded["jti"] == jti
    assert decoded["exp"] == exp
