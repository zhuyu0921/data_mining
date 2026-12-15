"""Pydantic contracts for typed workflows and runs."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from dm_platform.workflows.spec import OperatorDefinition, WorkflowSpec


class WorkflowCreate(BaseModel):
    project_id: str
    name: str = Field(min_length=1, max_length=255)
    spec: WorkflowSpec


class WorkflowSummary(BaseModel):
    id: str
    project_id: str
    name: str
    version: str
    spec: WorkflowSpec
    created_at: datetime


class WorkflowRunResponse(BaseModel):
    id: str
    workflow_id: str
    project_id: str
    status: str
    node_results: dict[str, Any]
    error: str | None = None
    created_at: datetime


class OperatorCatalogResponse(BaseModel):
    operators: list[OperatorDefinition]
