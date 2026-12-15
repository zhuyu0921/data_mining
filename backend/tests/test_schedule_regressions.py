"""Regression coverage for semantic cron checks and independent schedules."""

import json

import pytest
from fastapi import HTTPException

from dm_platform.config import settings
from dm_platform.services.jobs import validate_cron


@pytest.mark.parametrize(
    "cron",
    [
        "99 99 * * *",
        "60 * * * *",
        "* 24 * * *",
        "* * 0 * *",
        "* * 32 * *",
        "* * * 0 *",
        "* * * 13 *",
        "* * * * 8",
        "*/0 * * * *",
        "*/61 * * * *",
        "5-1 * * * *",
        "1,,2 * * * *",
        "1/ * * * *",
        "*/-1 * * * *",
        "1-2-3 * * * *",
    ],
)
def test_invalid_cron_semantics_are_rejected(cron):
    with pytest.raises(HTTPException) as error:
        validate_cron(cron)
    assert error.value.status_code == 422


@pytest.mark.parametrize(
    "cron", ["0 2 * * *", "*/15 0-23 * * 0,7", "5/10 * * * *", "0 0 1,15 1-12 *", "0-59/2 * * * *"]
)
def test_supported_numeric_cron_is_preserved(cron):
    assert validate_cron(cron) == cron


def test_two_schedules_of_one_workflow_have_stable_independent_dag_ids(
    harness, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    harness.as_user("owner")
    prefix = "/services/dm-platform-api/api"
    project = harness.client.post(prefix + "/projects", json={"name": "Schedule regression"}).json()
    workflow = harness.client.post(
        prefix + "/workflows",
        json={
            "project_id": project["id"],
            "name": "Independent clocks",
            "spec": {
                "id": "regression",
                "version": "1.0.0",
                "nodes": [
                    {
                        "id": "load",
                        "operator_id": "sample.load",
                        "operator_version": "1.0.0",
                        "parameters": {"rows": [{"a": 1}]},
                    }
                ],
                "edges": [],
            },
        },
    ).json()
    path = prefix + "/workflows/" + workflow["id"] + "/schedule"
    first = harness.client.post(path, json={"cron": "0 2 * * *"})
    second = harness.client.post(path, json={"cron": "0 3 * * *"})
    assert first.status_code == second.status_code == 201
    a, b = first.json(), second.json()
    assert a["airflow_dag_id"] != b["airflow_dag_id"]
    assert a["id"].replace("-", "") in a["airflow_dag_id"]
    entries = json.loads((tmp_path / "airflow/schedules.json").read_text())
    assert len(entries) == 2
    assert len({entry["dag_id"] for entry in entries}) == 2
    assert (
        harness.client.patch(prefix + "/schedules/" + a["id"], json={"enabled": False}).status_code
        == 200
    )
    remaining = json.loads((tmp_path / "airflow/schedules.json").read_text())
    assert [entry["dag_id"] for entry in remaining] == [b["airflow_dag_id"]]
