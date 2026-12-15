"""Airflow REST client for triggering platform-owned workflow DAGs."""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
from typing import Any


class AirflowClient:
    """Trigger the platform workflow DAG in Airflow without Elyra's native Airflow runtime."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        username: str | None = None,
        password: str | None = None,
        dag_id: str = "platform_workflow",
        timeout_seconds: int = 15,
        opener=urllib.request.urlopen,
    ) -> None:
        self.base_url = (
            base_url or os.getenv("AIRFLOW_API_URL", "http://airflow-webserver:8080")
        ).rstrip("/")
        self.username = username or os.getenv("AIRFLOW_API_USER", "")
        self.password = password or os.getenv("AIRFLOW_API_PASSWORD", "")
        self.dag_id = dag_id
        self.timeout_seconds = timeout_seconds
        self._opener = opener

    def trigger(self, workflow_id: str, project_id: str, run_id: str) -> str:
        url = f"{self.base_url}/api/v1/dags/{self.dag_id}/dagRuns"
        payload: dict[str, Any] = {
            "dag_run_id": f"dm_{run_id}",
            "conf": {
                "workflow_id": workflow_id,
                "project_id": project_id,
                "run_id": run_id,
            },
        }
        headers = {"Content-Type": "application/json"}
        if self.username and self.password:
            token = base64.b64encode(
                f"{self.username}:{self.password}".encode()
            ).decode("ascii")
            headers["Authorization"] = f"Basic {token}"

        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with self._opener(request, timeout=self.timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(f"failed to trigger Airflow DAG: {exc}") from exc

        airflow_run_id = body.get("dag_run_id")
        if not airflow_run_id:
            raise RuntimeError("Airflow response did not include dag_run_id")
        return str(airflow_run_id)

    def cancel(self, dag_run_id: str) -> None:
        """Mark an active Airflow DAG run as failed/cancelled via REST API."""
        url = f"{self.base_url}/api/v1/dags/{self.dag_id}/dagRuns/{dag_run_id}"
        headers = {"Content-Type": "application/json"}
        if self.username and self.password:
            token = base64.b64encode(
                f"{self.username}:{self.password}".encode()
            ).decode("ascii")
            headers["Authorization"] = f"Basic {token}"

        request = urllib.request.Request(
            url,
            data=json.dumps({"state": "failed"}).encode("utf-8"),
            headers=headers,
            method="PATCH",
        )
        try:
            with self._opener(request, timeout=self.timeout_seconds):
                return
        except urllib.error.URLError as exc:
            raise RuntimeError(f"failed to cancel Airflow DAG run '{dag_run_id}': {exc}") from exc
