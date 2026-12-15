"""Tests for typed workflow DAG validation and project authorization."""

from __future__ import annotations

from dm_platform.workflows.builtins import build_builtin_catalog
from dm_platform.workflows.spec import (
    OperatorDefinition,
    PortDefinition,
    WorkflowEdge,
    WorkflowNode,
    WorkflowSpec,
)
from dm_platform.workflows.validation import WorkflowValidator


def _valid_two_node_spec() -> WorkflowSpec:
    return WorkflowSpec(
        id="wf-sales",
        version="1.0.0",
        nodes=[
            WorkflowNode(
                id="load",
                operator_id="sample.load",
                operator_version="1.0.0",
                parameters={"rows": [{"region": "east", "amount": 10}]},
            ),
            WorkflowNode(
                id="filter",
                operator_id="sample.filter",
                operator_version="1.0.0",
                parameters={"column": "region", "op": "eq", "value": "east"},
            ),
        ],
        edges=[
            WorkflowEdge(
                source_node="load",
                source_port="table",
                target_node="filter",
                target_port="table",
            )
        ],
    )


def test_valid_two_node_graph_passes() -> None:
    catalog = build_builtin_catalog()
    report = WorkflowValidator.validate(_valid_two_node_spec(), catalog)
    assert report.valid is True
    assert report.issues == []
    assert report.execution_order == ["load", "filter"]


def test_cycle_is_rejected() -> None:
    catalog = build_builtin_catalog()
    spec = WorkflowSpec(
        id="wf-cycle",
        nodes=[
            WorkflowNode(
                id="a",
                operator_id="sample.filter",
                operator_version="1.0.0",
                parameters={"column": "x", "value": 1},
            ),
            WorkflowNode(
                id="b",
                operator_id="sample.filter",
                operator_version="1.0.0",
                parameters={"column": "x", "value": 2},
            ),
        ],
        edges=[
            WorkflowEdge(
                source_node="a", source_port="table", target_node="b", target_port="table"
            ),
            WorkflowEdge(
                source_node="b", source_port="table", target_node="a", target_port="table"
            ),
        ],
    )
    report = WorkflowValidator.validate(spec, catalog)
    assert report.valid is False
    assert any(issue.code == "cycle" for issue in report.issues)


def test_missing_required_parameter_is_rejected() -> None:
    catalog = build_builtin_catalog()
    spec = _valid_two_node_spec()
    spec.nodes[1].parameters = {"column": "region"}  # missing 'value'
    report = WorkflowValidator.validate(spec, catalog)
    assert report.valid is False
    assert any(issue.code == "missing_parameter" for issue in report.issues)


def test_unknown_operator_version_is_rejected() -> None:
    catalog = build_builtin_catalog()
    spec = _valid_two_node_spec()
    spec.nodes[0].operator_version = "9.9.9"
    report = WorkflowValidator.validate(spec, catalog)
    assert report.valid is False
    assert any(issue.code == "unknown_operator" for issue in report.issues)


def test_incompatible_port_type_is_rejected() -> None:
    catalog = build_builtin_catalog()
    catalog.register(
        OperatorDefinition(
            id="sample.model_train",
            version="1.0.0",
            display_name="Train Model",
            inputs=[PortDefinition(name="model", data_type="model", required=True)],
            outputs=[],
            parameters={},
        )
    )
    spec = WorkflowSpec(
        id="wf-bad-port",
        nodes=[
            WorkflowNode(
                id="load",
                operator_id="sample.load",
                operator_version="1.0.0",
                parameters={"rows": [{"a": 1}]},
            ),
            WorkflowNode(
                id="train",
                operator_id="sample.model_train",
                operator_version="1.0.0",
                parameters={},
            ),
        ],
        edges=[
            WorkflowEdge(
                source_node="load",
                source_port="table",
                target_node="train",
                target_port="model",
            )
        ],
    )
    report = WorkflowValidator.validate(spec, catalog)
    assert report.valid is False
    assert any(issue.code == "incompatible_port_type" for issue in report.issues)


def test_unauthorized_project_edit_cannot_create_workflow(harness) -> None:
    viewer_id = harness.seed_user("viewer")
    harness.as_user("owner")
    created = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "Shared"}
    )
    assert created.status_code == 201
    project_id = created.json()["id"]

    granted = harness.client.put(
        f"/services/dm-platform-api/api/projects/{project_id}/members/{viewer_id}",
        json={"access": "view"},
    )
    assert granted.status_code == 200

    harness.as_user("viewer")
    response = harness.client.post(
        "/services/dm-platform-api/api/workflows",
        json={
            "project_id": project_id,
            "name": "Unauthorized WF",
            "spec": _valid_two_node_spec().model_dump(),
        },
    )
    assert response.status_code == 403


def test_json_schema_constraints_minimum_pattern_nested_and_additional_properties() -> None:
    catalog = build_builtin_catalog()
    catalog.register(
        OperatorDefinition(
            id="strict.op",
            version="1.0.0",
            display_name="Strict Op",
            inputs=[],
            outputs=[],
            parameters={
                "type": "object",
                "additionalProperties": False,
                "required": ["rate", "tag", "nested"],
                "properties": {
                    "rate": {"type": "number", "minimum": 0, "maximum": 1},
                    "tag": {"type": "string", "pattern": "^[a-z0-9_-]+$"},
                    "nested": {
                        "type": "object",
                        "required": ["depth"],
                        "properties": {
                            "depth": {"type": "integer", "minimum": 1, "maximum": 10}
                        },
                    },
                },
            },
        )
    )
    bad_spec = WorkflowSpec(
        id="wf-strict-bad",
        nodes=[
            WorkflowNode(
                id="n1",
                operator_id="strict.op",
                operator_version="1.0.0",
                parameters={
                    "rate": 1.5,
                    "tag": "BAD TAG!",
                    "nested": {"depth": 0},
                    "extra": True,
                },
            )
        ],
        edges=[],
    )
    report = WorkflowValidator.validate(bad_spec, catalog)
    assert report.valid is False
    codes = {i.code for i in report.issues}
    assert "invalid_parameter_value" in codes
    assert "unexpected_parameter" in codes
    assert len(report.issues) >= 4
