"""Local deterministic runner for platform-owned typed operator graphs."""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dm_platform.services.storage import StorageService
from dm_platform.workflows.builtins import build_builtin_catalog
from dm_platform.workflows.spec import OperatorCatalog, WorkflowSpec
from dm_platform.workflows.validation import WorkflowValidator


@dataclass
class NodeExecutionResult:
    node_id: str
    status: str
    artifact_keys: dict[str, str] = field(default_factory=dict)
    summary: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


@dataclass
class RunRecord:
    run_id: str
    workflow_id: str
    project_id: str
    user_id: str
    status: str
    node_results: dict[str, NodeExecutionResult] = field(default_factory=dict)
    error: str | None = None


DatasetResolver = Callable[[str, str], Path]


class WorkflowRunner:
    """Execute validated workflow graphs in topological order with artifact persistence."""

    def __init__(
        self,
        catalog: OperatorCatalog | None = None,
        storage: StorageService | None = None,
        dataset_resolver: DatasetResolver | None = None,
        allow_local_paths: bool = False,
    ) -> None:
        self.catalog = catalog or build_builtin_catalog()
        self.storage = storage or StorageService()
        self._dataset_resolver = dataset_resolver
        self._allow_local_paths = allow_local_paths

    def _write_artifact(
        self, project_id: str, run_id: str, node_id: str, port: str, payload: Any
    ) -> str:
        storage_key = f"projects/{project_id}/runs/{run_id}/{node_id}_{port}.json"
        target: Path = self.storage.resolve(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload), encoding="utf-8")
        return storage_key

    def _read_artifact(self, storage_key: str) -> Any:
        target = self.storage.resolve(storage_key)
        return json.loads(target.read_text(encoding="utf-8"))

    def run(
        self,
        spec: WorkflowSpec,
        *,
        project_id: str,
        user_id: str,
        run_id: str | None = None,
    ) -> RunRecord:
        report = WorkflowValidator.validate(spec, self.catalog)
        if not report.valid:
            msg = "; ".join(issue.message for issue in report.issues)
            raise ValueError(f"invalid workflow: {msg}")

        actual_run_id = run_id or str(uuid.uuid4())
        nodes_by_id = {node.id: node for node in spec.nodes}
        incoming_edges: dict[str, list[tuple[str, str, str]]] = {}
        for edge in spec.edges:
            incoming_edges.setdefault(edge.target_node, []).append(
                (edge.source_node, edge.source_port, edge.target_port)
            )

        record = RunRecord(
            run_id=actual_run_id,
            workflow_id=spec.id,
            project_id=project_id,
            user_id=user_id,
            status="running",
        )
        # Map (node_id, port_name) -> storage_key so nodes pass dataset references.
        artifact_refs: dict[tuple[str, str], str] = {}

        for node_id in report.execution_order:
            node = nodes_by_id[node_id]
            executor = self.catalog.get_executor(node.operator_id, node.operator_version)
            if executor is None:
                record.node_results[node_id] = NodeExecutionResult(
                    node_id=node_id,
                    status="failed",
                    error=f"no local executor for '{node.operator_id}@{node.operator_version}'",
                )
                record.status = "failed"
                record.error = record.node_results[node_id].error
                return record

            node_inputs: dict[str, Any] = {}
            for src_node, src_port, tgt_port in incoming_edges.get(node_id, []):
                ref_key = artifact_refs[(src_node, src_port)]
                node_inputs[tgt_port] = self._read_artifact(ref_key)

            try:
                exec_params = dict(node.parameters)
                if node.operator_id == "sample.load":
                    if "dataset_id" in exec_params and exec_params["dataset_id"]:
                        if self._dataset_resolver is None:
                            raise ValueError("dataset_id requires a project dataset resolver")
                        resolved = self._dataset_resolver(
                            project_id, str(exec_params["dataset_id"])
                        )
                        exec_params["_resolved_dataset_path"] = str(resolved)
                    if self._allow_local_paths:
                        exec_params["_allow_local_paths"] = True
                outputs = executor(node_inputs, exec_params)
                node_artifacts: dict[str, str] = {}
                summary: dict[str, Any] = {}
                for port_name, payload in outputs.items():
                    key = self._write_artifact(
                        project_id, actual_run_id, node_id, port_name, payload
                    )
                    artifact_refs[(node_id, port_name)] = key
                    node_artifacts[port_name] = key
                    if isinstance(payload, dict) and "rows" in payload and "columns" in payload:
                        summary[port_name] = {
                            "columns": payload["columns"],
                            "row_count": len(payload["rows"]),
                            "rows_preview": payload["rows"][:20],
                        }
                record.node_results[node_id] = NodeExecutionResult(
                    node_id=node_id,
                    status="succeeded",
                    artifact_keys=node_artifacts,
                    summary=summary,
                )
            except Exception as exc:
                record.node_results[node_id] = NodeExecutionResult(
                    node_id=node_id,
                    status="failed",
                    error=str(exc),
                )
                record.status = "failed"
                record.error = str(exc)
                return record

        record.status = "succeeded"
        return record
