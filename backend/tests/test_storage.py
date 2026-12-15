import io

import pytest
from fastapi import HTTPException

from dm_platform.config import settings
from dm_platform.services.storage import StorageService


def test_save_upload_streams_to_generated_key(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    storage = StorageService()

    stored = storage.save_upload("project-id", "report.csv", io.BytesIO(b"hello"), 100)

    assert stored.storage_key.startswith("projects/project-id/datasets/")
    assert stored.size_bytes == 5
    assert storage.resolve(stored.storage_key).read_bytes() == b"hello"


def test_save_upload_sanitizes_display_name(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    storage = StorageService()

    stored = storage.save_upload("p", "../../evil.txt", io.BytesIO(b"x"), 10)

    assert stored.display_name == "evil.txt"


def test_resolve_rejects_traversal(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    storage = StorageService()

    with pytest.raises(HTTPException):
        storage.resolve("../escape.txt")


def test_size_limit_removes_partial_file(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    storage = StorageService()

    with pytest.raises(HTTPException) as exc_info:
        storage.save_upload("p", "big.bin", io.BytesIO(b"x" * 20), 10)

    assert exc_info.value.status_code == 413
    assert not any(path.is_file() for path in tmp_path.rglob("*"))
