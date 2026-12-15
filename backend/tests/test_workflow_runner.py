"""Tests for deterministic local workflow execution and API runs."""

from __future__ import annotations

from dm_platform.config import settings
from dm_platform.services.storage import StorageService
from dm_platform.workflows.runner import WorkflowRunner
from dm_platform.workflows.spec import WorkflowEdge, WorkflowNode, WorkflowSpec


def _sales_pipeline_spec() -> WorkflowSpec:
    return WorkflowSpec(
        id="wf-sales-agg",
        version="1.0.0",
        nodes=[
            WorkflowNode(
                id="load",
                operator_id="sample.load",
                operator_version="1.0.0",
                parameters={
                    "rows": [
                        {"region": "east", "amount": 100},
                        {"region": "east", "amount": 150},
                        {"region": "west", "amount": 50},
                        {"region": "west", "amount": 200},
                    ]
                },
            ),
            WorkflowNode(
                id="filter",
                operator_id="sample.filter",
                operator_version="1.0.0",
                parameters={"column": "amount", "op": "gte", "value": 100},
            ),
            WorkflowNode(
                id="agg",
                operator_id="sample.group_by",
                operator_version="1.0.0",
                parameters={"group_by": "region", "agg_column": "amount", "agg": "sum"},
            ),
        ],
        edges=[
            WorkflowEdge(
                source_node="load",
                source_port="table",
                target_node="filter",
                target_port="table",
            ),
            WorkflowEdge(
                source_node="filter",
                source_port="table",
                target_node="agg",
                target_port="table",
            ),
        ],
    )


def test_runner_executes_builtin_pipeline_and_persists_artifacts(tmp_path) -> None:
    storage = StorageService(root=str(tmp_path))
    runner = WorkflowRunner(storage=storage)

    record = runner.run(
        _sales_pipeline_spec(),
        project_id="proj-1",
        user_id="user-1",
    )

    assert record.status == "succeeded"
    assert set(record.node_results.keys()) == {"load", "filter", "agg"}
    agg_summary = record.node_results["agg"].summary["table"]
    assert agg_summary["columns"] == ["region", "sum_amount"]
    assert agg_summary["row_count"] == 2
    assert agg_summary["rows_preview"] == [
        {"region": "east", "sum_amount": 250.0},
        {"region": "west", "sum_amount": 200.0},
    ]
    # Artifacts are persisted as files under storage root.
    artifact_key = record.node_results["agg"].artifact_keys["table"]
    assert storage.resolve(artifact_key).exists()


def test_workflows_api_create_list_get_and_run(harness, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    harness.as_user("alice")
    project_id = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "Sales"}
    ).json()["id"]

    ops_resp = harness.client.get("/services/dm-platform-api/api/operators")
    assert ops_resp.status_code == 200
    op_ids = {op["id"] for op in ops_resp.json()["operators"]}
    assert {"sample.load", "sample.filter", "sample.group_by"}.issubset(op_ids)

    create_resp = harness.client.post(
        "/services/dm-platform-api/api/workflows",
        json={
            "project_id": project_id,
            "name": "Sales Pipeline",
            "spec": _sales_pipeline_spec().model_dump(),
        },
    )
    assert create_resp.status_code == 201
    workflow_id = create_resp.json()["id"]

    list_resp = harness.client.get(
        "/services/dm-platform-api/api/workflows", params={"project_id": project_id}
    )
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    get_resp = harness.client.get(f"/services/dm-platform-api/api/workflows/{workflow_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["name"] == "Sales Pipeline"

    run_resp = harness.client.post(
        f"/services/dm-platform-api/api/workflows/{workflow_id}/runs"
    )
    assert run_resp.status_code == 201
    run_body = run_resp.json()
    assert run_body["status"] == "succeeded"
    assert run_body["node_results"]["agg"]["summary"]["table"]["row_count"] == 2


def test_workflow_api_rejects_arbitrary_csv_path_and_cross_project_dataset(
    harness, tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    secret_file = tmp_path / "secret.csv"
    secret_file.write_text("col\nsecret\n", encoding="utf-8")

    # Project A (owner: alice) uploads a dataset.
    harness.as_user("alice")
    proj_a = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "ProjA"}
    ).json()["id"]
    upload_a = harness.client.post(
        f"/services/dm-platform-api/api/projects/{proj_a}/datasets",
        files={"file": ("a.csv", b"region,amount\neast,100\n", "text/csv")},
    )
    assert upload_a.status_code == 201
    dataset_a = upload_a.json()["id"]

    # Project B (owner: bob) tries to read secret_file via csv_path -> must fail.
    harness.as_user("bob")
    proj_b = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "ProjB"}
    ).json()["id"]
    wf_csv = harness.client.post(
        "/services/dm-platform-api/api/workflows",
        json={
            "project_id": proj_b,
            "name": "Arbitrary Path",
            "spec": {
                "id": "wf-csv",
                "version": "1.0.0",
                "nodes": [
                    {
                        "id": "load",
                        "operator_id": "sample.load",
                        "operator_version": "1.0.0",
                        "parameters": {"csv_path": str(secret_file)},
                    }
                ],
                "edges": [],
            },
        },
    ).json()
    run_csv = harness.client.post(
        f"/services/dm-platform-api/api/workflows/{wf_csv['id']}/runs"
    )
    assert run_csv.status_code == 201
    assert run_csv.json()["status"] == "failed"
    assert "csv_path is not permitted" in run_csv.json()["error"]

    # Project B tries to load Project A's dataset_id -> must fail.
    wf_cross = harness.client.post(
        "/services/dm-platform-api/api/workflows",
        json={
            "project_id": proj_b,
            "name": "Cross Project Dataset",
            "spec": {
                "id": "wf-cross",
                "version": "1.0.0",
                "nodes": [
                    {
                        "id": "load",
                        "operator_id": "sample.load",
                        "operator_version": "1.0.0",
                        "parameters": {"dataset_id": dataset_a},
                    }
                ],
                "edges": [],
            },
        },
    ).json()
    run_cross = harness.client.post(
        f"/services/dm-platform-api/api/workflows/{wf_cross['id']}/runs"
    )
    assert run_cross.status_code == 201
    assert run_cross.json()["status"] == "failed"
    assert "not found in project" in run_cross.json()["error"]

    # Project A loading its own dataset_id -> must succeed.
    harness.as_user("alice")
    wf_own = harness.client.post(
        "/services/dm-platform-api/api/workflows",
        json={
            "project_id": proj_a,
            "name": "Own Dataset",
            "spec": {
                "id": "wf-own",
                "version": "1.0.0",
                "nodes": [
                    {
                        "id": "load",
                        "operator_id": "sample.load",
                        "operator_version": "1.0.0",
                        "parameters": {"dataset_id": dataset_a},
                    }
                ],
                "edges": [],
            },
        },
    ).json()
    run_own = harness.client.post(
        f"/services/dm-platform-api/api/workflows/{wf_own['id']}/runs"
    )
    assert run_own.status_code == 201
    assert run_own.json()["status"] == "succeeded"
    assert run_own.json()["node_results"]["load"]["summary"]["table"]["row_count"] == 1
