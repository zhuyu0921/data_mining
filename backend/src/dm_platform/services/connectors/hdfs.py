"""HDFS metadata connector with authorized path-prefix enforcement."""

from __future__ import annotations

import posixpath
from typing import Any, Protocol

from dm_platform.services.connectors.base import DatasetReference


class HdfsClientProtocol(Protocol):
    def status(self, path: str) -> dict[str, Any]: ...


class HdfsConnector:
    kind = "hdfs"

    def __init__(
        self,
        *,
        client: HdfsClientProtocol,
        allowed_prefixes: tuple[str, ...] = ("/data/",),
    ) -> None:
        self._client = client
        self._allowed_prefixes = tuple(
            p if p.endswith("/") else p + "/" for p in allowed_prefixes
        )

    def _validate_path(self, path: str) -> str:
        if not path or not path.startswith("/") or "\\" in path or "\x00" in path:
            raise ValueError(f"invalid HDFS path: {path!r}")
        normalized = posixpath.normpath(path)
        if not any(
            normalized == prefix.rstrip("/") or normalized.startswith(prefix)
            for prefix in self._allowed_prefixes
        ):
            raise PermissionError(
                f"HDFS path '{normalized}' is outside authorized prefixes"
            )
        return normalized

    def describe(
        self,
        path: str,
        user_id: str,
        *,
        project_id: str | None = None,
    ) -> DatasetReference:
        safe_path = self._validate_path(path)
        info = self._client.status(safe_path)
        default_fmt = safe_path.rsplit(".", 1)[-1] if "." in safe_path else "parquet"
        fmt = str(info.get("format") or default_fmt)
        schema = list(info.get("schema") or [])
        return DatasetReference(
            uri=f"hdfs://{safe_path}",
            format=fmt,
            schema_preview=schema,
            project_id=project_id,
            owner_id=user_id,
        )
