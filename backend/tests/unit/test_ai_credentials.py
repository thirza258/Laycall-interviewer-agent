from app.core.security.ai_credentials import (
    InvalidAICredential,
    decrypt_openrouter_key,
    encrypt_openrouter_key,
    mask_openrouter_key,
    validate_openrouter_key,
)


def test_openrouter_key_round_trip_uses_ciphertext():
    raw = "sk-or-v1-" + "b" * 40
    encrypted = encrypt_openrouter_key(raw)
    assert raw not in encrypted
    assert decrypt_openrouter_key(encrypted) == raw
    assert mask_openrouter_key(raw).endswith(raw[-4:])
    assert raw not in mask_openrouter_key(raw)


def test_invalid_openrouter_key_is_rejected():
    for value in ("", "sk-live-123", "sk-or-", "sk-or-v1-has space"):
        try:
            validate_openrouter_key(value)
        except InvalidAICredential:
            continue
        raise AssertionError(f"accepted invalid key {value!r}")


def test_corrupt_ciphertext_is_treated_as_missing():
    assert decrypt_openrouter_key("not-a-fernet-token") is None
    assert decrypt_openrouter_key(None) is None


def test_key_ring_supports_rotation(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import patch
    from cryptography.fernet import Fernet
    from app.core.security import ai_credentials

    first = Fernet.generate_key().decode()
    second = Fernet.generate_key().decode()
    raw = "sk-or-v1-" + "c" * 40

    with patch.object(
        ai_credentials,
        "get_settings",
        return_value=SimpleNamespace(
            SECRET_KEY="x" * 64, AI_CREDENTIALS_ENCRYPTION_KEYS=first
        ),
    ):
        old_token = ai_credentials.encrypt_openrouter_key(raw)

    # During rotation the old key stays in the ring for decrypting existing
    # credentials while the new first key encrypts new ones.
    with patch.object(
        ai_credentials,
        "get_settings",
        return_value=SimpleNamespace(
            SECRET_KEY="x" * 64,
            AI_CREDENTIALS_ENCRYPTION_KEYS=f"{second},{first}",
        ),
    ):
        assert ai_credentials.decrypt_openrouter_key(old_token) == raw
        new_token = ai_credentials.encrypt_openrouter_key(raw)
        assert ai_credentials.decrypt_openrouter_key(new_token) == raw

    with patch.object(
        ai_credentials,
        "get_settings",
        return_value=SimpleNamespace(
            SECRET_KEY="x" * 64, AI_CREDENTIALS_ENCRYPTION_KEYS=second
        ),
    ):
        assert ai_credentials.decrypt_openrouter_key(new_token) == raw


def test_invalid_encryption_key_is_rejected():
    from app.core.security.ai_credentials import validate_encryption_keys

    try:
        validate_encryption_keys("not-a-fernet-key")
    except ValueError:
        return
    raise AssertionError("invalid encryption key was accepted")
