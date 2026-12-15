"""Tests for API, HDFS, and relational connector adapters."""

from __future__ import annotations

import io
import json

import pytest

from dm_platform.services.connectors import (
    ApiConnector,
    ApiRequestSpec,
    HdfsConnector,
    build_default_connector_registry,
)


class _FakeHttpResp:
    def __init__(self, payload: bytes) -> None:
        self._buf = io.BytesIO(payload)

    def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _FakeHdfsClient:
    def status(self, path: str) -> dict:
        return {
            "path": path,
            "format": "parquet",
            "schema": [{"name": "region", "type": "string"}, {"name": "amount", "type": "double"}],
        }


def test_default_connector_registry_includes_relational_adapters() -> None:
    registry = build_default_connector_registry()
    assert set(registry.kinds()) == {"mysql", "oracle", "postgres"}
    ref = registry.get("postgres").describe("conn-dws", "public.sales", "user-1")
    assert ref.uri == "postgres://conn-dws/public.sales"
    assert ref.owner_id == "user-1"


def test_api_connector_fetches_bounded_json_without_exposing_credentials() -> None:
    def fake_opener(req, timeout=None):
        assert req.get_header("Authorization") == "Bearer secret-api-key"
        return _FakeHttpResp(json.dumps([{"id": 1, "region": "east"}]).encode("utf-8"))

    connector = ApiConnector(
        base_url="https://internal.api.local",
        auth_headers={"Authorization": "Bearer secret-api-key"},
        opener=fake_opener,
    )
    ref = connector.fetch(
        "conn-api",
        "user-1",
        ApiRequestSpec(path="/v1/sales", method="GET", max_pages=2),
        project_id="proj-1",
    )

    assert ref.uri == "api://conn-api/v1/sales"
    assert ref.format == "json"
    assert {"name": "region", "type": "str"} in ref.schema_preview
    assert "secret-api-key" not in repr(ref)


def test_api_connector_rejects_disallowed_method_and_pagination_bounds() -> None:
    connector = ApiConnector(base_url="https://internal.api.local")
    with pytest.raises(ValueError, match="not allowed"):
        connector.fetch("c1", "u1", ApiRequestSpec(method="DELETE"))
    with pytest.raises(ValueError, match="max_pages"):
        connector.fetch("c1", "u1", ApiRequestSpec(max_pages=99))


def test_api_connector_enforces_response_size_and_timeout() -> None:
    oversized = ApiConnector(
        base_url="https://internal.api.local",
        opener=lambda req, timeout=None: _FakeHttpResp(b"x" * 2048),
    )
    with pytest.raises(ValueError, match="max_bytes"):
        oversized.fetch("c1", "u1", ApiRequestSpec(max_bytes=1024))
    with pytest.raises(ValueError, match="max_bytes"):
        oversized.fetch("c1", "u1", ApiRequestSpec(max_bytes=-1))
    with pytest.raises(ValueError, match="max_bytes"):
        oversized.fetch("c1", "u1", ApiRequestSpec(max_bytes=0))
    with pytest.raises(ValueError, match="max_bytes"):
        oversized.fetch("c1", "u1", ApiRequestSpec(max_bytes=50 * 1024 * 1024))

    def slow_opener(req, timeout=None):
        raise TimeoutError("timed out")

    timed_out = ApiConnector(base_url="https://internal.api.local", opener=slow_opener)
    with pytest.raises(TimeoutError):
        timed_out.fetch("c1", "u1", ApiRequestSpec(timeout_seconds=1.0))


def test_api_connector_rejects_origin_override_in_request_path() -> None:
    connector = ApiConnector(base_url="https://internal.api.local")
    with pytest.raises(ValueError, match="relative"):
        connector.fetch("c1", "u1", ApiRequestSpec(path="https://evil.example/steal"))
    with pytest.raises(ValueError, match="relative"):
        connector.fetch("c1", "u1", ApiRequestSpec(path="//evil.example/steal"))


def test_hdfs_connector_enforces_authorized_prefixes() -> None:
    connector = HdfsConnector(
        client=_FakeHdfsClient(),
        allowed_prefixes=("/data/warehouse",),
    )
    ref = connector.describe("/data/warehouse/sales.parquet", "user-1", project_id="proj-1")
    assert ref.uri == "hdfs:///data/warehouse/sales.parquet"
    assert ref.format == "parquet"
    assert len(ref.schema_preview) == 2

    with pytest.raises(PermissionError):
        connector.describe("/data/warehouse/../../etc/passwd", "user-1")
    with pytest.raises(PermissionError):
        connector.describe("/restricted/secrets.parquet", "user-1")
