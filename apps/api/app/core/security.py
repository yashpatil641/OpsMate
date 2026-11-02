import hashlib
import hmac
import re
import secrets
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.core.config import Settings

_password_hasher = PasswordHasher()

# Secret detection/redaction patterns for untrusted logs, documents, and tool summaries
_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s\"']+"), r"\1[REDACTED]"),
    (re.compile(r"\b(sk-(?:proj-|live-|test-)?[A-Za-z0-9_\-]{16,})\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\b(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"), "[REDACTED_TOKEN]"),
    (re.compile(r"\b(AKIA[0-9A-Z]{16})\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\b(opsmate_(?:ing|mcp)_[A-Za-z0-9_\-]+)\b"), "[REDACTED_OPSMATE_TOKEN]"),
    (
        re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (
        re.compile(r"(?i)\b(postgres(?:ql)?|mysql|redis|amqp|mongodb)://[^\s'\"<>]+"),
        "[REDACTED_CONNECTION_URI]",
    ),
    (
        re.compile(
            r"(?i)\b(api_key|secret_key|access_token|password|passwd|db_password)\s*[:=]\s*['\"]?([A-Za-z0-9/+=._\-]{8,})['\"]?"
        ),
        r"\1=[REDACTED]",
    ),
]


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def _get_serializer(settings: Settings) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.session_secret, salt="opsmate-session-v1")


def create_session_token(user_id: str, settings: Settings) -> str:
    serializer = _get_serializer(settings)
    return serializer.dumps({"uid": user_id})


def verify_session_token(token: str, settings: Settings) -> str | None:
    serializer = _get_serializer(settings)
    try:
        data = serializer.loads(token, max_age=settings.session_max_age_seconds)
        uid = data.get("uid")
        return str(uid) if uid else None
    except (BadSignature, SignatureExpired):
        return None


def generate_scoped_token(kind: str) -> tuple[str, str, str]:
    """Generate a prefixed token returning (raw_token, prefix, sha256_hex_hash)."""
    assert kind in ("ing", "mcp")
    prefix = secrets.token_hex(4)
    secret_part = secrets.token_urlsafe(32)
    raw = f"opsmate_{kind}_{prefix}_{secret_part}"
    return raw, f"opsmate_{kind}_{prefix}", hash_token(raw)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def redact_secrets(text: str) -> tuple[str, bool]:
    """Redact common secret patterns from untrusted text. Returns (redacted_text, found_secret)."""
    if not text:
        return text, False
    found = False
    redacted = text
    for pattern, repl in _SECRET_PATTERNS:
        new_text, count = pattern.subn(repl, redacted)
        if count > 0:
            found = True
            redacted = new_text
    return redacted, found


def redact_dict(data: Any) -> Any:
    """Recursively redact sensitive keys/values in JSON-like dicts for safe storage/display."""
    sensitive_keys = {
        "password",
        "passwd",
        "secret",
        "token",
        "api_key",
        "apikey",
        "authorization",
        "cookie",
        "private_key",
        "connection_string",
    }
    if isinstance(data, dict):
        out: dict[str, Any] = {}
        for k, v in data.items():
            key_lower = str(k).lower()
            if any(sk in key_lower for sk in sensitive_keys):
                out[k] = "[REDACTED]"
            else:
                out[k] = redact_dict(v)
        return out
    if isinstance(data, list):
        return [redact_dict(item) for item in data]
    if isinstance(data, str):
        cleaned, _ = redact_secrets(data)
        return cleaned
    return data
