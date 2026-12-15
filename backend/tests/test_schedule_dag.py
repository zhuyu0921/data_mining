"""Airflow registration must preserve independent legacy schedule identities."""

import json
import runpy
import sys
import types
from pathlib import Path


def test_legacy_schedules_create_independent_active_dags(tmp_path, monkeypatch):
    entries = [
        {"id": "aaa-111", "workflow_id": "workflow", "cron": "0 2 * * *", "dag_id": "legacy"},
        {"id": "bbb-222", "workflow_id": "workflow", "cron": "0 3 * * *", "dag_id": "legacy"},
    ]
    schedules = tmp_path / "schedules.json"
    schedules.write_text(json.dumps(entries))
    monkeypatch.setenv("PLATFORM_SCHEDULES_FILE", str(schedules))
    registered = []

    class DAG:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            registered.append(kwargs)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    airflow = types.ModuleType("airflow")
    airflow.DAG = DAG
    operators = types.ModuleType("airflow.operators")
    python = types.ModuleType("airflow.operators.python")
    python.PythonOperator = lambda **kwargs: None
    monkeypatch.setitem(sys.modules, "airflow", airflow)
    monkeypatch.setitem(sys.modules, "airflow.operators", operators)
    monkeypatch.setitem(sys.modules, "airflow.operators.python", python)
    result = runpy.run_path(
        str(Path(__file__).resolve().parents[2] / "airflow/dags/platform_workflow.py")
    )
    assert result["platform_workflow_aaa111"] is not result["platform_workflow_bbb222"]
    assert all(dag.get("is_paused_upon_creation") is False for dag in registered)
