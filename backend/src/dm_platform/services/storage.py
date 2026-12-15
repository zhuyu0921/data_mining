"""Bounded, streaming local storage for project datasets."""

import contextlib
import os
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from fastapi import HTTPException

from dm_platform.config import settings

_CHUNK_SIZE = 1024 * 1024


@dataclass(frozen=True)
class StoredFile:
    storage_key: str
    size_bytes: int
    display_name: str
    content_type: str | None


def _sanitize_filename(filename: str | None) -> str:
    value = (filename or "").replace("\x00", "").strip()
    value = Path(value).name
    if value in {"", ".", ".."}:
        return "upload"
    return value[:255]


class StorageService:
    def __init__(self, root: str | None = None) -> None:
        self.root = Path(root or settings.storage_root).resolve()

    def _key_path(self, storage_key: str) -> Path:
        if (
            not storage_key
            or storage_key.startswith("/")
            or "\\" in storage_key
            or ".." in PurePosixPath(storage_key).parts
        ):
            raise HTTPException(status_code=400, detail="invalid storage key")
        path = (self.root / storage_key).resolve()
        if not path.is_relative_to(self.root):
            raise HTTPException(status_code=400, detail="invalid storage key")
        return path

    def resolve(self, storage_key: str) -> Path:
        return self._key_path(storage_key)

    def save_upload(
        self,
        project_id: str,
        filename: str | None,
        stream: BinaryIO,
        max_size: int,
        content_type: str | None = None,
    ) -> StoredFile:
        self.root.mkdir(parents=True, exist_ok=True)
        storage_key = f"projects/{project_id}/datasets/{uuid.uuid4().hex}"
        final_path = self._key_path(storage_key)
        final_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = final_path.with_name(final_path.name + ".part")

        try:
            with temp_path.open("wb") as target:
                total = 0
                while True:
                    chunk = stream.read(_CHUNK_SIZE)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_size:
                        raise HTTPException(status_code=413, detail="upload too large")
                    target.write(chunk)
            os.replace(temp_path, final_path)
        except Exception:
            with contextlib.suppress(OSError):
                temp_path.unlink(missing_ok=True)
            raise

        return StoredFile(
            storage_key=storage_key,
            size_bytes=total,
            display_name=_sanitize_filename(filename),
            content_type=content_type,
        )

    def delete(self, storage_key: str) -> None:
        try:
            self._key_path(storage_key).unlink(missing_ok=True)
        except HTTPException:
            return
