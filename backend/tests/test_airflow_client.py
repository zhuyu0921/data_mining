"""Tests for Airflow REST client triggering platform-owned workflow DAGs."""

from __future__ import annotations

import io
import json

from dm_platform.services.airflow import AirflowClient


class _FakeResponse:
    def __init__(self, body: dict) -> None:
        self._buf = io.BytesIO(json.dumps(body).encode("utf-8"))

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_airflow_client_triggers_platform_workflow_dag() -> None:
    seen = {}

    def fake_opener(request, timeout=None):
        seen["url"] = request.full_url
        seen["method"] = request.get_method()
        seen["body"] = json.loads(request.data.decode("utf-8"))
        seen["auth"] = request.get_header("Authorization")
        return _FakeResponse({"dag_run_id": "dm_run-123"})

    client = AirflowClient(
        base_url="http://airflow-webserver:8080",
        username="airflow",
        password="secret",
        opener=fake_opener,
    )
    run_id = client.trigger(workflow_id="wf-1", project_id="proj-1", run_id="run-123")

    assert run_id == "dm_run-123"
    assert seen["url"] == "http://airflow-webserver:8080/api/v1/dags/platform_workflow/dagRuns"
    assert seen["method"] == "POST"
    assert seen["body"]["conf"] == {
        "workflow_id": "wf-1",
        "project_id": "proj-1",
        "run_id": "run-123",
    }
    assert seen["auth"].startswith("Basic ")


def test_airflow_client_cancels_dag_run() -> None:
    seen = {}

    def fake_opener(request, timeout=None):
        seen["url"] = request.full_url
        seen["method"] = request.get_method()
        seen["body"] = json.loads(request.data.decode("utf-8"))
        return _FakeResponse({"state": "failed"})

    client = AirflowClient(
        base_url="http://airflow-webserver:8080",
        username="airflow",
        password="secret",
        opener=fake_opener,
    )
    client.cancel("dm_run-123")
    assert seen["method"] == "PATCH"
    assert seen["url"] == "http://airflow-webserver:8080/api/v1/dags/platform_workflow/dagRuns/dm_run-123"
    assert seen["body"] == {"state": "failed"}
