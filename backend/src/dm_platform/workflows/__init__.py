"""Platform-owned typed operator catalog, DAG validation, and workflow runner."""

from dm_platform.workflows.builtins import build_builtin_catalog
from dm_platform.workflows.runner import NodeExecutionResult, RunRecord, WorkflowRunner
from dm_platform.workflows.spec import (
    OperatorCatalog,
    OperatorDefinition,
    PortDefinition,
    ValidationIssue,
    ValidationReport,
    WorkflowEdge,
    WorkflowNode,
    WorkflowSpec,
)
from dm_platform.workflows.validation import WorkflowValidator

__all__ = [
    "NodeExecutionResult",
    "OperatorCatalog",
    "OperatorDefinition",
    "PortDefinition",
    "RunRecord",
    "ValidationIssue",
    "ValidationReport",
    "WorkflowEdge",
    "WorkflowNode",
    "WorkflowRunner",
    "WorkflowSpec",
    "WorkflowValidator",
    "build_builtin_catalog",
]
