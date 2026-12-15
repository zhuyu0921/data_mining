"""Base connector types and registry."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class DatasetReference:
    """Credential-free reference to an external or platform dataset."""

    uri: str
    format: str
    schema_preview: list[dict[str, str]] = field(default_factory=list)
    project_id: str | None = None
    owner_id: str | None = None


class ConnectorAdapter(Protocol):
    kind: str

    def describe(self, *args: Any, **kwargs: Any) -> DatasetReference: ...


class ConnectorRegistry:
    def __init__(self) -> None:
        self._adapters: dict[str, ConnectorAdapter] = {}

    def register(self, adapter: ConnectorAdapter) -> None:
        self._adapters[adapter.kind] = adapter

    def get(self, kind: str) -> ConnectorAdapter:
        adapter = self._adapters.get(kind)
        if adapter is None:
            raise KeyError(f"unsupported connector kind: {kind}")
        return adapter

    def kinds(self) -> list[str]:
        return sorted(self._adapters.keys())
