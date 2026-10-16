"""Authoritative structured operational logging, correlation IDs, and telemetry.

Phase 12 Section 25 & Phase 13 Section 18-19 Specification:
1. Dual-stream observability separation:
   - Operational telemetry: JSON formatted stdout logs containing timestamp, level,
     service, correlation_id, and execution context.
   - Governance audit events: Authoritative append-only persistence in PostgreSQL.
2. Correlation ID propagation:
   - Regex validation (^[a-zA-Z0-9_-]{8,64}$) rejecting newlines, control characters,
     and unbounded lengths to prevent log injection/forgery attacks.
   - ContextVar-based tracking across async request handlers and background tasks.
3. Sensitive data redaction:
   - Prohibits logging passwords, bearer tokens, API keys, secrets, session cookies,
     presigned storage signatures, and raw media payloads.
"""

import contextvars
import json
import logging
import re
import sys
import uuid
from datetime import UTC, datetime
from typing import Any

# Authoritative correlation ID validation pattern
# Alphanumeric with hyphens and underscores, 8 to 64 chars
CORRELATION_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_\-]{8,64}$")

# ContextVar storing current execution context's correlation ID
correlation_id_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "correlation_id_ctx", default=None
)

# Sensitive dictionary keys to redact
SENSITIVE_FIELD_NAMES = frozenset(
    {
        "password",
        "hashed_password",
        "token",
        "access_token",
        "refresh_token",
        "bearer_token",
        "secret",
        "secret_key",
        "jwt_secret",
        "jwt_secret_key",
        "api_key",
        "authorization",
        "proxy-authorization",
        "cookie",
        "set-cookie",
        "session",
        "session_id",
        "credential",
        "credentials",
        "private_key",
        "signature",
        "x-amz-signature",
        "x-amz-security-token",
        "upload_token",
        "presigned_url",
    }
)

# Regex to match Bearer tokens in strings
BEARER_PATTERN = re.compile(r"Bearer\s+([A-Za-z0-9_\-\.]+)", re.IGNORECASE)

# Regex to match AWS/S3 presigned signature query parameters in strings
SIGNATURE_URL_PATTERN = re.compile(r"(X-Amz-Signature=)[A-Fa-f0-9]+", re.IGNORECASE)

# Regex to match key-value secret pairs like password=xyz or token: 123 in strings
KEY_VALUE_PATTERN = re.compile(
    r"((?:password|secret|token|api_key|access_token|refresh_token|private_key)\s*[:=]\s*)([^\s,;'\"\]}]+)",
    re.IGNORECASE,
)


def validate_and_sanitize_correlation_id(raw_id: str | None) -> str:
    """Validate incoming correlation ID and return a safe identifier.

    Rules:
    - If valid (matching ^[a-zA-Z0-9_-]{8,64}$ without newlines/control chars), return stripped.
    - If missing, invalid, or containing control characters, generate a new safe identifier.
    """
    if not raw_id:
        return f"corr_{uuid.uuid4().hex[:12]}"

    sanitized = raw_id.strip()

    # Reject newlines or carriage returns (CRLF injection prevention)
    if "\n" in sanitized or "\r" in sanitized or "\0" in sanitized:
        return f"corr_{uuid.uuid4().hex[:12]}"

    if CORRELATION_ID_PATTERN.match(sanitized):
        return sanitized

    return f"corr_{uuid.uuid4().hex[:12]}"


def get_correlation_id() -> str:
    """Retrieve the correlation ID for the current async execution context."""
    corr_id = correlation_id_ctx.get()
    return corr_id if corr_id else "corr_unknown"


def set_correlation_id(correlation_id: str) -> contextvars.Token[str | None]:
    """Set the correlation ID in the current execution context."""
    validated = validate_and_sanitize_correlation_id(correlation_id)
    return correlation_id_ctx.set(validated)


def reset_correlation_id(token: contextvars.Token[str | None]) -> None:
    """Reset the correlation ID contextvar using the token from set_correlation_id."""
    try:
        correlation_id_ctx.reset(token)
    except Exception:
        correlation_id_ctx.set(None)


def redact_sensitive_data(val: Any) -> Any:
    """Recursively redact sensitive fields, secrets, and bearer tokens from data structures."""
    if isinstance(val, dict):
        redacted_dict: dict[str, Any] = {}
        for k, v in val.items():
            key_lower = str(k).lower().replace("-", "_")
            if key_lower in SENSITIVE_FIELD_NAMES or any(
                s in key_lower for s in ("password", "secret", "api_key", "token")
            ):
                redacted_dict[k] = "[REDACTED]"
            else:
                redacted_dict[k] = redact_sensitive_data(v)
        return redacted_dict

    if isinstance(val, (list, tuple, set)):
        items = [redact_sensitive_data(item) for item in val]
        return type(val)(items) if not isinstance(val, set) else set(items)

    if isinstance(val, str):
        # Redact Bearer tokens in headers or strings
        masked = BEARER_PATTERN.sub("Bearer [REDACTED]", val)
        # Redact presigned URL signatures
        masked = SIGNATURE_URL_PATTERN.sub(r"\1[REDACTED]", masked)
        # Redact key-value secret patterns
        masked = KEY_VALUE_PATTERN.sub(r"\1[REDACTED]", masked)
        return masked

    if isinstance(val, bytes):
        return f"[BINARY_DATA_{len(val)}_BYTES]"

    return val


class SensitiveDataFilter(logging.Filter):
    """Logging filter ensuring sensitive fields and tokens are redacted before output."""

    def filter(self, record: logging.LogRecord) -> bool:
        # Redact message string
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_data(record.msg)

        # Redact format args if tuple or dict
        if record.args:
            if isinstance(record.args, dict):
                record.args = redact_sensitive_data(record.args)
            elif isinstance(record.args, tuple):
                record.args = tuple(redact_sensitive_data(a) for a in record.args)

        return True


class StructuredJSONFormatter(logging.Formatter):
    """Single-line JSON log formatter for operational telemetry.

    Adheres strictly to INFRASTRUCTURE_ARCHITECTURE.md Section 19:
    {
      "timestamp": "2026-10-16T10:15:00.123Z",
      "level": "INFO",
      "service": "kaivinai-api",
      "correlation_id": "corr_...",
      "logger": "app.api.v1...",
      "message": "...",
      ...
    }
    """

    def __init__(self, service_name: str = "kaivinai-api") -> None:
        super().__init__()
        self.service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        # Current UTC timestamp in ISO-8601 with milliseconds
        now = datetime.now(UTC)
        timestamp_str = now.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

        # Correlation ID from record attribute or ContextVar
        corr_id = getattr(record, "correlation_id", None) or get_correlation_id()

        # Render sanitized message
        try:
            msg = record.getMessage()
        except Exception:
            msg = str(record.msg)

        # Redact sensitive data in formatted message
        msg = redact_sensitive_data(msg)

        # Clean newlines from message to enforce single-line log integrity
        msg = msg.replace("\r", " ").replace("\n", " ").strip()

        log_entry: dict[str, Any] = {
            "timestamp": timestamp_str,
            "level": record.levelname,
            "service": getattr(record, "service", self.service_name),
            "correlation_id": corr_id,
            "logger": record.name,
            "message": msg,
        }

        # Extra operational telemetry attributes
        standard_attrs = {
            "name",
            "msg",
            "args",
            "levelname",
            "levelno",
            "pathname",
            "filename",
            "module",
            "exc_info",
            "exc_text",
            "stack_info",
            "lineno",
            "funcName",
            "created",
            "msecs",
            "relativeCreated",
            "thread",
            "threadName",
            "processName",
            "process",
            "correlation_id",
            "service",
        }

        for attr, value in record.__dict__.items():
            if attr not in standard_attrs and not attr.startswith("_"):
                log_entry[attr] = redact_sensitive_data(value)

        # Attach exception details if present
        if record.exc_info:
            log_entry["exception_type"] = (
                record.exc_info[0].__name__ if record.exc_info[0] else None
            )
            exc_str = self.formatException(record.exc_info)
            # Redact and single-line format exception trace
            log_entry["exception"] = redact_sensitive_data(
                exc_str.replace("\r", " ").replace("\n", " -- ")
            )

        return json.dumps(log_entry, default=str, ensure_ascii=False)


def setup_logging(
    service_name: str = "kaivinai-api",
    log_level: str = "INFO",
) -> None:
    """Configure structured JSON operational logging on stdout."""
    root_logger = logging.getLogger()
    level = getattr(logging, log_level.upper(), logging.INFO)
    root_logger.setLevel(level)

    # Avoid duplicate handlers on re-configuration
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(StructuredJSONFormatter(service_name=service_name))
    stream_handler.addFilter(SensitiveDataFilter())
    root_logger.addHandler(stream_handler)
