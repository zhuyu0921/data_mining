"""Airflow DAGs that trigger the platform-owned workflow runner via internal API.

- ``platform_workflow`` handles on-demand triggered runs via ``dag_run.conf``.
- Scheduled workflows synced to ``PLATFORM_SCHEDULES_FILE`` dynamically register
  cron-scheduled DAGs with ``schedule=<cron>``.
"""

from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime
from pathlib import Path


def load_schedule_entries(schedules_file: str | None = None) -> list[dict]:
    path = Path(
        schedules_file
        or os.environ.get(
            "PLATFORM_SCHEDULES_FILE", "/var/lib/dm-platform/airflow/schedules.json"
        )
    )
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return list(data) if isinstance(data, list) else []
    except Exception:
        return []


def invoke_platform_workflow(
    workflow_id: str | None = None,
    schedule_id: str | None = None,
    **context,
) -> dict:
    """Call the private internal runner endpoint using the service token."""
    dag_run = context.get("dag_run")
    conf = (dag_run.conf if dag_run else {}) or {}
    target_workflow_id = workflow_id or conf.get("workflow_id")
    if not target_workflow_id:
        raise ValueError("workflow_id is required")

    target_schedule_id = schedule_id or conf.get("schedule_id")
    target_job_id = conf.get("run_id")
    airflow_run_id = getattr(dag_run, "run_id", None) if dag_run else None

    api_base = os.environ.get("PLATFORM_API_INTERNAL_URL", "http://api:8000").rstrip("/")
    token = os.environ.get("PLATFORM_RUNNER_TOKEN", "")
    url = (
        f"{api_base}/services/dm-platform-api/api/workflows/internal/"
        f"{target_workflow_id}/runs"
    )
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    body = json.dumps(
        {
            "schedule_id": target_schedule_id,
            "airflow_run_id": airflow_run_id,
            "job_id": target_job_id,
        }
    ).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=300) as resp:
        return json.loads(resp.read().decode("utf-8"))


try:
    from airflow import DAG
    from airflow.operators.python import PythonOperator

    with DAG(
        dag_id="platform_workflow",
        start_date=datetime(2026, 1, 1),
        schedule=None,
        is_paused_upon_creation=False,
        catchup=False,
        tags=["dm-platform"],
    ) as dag:
        PythonOperator(
            task_id="run_platform_workflow",
            python_callable=invoke_platform_workflow,
        )

    for entry in load_schedule_entries():
        # Derive from the full schedule ID, including legacy schedules.json files
        # that still contain the old workflow-based dag_id after an API upgrade.
        dag_id = f"platform_workflow_{str(entry['id']).replace('-', '')}"
        wf_id = str(entry["workflow_id"])
        sched_id = str(entry["id"])
        cron_expr = str(entry["cron"])
        scheduled_dag = DAG(
            dag_id=dag_id,
            start_date=datetime(2026, 1, 1),
            schedule=cron_expr,
            is_paused_upon_creation=False,
            catchup=False,
            tags=["dm-platform", "scheduled"],
        )
        with scheduled_dag:
            PythonOperator(
                task_id="run_scheduled_platform_workflow",
                python_callable=invoke_platform_workflow,
                op_kwargs={"workflow_id": wf_id, "schedule_id": sched_id},
            )
        globals()[dag_id] = scheduled_dag
except ImportError:  # pragma: no cover - allows importing helper without Airflow installed
    dag = None
