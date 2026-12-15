"""Typed workflow graph and operator catalog specifications."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, Field


class PortDefinition(BaseModel):
    name: str
    data_type: str = "table"
    required: bool = True


class OperatorDefinition(BaseModel):
    id: str
    version: str
    display_name: str
    description: str = ""
    inputs: list[PortDefinition] = Field(default_factory=list)
    outputs: list[PortDefinition] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(default_factory=dict)
    entry_point: str | None = None


class NodePosition(BaseModel):
    x: float = Field(ge=-100_000, le=100_000, allow_inf_nan=False)
    y: float = Field(ge=-100_000, le=100_000, allow_inf_nan=False)


class WorkflowNode(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    operator_id: str = Field(min_length=1, max_length=128)
    operator_version: str = Field(min_length=1, max_length=64)
    parameters: dict[str, Any] = Field(default_factory=dict)
    position: NodePosition | None = None


class WorkflowEdge(BaseModel):
    source_node: str = Field(min_length=1, max_length=128)
    source_port: str = Field(min_length=1, max_length=128)
    target_node: str = Field(min_length=1, max_length=128)
    target_port: str = Field(min_length=1, max_length=128)


class WorkflowSpec(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    version: str = Field(default="1.0.0", min_length=1, max_length=64)
    nodes: list[WorkflowNode] = Field(default_factory=list)
    edges: list[WorkflowEdge] = Field(default_factory=list)


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str
    node_id: str | None = None


@dataclass
class ValidationReport:
    valid: bool
    issues: list[ValidationIssue] = field(default_factory=list)
    execution_order: list[str] = field(default_factory=list)


OperatorFn = Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]]


class OperatorCatalog:
    """In-memory registry of built-in and published algorithm operators."""

    def __init__(self) -> None:
        self._definitions: dict[tuple[str, str], OperatorDefinition] = {}
        self._executors: dict[tuple[str, str], OperatorFn] = {}

    def register(
        self,
        definition: OperatorDefinition,
        executor: OperatorFn | None = None,
    ) -> None:
        key = (definition.id, definition.version)
        self._definitions[key] = definition
        if executor is not None:
            self._executors[key] = executor

    def get(self, operator_id: str, version: str) -> OperatorDefinition | None:
        return self._definitions.get((operator_id, version))

    def get_executor(self, operator_id: str, version: str) -> OperatorFn | None:
        return self._executors.get((operator_id, version))

    def list_definitions(self) -> list[OperatorDefinition]:
        return list(self._definitions.values())
