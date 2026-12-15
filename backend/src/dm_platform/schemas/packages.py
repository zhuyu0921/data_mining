"""Pydantic schemas for algorithm package manifests and registry responses."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from dm_platform.workflows.spec import PortDefinition


class PackageManifest(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    version: str = Field(min_length=1, max_length=64)
    display_name: str = Field(min_length=1, max_length=255)
    entry_point: str = Field(min_length=3, max_length=255)
    inputs: list[PortDefinition] = Field(default_factory=list)
    outputs: list[PortDefinition] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(default_factory=dict)
    wheel_sha256: str = Field(min_length=64, max_length=64)


class PublishedPackageSummary(BaseModel):
    id: str
    package_id: str
    version: str
    display_name: str
    entry_point: str
    wheel_sha256: str
    inputs: list[PortDefinition]
    outputs: list[PortDefinition]
    parameters: dict[str, Any]
    published_at: datetime
