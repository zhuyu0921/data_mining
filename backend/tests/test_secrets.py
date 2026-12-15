from pathlib import Path

import pytest

from dm_platform.config import settings
from dm_platform.services.secrets import build_secret_cipher


def test_cipher_round_trip(monkeypatch) -> None:
    monkeypatch.setattr(settings, "secret_key", "a" * 64)

    cipher = build_secret_cipher()
    token = cipher.encrypt("s3cr3t-p@ss")

    assert token != "s3cr3t-p@ss"
    assert cipher.decrypt(token) == "s3cr3t-p@ss"


def test_cipher_key_is_derived_from_secret(monkeypatch) -> None:
    monkeypatch.setattr(settings, "secret_key", "a" * 64)
    first = build_secret_cipher()

    monkeypatch.setattr(settings, "secret_key", "b" * 64)
    second = build_secret_cipher()

    token = first.encrypt("value")
    with pytest.raises(ValueError):
        second.decrypt(token)


def test_cipher_rejects_missing_secret(monkeypatch) -> None:
    monkeypatch.setattr(settings, "secret_key", None)

    with pytest.raises(ValueError):
        build_secret_cipher()


def test_cipher_rejects_weak_secret(monkeypatch) -> None:
    monkeypatch.setattr(settings, "secret_key", "short")

    with pytest.raises(ValueError):
        build_secret_cipher()


def test_compose_requires_secret_key() -> None:
    compose = Path(__file__).parents[2] / "compose.yaml"
    assert "SECRET_KEY: ${SECRET_KEY:?Set SECRET_KEY in .env}" in compose.read_text()
