"""Bounded HTTP API connector using named connection references."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlsplit

from dm_platform.services.connectors.base import DatasetReference

_ALLOWED_METHODS = frozenset({"GET", "POST"})
_DEFAULT_MAX_BYTES = 5 * 1024 * 1024
_DEFAULT_MAX_PAGES = 10


@dataclass(frozen=True)
class ApiRequestSpec:
    path: str = "/"
    method: str = "GET"
    max_pages: int = 1
    max_bytes: int = _DEFAULT_MAX_BYTES
    timeout_seconds: float = 15.0
    body: dict[str, Any] | None = None


class ApiConnector:
    kind = "api"

    def __init__(
        self,
        *,
        base_url: str,
        auth_headers: dict[str, str] | None = None,
        opener=urllib.request.urlopen,
    ) -> None:
        self.base_url = base_url.rstrip("/") + "/"
        self._auth_headers = dict(auth_headers or {})
        self._opener = opener

    def fetch(
        self,
        connection_id: str,
        user_id: str,
        request_spec: ApiRequestSpec,
        *,
        project_id: str | None = None,
    ) -> DatasetReference:
        method = request_spec.method.upper()
        if method not in _ALLOWED_METHODS:
            raise ValueError(f"HTTP method '{method}' is not allowed")
        if not 1 <= request_spec.max_pages <= _DEFAULT_MAX_PAGES:
            raise ValueError(f"max_pages must be between 1 and {_DEFAULT_MAX_PAGES}")
        if not 1 <= request_spec.max_bytes <= _DEFAULT_MAX_BYTES:
            raise ValueError(f"max_bytes must be between 1 and {_DEFAULT_MAX_BYTES}")
        if request_spec.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")

        raw_path = request_spec.path.strip()
        path_parts = urlsplit(raw_path)
        if path_parts.scheme or path_parts.netloc or raw_path.startswith("//"):
            raise ValueError("request path must be relative to the configured connection base_url")

        url = urljoin(self.base_url, raw_path.lstrip("/"))
        base_parts = urlsplit(self.base_url)
        target_parts = urlsplit(url)
        if (target_parts.scheme, target_parts.netloc) != (
            base_parts.scheme,
            base_parts.netloc,
        ):
            raise ValueError("resolved request URL escaped the configured connection origin")
        headers = {"Accept": "application/json", **self._auth_headers}
        data = None
        if request_spec.body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(request_spec.body).encode("utf-8")

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self._opener(req, timeout=request_spec.timeout_seconds) as resp:
                raw = resp.read(request_spec.max_bytes + 1)
        except TimeoutError as exc:
            raise TimeoutError(
                f"API request timed out after {request_spec.timeout_seconds}s"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"API request failed: {exc}") from exc

        if len(raw) > request_spec.max_bytes:
            raise ValueError("API response exceeded configured max_bytes limit")

        schema_preview: list[dict[str, str]] = []
        try:
            parsed = json.loads(raw.decode("utf-8"))
            sample = parsed[0] if isinstance(parsed, list) and parsed else parsed
            if isinstance(sample, dict):
                schema_preview = [
                    {"name": str(k), "type": type(v).__name__} for k, v in sample.items()
                ]
        except Exception:
            schema_preview = []

        return DatasetReference(
            uri=f"api://{connection_id}/{request_spec.path.lstrip('/')}",
            format="json",
            schema_preview=schema_preview,
            project_id=project_id,
            owner_id=user_id,
        )

    def describe(
        self,
        connection_id: str,
        user_id: str,
        request_spec: ApiRequestSpec,
        *,
        project_id: str | None = None,
    ) -> DatasetReference:
        return self.fetch(connection_id, user_id, request_spec, project_id=project_id)
