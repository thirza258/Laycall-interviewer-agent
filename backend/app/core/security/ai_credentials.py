"""Encryption helpers for user-supplied AI provider credentials.

Keys are encrypted at rest with a dedicated Fernet key ring, with the
legacy application-secret-derived key supported for decryption only. Plaintext
credentials never enter API responses, logs or exports.
"""
from __future__ import annotations

import base64
import hashlib
import re

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import get_settings

_OPENROUTER_KEY_PATTERN = re.compile(r"^sk-or-[A-Za-z0-9._-]{10,500}$")
_KEY_CONTEXT = b"laycall:openrouter-key:v1:"


class InvalidAICredential(ValueError):
    """Raised when a submitted provider key has an unusable shape."""


def _legacy_fernet() -> Fernet:
    digest = hashlib.sha256(_KEY_CONTEXT + get_settings().SECRET_KEY.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _configured_keys(raw: str) -> list[Fernet]:
    keys: list[Fernet] = []
    for value in raw.replace("\n", ",").split(","):
        candidate = value.strip()
        if not candidate:
            continue
        try:
            keys.append(Fernet(candidate.encode("ascii")))
        except (ValueError, UnicodeError) as exc:
            raise ValueError("AI_CREDENTIALS_ENCRYPTION_KEYS contains an invalid Fernet key.") from exc
    return keys


def validate_encryption_keys(raw: str) -> None:
    if not raw.strip():
        raise ValueError("AI_CREDENTIALS_ENCRYPTION_KEYS is required in production.")
    if not _configured_keys(raw):
        raise ValueError("AI_CREDENTIALS_ENCRYPTION_KEYS must contain at least one key.")


def _fernets() -> MultiFernet:
    configured = _configured_keys(get_settings().AI_CREDENTIALS_ENCRYPTION_KEYS)
    # The legacy SECRET_KEY-derived key remains a decryption fallback so keys
    # saved before rotation can still be read. New values use the first
    # explicitly configured key.
    return MultiFernet([*configured, _legacy_fernet()])


def validate_openrouter_key(raw: str) -> str:
    value = (raw or "").strip()
    if not _OPENROUTER_KEY_PATTERN.fullmatch(value):
        raise InvalidAICredential(
            "Enter a valid OpenRouter API key beginning with sk-or-."
        )
    return value


def encrypt_openrouter_key(raw: str) -> str:
    value = validate_openrouter_key(raw)
    return _fernets().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_openrouter_key(token: str | None) -> str | None:
    if not token:
        return None
    try:
        value = _fernets().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeError, ValueError):
        return None
    return value if _OPENROUTER_KEY_PATTERN.fullmatch(value) else None


def mask_openrouter_key(raw: str) -> str:
    if len(raw) <= 12:
        return "sk-or-••••"
    return f"{raw[:7]}…{raw[-4:]}"
