"""Tests for job inspection, cancellation state transitions, and scheduling ACLs."""

from __future__ import annotations

from dm_platform.models.job import Job


def _seed_workflow(harness, username: str) -> tuple[str, str]:
    harness.as_user(username)
    proj = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "SchedProj"}
    ).json()
    wf = harness.client.post(
        "/services/dm-platform-api/api/workflows",
        json={
            "project_id": proj["id"],
            "name": "Nightly",
            "spec": {
                "id": "wf-nightly",
                "version": "1.0.0",
                "nodes": [
                    {
                        "id": "n1",
                        "operator_id": "sample.load",
                        "operator_version": "1.0.0",
                        "parameters": {"rows": [{"a": 1}]},
                    }
                ],
                "edges": [],
            },
        },
    ).json()
    return proj["id"], wf["id"]


def test_only_authorized_editor_can_schedule_workflow(harness, tmp_path, monkeypatch) -> None:
    import json

    from dm_platform.config import settings

    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    viewer_id = harness.seed_user("viewer")
    project_id, workflow_id = _seed_workflow(harness, "owner")

    harness.client.put(
        f"/services/dm-platform-api/api/projects/{project_id}/members/{viewer_id}",
        json={"access": "view"},
    )

    harness.as_user("viewer")
    denied = harness.client.post(
        f"/services/dm-platform-api/api/workflows/{workflow_id}/schedule",
        json={"cron": "0 2 * * *"},
    )
    assert denied.status_code == 403

    harness.as_user("owner")
    bad_cron = harness.client.post(
        f"/services/dm-platform-api/api/workflows/{workflow_id}/schedule",
        json={"cron": "not a cron"},
    )
    assert bad_cron.status_code == 422

    ok = harness.client.post(
        f"/services/dm-platform-api/api/workflows/{workflow_id}/schedule",
        json={"cron": "0 2 * * *"},
    )
    assert ok.status_code == 201
    assert ok.json()["cron"] == "0 2 * * *"
    assert ok.json()["airflow_dag_id"].startswith("platform_workflow_")
    schedules_file = tmp_path / "airflow" / "schedules.json"
    assert schedules_file.exists()
    entries = json.loads(schedules_file.read_text())
    assert len(entries) == 1
    assert entries[0]["cron"] == "0 2 * * *"


def test_job_list_get_and_cancel_state_transitions(harness) -> None:
    project_id, workflow_id = _seed_workflow(harness, "owner")
    owner_id = harness.seed_user("owner")

    db = harness.session_factory()
    try:
        running = Job(
            workflow_id=workflow_id,
            project_id=project_id,
            triggered_by=owner_id,
            kind="workflow",
            status="running",
        )
        done = Job(
            workflow_id=workflow_id,
            project_id=project_id,
            triggered_by=owner_id,
            kind="spark_yarn",
            status="succeeded",
            yarn_application_id="application_1700000000_0001",
        )
        db.add_all([running, done])
        db.commit()
        running_id, done_id = running.id, done.id
    finally:
        db.close()

    harness.as_user("owner")
    listed = harness.client.get("/services/dm-platform-api/api/jobs")
    assert listed.status_code == 200
    assert len(listed.json()) == 2

    fetched = harness.client.get(f"/services/dm-platform-api/api/jobs/{done_id}")
    assert fetched.status_code == 200
    assert fetched.json()["yarn_application_id"] == "application_1700000000_0001"

    cancelled = harness.client.post(
        f"/services/dm-platform-api/api/jobs/{running_id}/cancel"
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    # Terminal state transitions must fail with 409.
    invalid = harness.client.post(
        f"/services/dm-platform-api/api/jobs/{done_id}/cancel"
    )
    assert invalid.status_code == 409


def test_job_service_triggers_and_cancels_airflow_and_yarn_backends(harness, tmp_path) -> None:
    from dm_platform.services.jobs import JobService
    from dm_platform.services.storage import StorageService

    project_id, workflow_id = _seed_workflow(harness, "owner")
    owner_id = harness.seed_user("owner")

    events: list[tuple[str, str]] = []

    class _FakeAirflow:
        def trigger(self, workflow_id: str, project_id: str, run_id: str) -> str:
            events.append(("airflow.trigger", workflow_id))
            return f"dm_{run_id}"

        def cancel(self, dag_run_id: str) -> None:
            events.append(("airflow.cancel", dag_run_id))

    class _FakeYarn:
        def cancel(self, app_id: str) -> None:
            events.append(("yarn.cancel", app_id))

    db = harness.session_factory()
    try:
        svc = JobService(
            db,
            airflow_client=_FakeAirflow(),  # type: ignore[arg-type]
            spark_yarn=_FakeYarn(),  # type: ignore[arg-type]
            storage=StorageService(root=str(tmp_path)),
        )
        job = svc.trigger_workflow(workflow_id=workflow_id, user_id=owner_id)
        assert job.status == "running"
        assert job.airflow_run_id == f"dm_{job.id}"

        job.yarn_application_id = "application_1734000000000_0099"
        db.commit()

        cancelled = svc.cancel_job(job.id, owner_id)
        assert cancelled.status == "cancelled"
        assert ("airflow.trigger", workflow_id) in events
        assert ("airflow.cancel", f"dm_{job.id}") in events
        assert ("yarn.cancel", "application_1734000000000_0099") in events
    finally:
        db.close()


def test_internal_scheduled_run_enforces_schedule_owner_acl_and_records_job(
    harness, tmp_path, monkeypatch
) -> None:
    from dm_platform.config import settings

    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    monkeypatch.setenv("JUPYTERHUB_SERVICE_TOKEN", "runner-service-secret")

    editor_id = harness.seed_user("editor")
    project_id, workflow_id = _seed_workflow(harness, "owner")
    harness.client.put(
        f"/services/dm-platform-api/api/projects/{project_id}/members/{editor_id}",
        json={"access": "edit"},
    )

    # Editor creates a schedule.
    harness.as_user("editor")
    sched = harness.client.post(
        f"/services/dm-platform-api/api/workflows/{workflow_id}/schedule",
        json={"cron": "0 3 * * *"},
    )
    assert sched.status_code == 201
    schedule_id = sched.json()["id"]

    # Missing or wrong service token is rejected with 403.
    no_tok = harness.client.post(
        f"/services/dm-platform-api/api/workflows/internal/{workflow_id}/runs",
        json={"schedule_id": schedule_id},
    )
    assert no_tok.status_code == 403

    # Valid service token runs under schedule owner's ACL and records a Job.
    ok = harness.client.post(
        f"/services/dm-platform-api/api/workflows/internal/{workflow_id}/runs",
        json={"schedule_id": schedule_id, "airflow_run_id": "scheduled__2026-12-14"},
        headers={"Authorization": "Bearer runner-service-secret"},
    )
    assert ok.status_code == 201
    assert ok.json()["status"] == "succeeded"

    jobs = harness.client.get(
        "/services/dm-platform-api/api/jobs", params={"project_id": project_id}
    )
    assert jobs.status_code == 200
    assert any(j["airflow_run_id"] == "scheduled__2026-12-14" for j in jobs.json())

    # If editor is downgraded to view-only, internal scheduled run is now rejected (403).
    harness.as_user("owner")
    harness.client.put(
        f"/services/dm-platform-api/api/projects/{project_id}/members/{editor_id}",
        json={"access": "view"},
    )
    revoked = harness.client.post(
        f"/services/dm-platform-api/api/workflows/internal/{workflow_id}/runs",
        json={"schedule_id": schedule_id},
        headers={"Authorization": "Bearer runner-service-secret"},
    )
    assert revoked.status_code == 403


def test_workflow_trigger_route_creates_and_cancels_airflow_job(
    harness, monkeypatch
) -> None:
    from dm_platform.services.airflow import AirflowClient

    cancelled: list[str] = []
    monkeypatch.setattr(
        AirflowClient,
        "trigger",
        lambda self, workflow_id, project_id, run_id: f"dm_{run_id}",
    )
    monkeypatch.setattr(
        AirflowClient,
        "cancel",
        lambda self, dag_run_id: cancelled.append(dag_run_id),
    )

    project_id, workflow_id = _seed_workflow(harness, "owner")
    triggered = harness.client.post(
        f"/services/dm-platform-api/api/workflows/{workflow_id}/trigger"
    )
    assert triggered.status_code == 201
    job_id = triggered.json()["id"]
    assert triggered.json()["status"] == "running"
    assert triggered.json()["airflow_run_id"] == f"dm_{job_id}"

    jobs = harness.client.get(
        "/services/dm-platform-api/api/jobs", params={"project_id": project_id}
    )
    assert any(j["id"] == job_id for j in jobs.json())

    cancel_resp = harness.client.post(
        f"/services/dm-platform-api/api/jobs/{job_id}/cancel"
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"
    assert cancelled == [f"dm_{job_id}"]


def test_trigger_failure_marks_job_failed_instead_of_leaving_queued(
    harness, monkeypatch
) -> None:
    from dm_platform.services.airflow import AirflowClient

    def _boom(self, workflow_id, project_id, run_id):
        raise RuntimeError("401 Unauthorized")

    monkeypatch.setattr(AirflowClient, "trigger", _boom)

    project_id, workflow_id = _seed_workflow(harness, "owner")
    resp = harness.client.post(
        f"/services/dm-platform-api/api/workflows/{workflow_id}/trigger"
    )
    assert resp.status_code == 502

    jobs = harness.client.get(
        "/services/dm-platform-api/api/jobs", params={"project_id": project_id}
    ).json()
    assert len(jobs) == 1
    assert jobs[0]["status"] == "failed"
    assert "401 Unauthorized" in (jobs[0]["error"] or "")


def test_manual_trigger_callback_updates_existing_job_without_duplicate(
    harness, tmp_path, monkeypatch
) -> None:
    from pathlib import Path

    from dm_platform.config import settings
    from dm_platform.services.airflow import AirflowClient

    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    monkeypatch.setenv("JUPYTERHUB_SERVICE_TOKEN", "runner-service-secret")
    monkeypatch.setattr(
        AirflowClient,
        "trigger",
        lambda self, workflow_id, project_id, run_id: f"dm_{run_id}",
    )

    editor_id = harness.seed_user("editor")
    project_id, workflow_id = _seed_workflow(harness, "owner")
    harness.client.put(
        f"/services/dm-platform-api/api/projects/{project_id}/members/{editor_id}",
        json={"access": "edit"},
    )

    # Editor manually triggers workflow -> creates 1 running Job.
    harness.as_user("editor")
    trig = harness.client.post(
        f"/services/dm-platform-api/api/workflows/{workflow_id}/trigger"
    )
    assert trig.status_code == 201
    job_id = trig.json()["id"]

    # Airflow DAG calls back internal runner passing job_id (= conf.run_id).
    cb = harness.client.post(
        f"/services/dm-platform-api/api/workflows/internal/{workflow_id}/runs",
        json={"job_id": job_id, "airflow_run_id": f"dm_{job_id}"},
        headers={"Authorization": "Bearer runner-service-secret"},
    )
    assert cb.status_code == 201
    assert cb.json()["status"] == "succeeded"

    # Exactly 1 Job exists and its status is now succeeded (no duplicate, no stuck running).
    jobs = harness.client.get(
        "/services/dm-platform-api/api/jobs", params={"project_id": project_id}
    ).json()
    assert len(jobs) == 1
    assert jobs[0]["id"] == job_id
    assert jobs[0]["status"] == "succeeded"

    # Compose must configure Airflow Basic Auth and API credentials.
    compose = (Path(__file__).parents[2] / "compose.yaml").read_text()
    assert "AIRFLOW__API__AUTH_BACKENDS: airflow.api.auth.backend.basic_auth" in compose
    assert "AIRFLOW_API_USER: ${AIRFLOW_API_USER:?Set AIRFLOW_API_USER in .env}" in compose
    assert (
        "AIRFLOW_API_PASSWORD: ${AIRFLOW_API_PASSWORD:?Set AIRFLOW_API_PASSWORD in .env}"
        in compose
    )
