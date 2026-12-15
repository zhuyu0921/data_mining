"""Deterministic Fernet encryption for stored connection credentials."""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from dm_platform.config import settings


class SecretCipher:
    """Encrypt and decrypt connection secrets using a key derived from SECRET_KEY."""

    def __init__(self, secret_key: str) -> None:
        if not secret_key or len(secret_key) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters")
        digest = hashlib.sha256(secret_key.encode("utf-8")).digest()
        key = base64.urlsafe_b64encode(digest)
        self._fernet = Fernet(key)

    def encrypt(self, value: str) -> str:
        return self._fernet.encrypt(value.encode("utf-8")).decode("ascii")

    def decrypt(self, value: str) -> str:
        try:
            return self._fernet.decrypt(value.encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError) as exc:
            raise ValueError("stored secret cannot be decrypted") from exc


def build_secret_cipher() -> SecretCipher:
    """Build a cipher from the current runtime configuration."""
    return SecretCipher(settings.secret_key or "")
