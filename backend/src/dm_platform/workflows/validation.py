"""Static validation for platform-owned typed workflow graphs."""

from __future__ import annotations

import re
from collections import defaultdict, deque
from typing import Any

from dm_platform.workflows.spec import (
    OperatorCatalog,
    OperatorDefinition,
    ValidationIssue,
    ValidationReport,
    WorkflowSpec,
)

_JSON_TYPE_CHECKS: dict[str, tuple[type, ...]] = {
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "array": (list,),
    "object": (dict,),
}


def _check_param_type(value: Any, expected_type: str) -> bool:
    if expected_type == "integer" and isinstance(value, bool):
        return False
    if expected_type == "number" and isinstance(value, bool):
        return False
    allowed = _JSON_TYPE_CHECKS.get(expected_type)
    if allowed is None:
        return True
    return isinstance(value, allowed)


def _validate_schema_value(
    node_id: str,
    field_path: str,
    value: Any,
    schema: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    if not isinstance(schema, dict):
        return

    expected_type = schema.get("type")
    if expected_type and value is not None and not _check_param_type(value, expected_type):
        issues.append(
            ValidationIssue(
                code="invalid_parameter_type",
                message=(
                    f"node '{node_id}' parameter '{field_path}' expected type '{expected_type}'"
                ),
                node_id=node_id,
            )
        )
        return

    enum_vals = schema.get("enum")
    if enum_vals is not None and value not in enum_vals:
        issues.append(
            ValidationIssue(
                code="invalid_parameter_value",
                message=(
                    f"node '{node_id}' parameter '{field_path}' must be one of {enum_vals}"
                ),
                node_id=node_id,
            )
        )

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        minimum = schema.get("minimum")
        maximum = schema.get("maximum")
        if minimum is not None and value < minimum:
            issues.append(
                ValidationIssue(
                    code="invalid_parameter_value",
                    message=(
                        f"node '{node_id}' parameter '{field_path}' must be >= {minimum}"
                    ),
                    node_id=node_id,
                )
            )
        if maximum is not None and value > maximum:
            issues.append(
                ValidationIssue(
                    code="invalid_parameter_value",
                    message=(
                        f"node '{node_id}' parameter '{field_path}' must be <= {maximum}"
                    ),
                    node_id=node_id,
                )
            )

    if isinstance(value, str):
        min_len = schema.get("minLength")
        max_len = schema.get("maxLength")
        pattern = schema.get("pattern")
        if min_len is not None and len(value) < min_len:
            issues.append(
                ValidationIssue(
                    code="invalid_parameter_value",
                    message=(
                        f"node '{node_id}' parameter '{field_path}' length must be >= {min_len}"
                    ),
                    node_id=node_id,
                )
            )
        if max_len is not None and len(value) > max_len:
            issues.append(
                ValidationIssue(
                    code="invalid_parameter_value",
                    message=(
                        f"node '{node_id}' parameter '{field_path}' length must be <= {max_len}"
                    ),
                    node_id=node_id,
                )
            )
        if pattern is not None and re.search(pattern, value) is None:
            issues.append(
                ValidationIssue(
                    code="invalid_parameter_value",
                    message=(
                        f"node '{node_id}' parameter '{field_path}' does not match '{pattern}'"
                    ),
                    node_id=node_id,
                )
            )

    if isinstance(value, dict):
        required = schema.get("required") or []
        properties = schema.get("properties") or {}
        for req_key in required:
            if req_key not in value or value[req_key] is None or value[req_key] == "":
                sub_path = f"{field_path}.{req_key}" if field_path else req_key
                issues.append(
                    ValidationIssue(
                        code="missing_parameter",
                        message=f"node '{node_id}' is missing required parameter '{sub_path}'",
                        node_id=node_id,
                    )
                )
        if schema.get("additionalProperties") is False:
            for key in value:
                if key not in properties:
                    sub_path = f"{field_path}.{key}" if field_path else key
                    issues.append(
                        ValidationIssue(
                            code="unexpected_parameter",
                            message=f"node '{node_id}' does not allow parameter '{sub_path}'",
                            node_id=node_id,
                        )
                    )
        for key, sub_val in value.items():
            if key in properties:
                sub_path = f"{field_path}.{key}" if field_path else key
                _validate_schema_value(node_id, sub_path, sub_val, properties[key], issues)

    if isinstance(value, list):
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, item in enumerate(value):
                _validate_schema_value(
                    node_id, f"{field_path}[{idx}]", item, item_schema, issues
                )


def _validate_parameters(
    node_id: str,
    params: dict[str, Any],
    schema: dict[str, Any],
    issues: list[ValidationIssue],
) -> None:
    if not schema:
        return
    _validate_schema_value(node_id, "", params, schema, issues)


class WorkflowValidator:
    """Validate DAG structure, operator versions, port compatibility, and parameters."""

    @staticmethod
    def validate(spec: WorkflowSpec, catalog: OperatorCatalog) -> ValidationReport:
        issues: list[ValidationIssue] = []

        if not spec.nodes:
            issues.append(
                ValidationIssue(
                    code="empty_workflow",
                    message="workflow must have at least one node",
                )
            )
            return ValidationReport(valid=False, issues=issues)

        node_defs: dict[str, OperatorDefinition] = {}
        seen_ids: set[str] = set()
        for node in spec.nodes:
            if node.id in seen_ids:
                issues.append(
                    ValidationIssue(
                        code="duplicate_node",
                        message=f"duplicate node id '{node.id}'",
                        node_id=node.id,
                    )
                )
                continue
            seen_ids.add(node.id)
            op_def = catalog.get(node.operator_id, node.operator_version)
            if op_def is None:
                issues.append(
                    ValidationIssue(
                        code="unknown_operator",
                        message=(
                            f"unknown operator '{node.operator_id}@{node.operator_version}'"
                        ),
                        node_id=node.id,
                    )
                )
                continue
            node_defs[node.id] = op_def
            _validate_parameters(node.id, node.parameters, op_def.parameters, issues)

        adjacency: dict[str, list[str]] = defaultdict(list)
        in_degree: dict[str, int] = {node.id: 0 for node in spec.nodes}
        connected_inputs: dict[str, set[str]] = defaultdict(set)

        for edge in spec.edges:
            if edge.source_node not in seen_ids:
                issues.append(
                    ValidationIssue(
                        code="unknown_edge_node",
                        message=f"edge source node '{edge.source_node}' does not exist",
                    )
                )
                continue
            if edge.target_node not in seen_ids:
                issues.append(
                    ValidationIssue(
                        code="unknown_edge_node",
                        message=f"edge target node '{edge.target_node}' does not exist",
                    )
                )
                continue
            if edge.source_node == edge.target_node:
                issues.append(
                    ValidationIssue(
                        code="cycle",
                        message=f"self-loop on node '{edge.source_node}'",
                        node_id=edge.source_node,
                    )
                )
                continue

            src_def = node_defs.get(edge.source_node)
            tgt_def = node_defs.get(edge.target_node)
            if src_def is not None and tgt_def is not None:
                src_port = next(
                    (p for p in src_def.outputs if p.name == edge.source_port), None
                )
                tgt_port = next(
                    (p for p in tgt_def.inputs if p.name == edge.target_port), None
                )
                if src_port is None:
                    issues.append(
                        ValidationIssue(
                            code="unknown_port",
                            message=(
                                f"unknown output port '{edge.source_port}' "
                                f"on node '{edge.source_node}'"
                            ),
                            node_id=edge.source_node,
                        )
                    )
                if tgt_port is None:
                    issues.append(
                        ValidationIssue(
                            code="unknown_port",
                            message=(
                                f"unknown input port '{edge.target_port}' "
                                f"on node '{edge.target_node}'"
                            ),
                            node_id=edge.target_node,
                        )
                    )
                if (
                    src_port is not None
                    and tgt_port is not None
                    and src_port.data_type != tgt_port.data_type
                ):
                    issues.append(
                        ValidationIssue(
                            code="incompatible_port_type",
                            message=(
                                f"port type mismatch: '{edge.source_node}.{edge.source_port}'"
                                f" ({src_port.data_type}) -> "
                                f"'{edge.target_node}.{edge.target_port}'"
                                f" ({tgt_port.data_type})"
                            ),
                            node_id=edge.target_node,
                        )
                    )

            connected_inputs[edge.target_node].add(edge.target_port)
            adjacency[edge.source_node].append(edge.target_node)
            in_degree[edge.target_node] += 1

        for node_id, op_def in node_defs.items():
            for port in op_def.inputs:
                if port.required and port.name not in connected_inputs[node_id]:
                    issues.append(
                        ValidationIssue(
                            code="missing_input_edge",
                            message=(
                                f"required input port '{port.name}' "
                                f"on node '{node_id}' is not connected"
                            ),
                            node_id=node_id,
                        )
                    )

        # Kahn's topological sort for cycle detection.
        queue = deque(node_id for node_id, deg in in_degree.items() if deg == 0)
        order: list[str] = []
        while queue:
            current = queue.popleft()
            order.append(current)
            for neighbor in adjacency[current]:
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)

        if len(order) != len(seen_ids):
            issues.append(
                ValidationIssue(
                    code="cycle",
                    message="workflow graph contains a cycle",
                )
            )
            order = []

        return ValidationReport(
            valid=len(issues) == 0,
            issues=issues,
            execution_order=order,
        )
