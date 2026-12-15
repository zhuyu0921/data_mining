from __future__ import annotations

import json
from datetime import UTC, datetime

from dm_platform.config import settings
from dm_platform.models.dataset import Dataset
from dm_platform.models.job import ScheduledJob
from dm_platform.models.workflow import WorkflowRun

BASE = "/services/dm-platform-api/api"


def _project(harness, username: str = "alice") -> str:
    harness.seed_user(username)
    harness.as_user(username)
    response = harness.client.post(f"{BASE}/projects", json={"name": f"{username}-project"})
    assert response.status_code == 201
    return response.json()["id"]


def _dataset(harness, project_id: str, *, name: str = "data.csv", content: bytes = b"a,b\n1,2\n"):
    response = harness.client.post(
        f"{BASE}/projects/{project_id}/datasets",
        files={"file": (name, content, "text/csv")},
    )
    assert response.status_code == 201
    return response.json()


def _workflow(harness, project_id: str, *, name: str = "Flow") -> str:
    response = harness.client.post(
        f"{BASE}/workflows",
        json={
            "project_id": project_id,
            "name": name,
            "spec": {
                "id": f"{name.lower()}-spec",
                "nodes": [
                    {
                        "id": "load",
                        "operator_id": "sample.load",
                        "operator_version": "1.0.0",
                        "parameters": {"rows": [{"a": 1}]},
                        "position": {"x": 10, "y": 20},
                    }
                ],
                "edges": [],
            },
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_project_datasets_are_listed_newest_first_and_acl_scoped(harness, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    project_id = _project(harness)
    first = _dataset(harness, project_id, name="first.csv")
    second = _dataset(harness, project_id, name="second.csv")
    db = harness.session_factory()
    try:
        db.get(Dataset, first["id"]).created_at = datetime(2020, 1, 1, tzinfo=UTC)
        db.get(Dataset, second["id"]).created_at = datetime(2021, 1, 1, tzinfo=UTC)
        db.commit()
    finally:
        db.close()

    response = harness.client.get(f"{BASE}/projects/{project_id}/datasets")
    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [second["id"], first["id"]]

    harness.seed_user("outsider")
    harness.as_user("outsider")
    assert harness.client.get(f"{BASE}/projects/{project_id}/datasets").status_code == 404


def test_preview_infers_types_and_missing_values(harness, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    project_id = _project(harness)
    dataset = _dataset(harness, project_id, content=b"name,count,active\nAda,3,true\nBob,,false\n")

    response = harness.client.get(f"{BASE}/datasets/{dataset['id']}/preview")

    assert response.status_code == 200
    assert response.json() == {
        "columns": ["name", "count", "active"],
        "rows": [["Ada", "3", "true"], ["Bob", "", "false"]],
        "sampled_rows": 2,
        "truncated": False,
        "fields": [
            {"name": "name", "type": "string", "missing_count": 0, "missing_ratio": 0.0},
            {"name": "count", "type": "number", "missing_count": 1, "missing_ratio": 0.5},
            {"name": "active", "type": "boolean", "missing_count": 0, "missing_ratio": 0.0},
        ],
    }


def test_preview_supports_bom_csv_and_tsv_and_rejects_empty_headers(harness, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    project_id = _project(harness)
    bom = _dataset(harness, project_id, content=b"\xef\xbb\xbfname\nAda\n")
    tsv = _dataset(harness, project_id, name="tab.tsv", content=b"a\tb\n1\t2\n")
    empty_header = _dataset(harness, project_id, name="empty.csv", content=b"a,,c\n1,2,3\n")

    assert harness.client.get(f"{BASE}/datasets/{bom['id']}/preview").json()["columns"] == ["name"]
    assert harness.client.get(f"{BASE}/datasets/{tsv['id']}/preview").json()["rows"] == [["1", "2"]]
    assert harness.client.get(f"{BASE}/datasets/{empty_header['id']}/preview").status_code == 422


def test_preview_enforces_rows_columns_bytes_and_malformed_csv(harness, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    project_id = _project(harness)
    body = b"value\n" + b"x\n" * 105
    dataset = _dataset(harness, project_id, content=body)
    preview = harness.client.get(f"{BASE}/datasets/{dataset['id']}/preview")
    assert preview.status_code == 200
    assert preview.json()["sampled_rows"] == 100
    assert preview.json()["truncated"] is True

    bad = _dataset(harness, project_id, name="bad.csv", content=b"a,a\n1,2\n")
    assert harness.client.get(f"{BASE}/datasets/{bad['id']}/preview").status_code == 422

    malformed = _dataset(harness, project_id, name="malformed.csv", content=b"a,b\n1\n")
    assert harness.client.get(f"{BASE}/datasets/{malformed['id']}/preview").status_code == 422

    long_header = _dataset(
        harness,
        project_id,
        name="long-header.csv",
        content=(b"h" * 65_537) + b"\n1\n",
    )
    assert harness.client.get(f"{BASE}/datasets/{long_header['id']}/preview").status_code == 422


def test_preview_checks_acl_before_opening_storage_and_handles_formats(
    harness, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    project_id = _project(harness)
    csv_data = _dataset(harness, project_id)
    unsupported = _dataset(harness, project_id, name="data.json", content=b"{}")
    harness.seed_user("outsider")
    harness.as_user("outsider")
    assert harness.client.get(f"{BASE}/datasets/{csv_data['id']}/preview").status_code == 404
    harness.as_user("alice")
    assert harness.client.get(f"{BASE}/datasets/{unsupported['id']}/preview").status_code == 415

    db = harness.session_factory()
    try:
        row = db.get(Dataset, csv_data["id"])
        (tmp_path / row.storage_key).unlink()
        assert harness.client.get(f"{BASE}/datasets/{csv_data['id']}/preview").status_code == 404
    finally:
        db.close()


def test_validate_workflow_allows_readers_without_executing_and_checks_coordinates(harness):
    project_id = _project(harness)
    viewer_id = harness.seed_user("viewer")
    harness.client.put(f"{BASE}/projects/{project_id}/members/{viewer_id}", json={"access": "view"})
    harness.as_user("viewer")
    spec = {
        "id": "validate-me",
        "nodes": [
            {
                "id": "load",
                "operator_id": "sample.load",
                "operator_version": "1.0.0",
                "parameters": {"rows": []},
                "position": {"x": 25, "y": -30},
            }
        ],
        "edges": [],
    }
    response = harness.client.post(
        f"{BASE}/workflows/validate", json={"project_id": project_id, "spec": spec}
    )
    assert response.status_code == 200
    assert response.json() == {"valid": True, "issues": [], "execution_order": ["load"]}

    spec["nodes"][0]["position"]["x"] = 100001
    assert (
        harness.client.post(
            f"{BASE}/workflows/validate", json={"project_id": project_id, "spec": spec}
        ).status_code
        == 422
    )


def test_update_workflow_requires_write_and_preserves_owner_project(harness):
    project_id = _project(harness)
    workflow_id = _workflow(harness, project_id)
    viewer_id = harness.seed_user("viewer")
    harness.client.put(f"{BASE}/projects/{project_id}/members/{viewer_id}", json={"access": "view"})
    harness.as_user("viewer")
    payload = {
        "name": "Renamed",
        "spec": {
            "id": "updated",
            "nodes": [
                {
                    "id": "load",
                    "operator_id": "sample.load",
                    "operator_version": "1.0.0",
                    "parameters": {"rows": []},
                }
            ],
            "edges": [],
        },
    }
    assert harness.client.put(f"{BASE}/workflows/{workflow_id}", json=payload).status_code == 403

    harness.as_user("alice")
    updated = harness.client.put(f"{BASE}/workflows/{workflow_id}", json=payload)
    assert updated.status_code == 200
    assert updated.json()["name"] == "Renamed"
    assert updated.json()["project_id"] == project_id
    assert updated.json()["spec"]["id"] == "updated"


def test_run_history_is_project_scoped_and_newest_first(harness):
    project_id = _project(harness)
    workflow_id = _workflow(harness, project_id)
    actor_id = harness.seed_user("alice")
    db = harness.session_factory()
    try:
        runs = [
            WorkflowRun(
                workflow_id=workflow_id,
                project_id=project_id,
                triggered_by=actor_id,
                status=f"s{i}",
                created_at=datetime(2020 + i, 1, 1, tzinfo=UTC),
            )
            for i in range(2)
        ]
        db.add_all(runs)
        db.commit()
        ids = [run.id for run in runs]
    finally:
        db.close()
    listed = harness.client.get(f"{BASE}/workflows/{workflow_id}/runs")
    assert listed.status_code == 200
    assert [run["id"] for run in listed.json()] == list(reversed(ids))


def test_schedule_list_and_toggle_enforce_project_acl_and_sync_manifest(
    harness, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    project_id = _project(harness)
    workflow_id = _workflow(harness, project_id)
    owner_id = harness.seed_user("alice")
    db = harness.session_factory()
    try:
        schedule = ScheduledJob(
            workflow_id=workflow_id,
            project_id=project_id,
            created_by=owner_id,
            cron="0 2 * * *",
            airflow_dag_id="dag",
            enabled=True,
        )
        db.add(schedule)
        db.commit()
        schedule_id = schedule.id
    finally:
        db.close()

    listed = harness.client.get(f"{BASE}/schedules", params={"project_id": project_id})
    assert listed.status_code == 200 and listed.json()[0]["id"] == schedule_id
    updated = harness.client.patch(f"{BASE}/schedules/{schedule_id}", json={"enabled": False})
    assert updated.status_code == 200 and updated.json()["enabled"] is False
    manifest = json.loads((tmp_path / "airflow/schedules.json").read_text())
    assert manifest == []

    viewer_id = harness.seed_user("viewer")
    harness.client.put(f"{BASE}/projects/{project_id}/members/{viewer_id}", json={"access": "view"})
    harness.as_user("viewer")
    assert (
        harness.client.get(f"{BASE}/schedules", params={"project_id": project_id}).status_code
        == 200
    )
    assert (
        harness.client.patch(f"{BASE}/schedules/{schedule_id}", json={"enabled": True}).status_code
        == 403
    )


def test_add_project_member_by_existing_username_and_authorize_before_lookup(harness):
    project_id = _project(harness)
    harness.seed_user("bob")
    response = harness.client.post(
        f"{BASE}/projects/{project_id}/members", json={"username": "bob", "access": "edit"}
    )
    assert response.status_code == 200
    assert response.json()["username"] == "bob"
    assert response.json()["access"] == "edit"

    viewer_id = harness.seed_user("viewer")
    harness.client.put(f"{BASE}/projects/{project_id}/members/{viewer_id}", json={"access": "view"})
    harness.as_user("viewer")
    denied = harness.client.post(
        f"{BASE}/projects/{project_id}/members",
        json={"username": "does-not-exist", "access": "view"},
    )
    assert denied.status_code == 403


def test_workflow_position_is_optional_compatible_and_bounded(harness):
    project_id = _project(harness)
    workflow_id = _workflow(harness, project_id)
    fetched = harness.client.get(f"{BASE}/workflows/{workflow_id}")
    assert fetched.status_code == 200
    assert fetched.json()["spec"]["nodes"][0]["position"] == {"x": 10.0, "y": 20.0}

    spec = {
        "id": "old",
        "nodes": [
            {
                "id": "load",
                "operator_id": "sample.load",
                "operator_version": "1.0.0",
                "parameters": {"rows": []},
            }
        ],
        "edges": [],
    }
    assert (
        harness.client.post(
            f"{BASE}/workflows/validate", json={"project_id": project_id, "spec": spec}
        ).json()["valid"]
        is True
    )
