"""Password hashing policy."""
from __future__ import annotations

import re

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# Argon2id is the argon2-cffi default and the configuration OWASP recommends
# for a memory-constrained server (~64 MiB, 2 iterations, 2 lanes).
_hasher = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)

COMMON_PASSWORDS = {
    "password123", "password1234", "12345678910", "qwerty12345",
    "letmein1234", "welcome1234", "admin12345", "iloveyou123",
}

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128


class PasswordPolicyError(ValueError):
    pass


def validate_password_strength(password: str, *, email: str | None = None, name: str | None = None) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise PasswordPolicyError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise PasswordPolicyError(f"Password must be at most {MAX_PASSWORD_LENGTH} characters.")
    if password.casefold() in COMMON_PASSWORDS:
        raise PasswordPolicyError("This password is too common. Choose a less predictable password.")
    if password.casefold() == (email or "").casefold():
        raise PasswordPolicyError("Password must not be your email address.")
    if name and password.casefold() == name.casefold():
        raise PasswordPolicyError("Password must not be your display name.")
    classes = sum(
        bool(re.search(pattern, password))
        for pattern in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]")
    )
    if classes < 2:
        raise PasswordPolicyError(
            "Password must combine at least two of: lowercase, uppercase, digits, symbols."
        )


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    if not password_hash:
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except Exception:
        return True