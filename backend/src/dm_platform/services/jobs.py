"""Job lifecycle and workflow scheduling service."""

from __future__ import annotations

import json
import os
import re
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from dm_platform.models.job import Job, ScheduledJob
from dm_platform.models.workflow import Workflow
from dm_platform.services.airflow import AirflowClient
from dm_platform.services.projects import ProjectService
from dm_platform.services.spark_yarn import SparkYarnService
from dm_platform.services.storage import StorageService

_CRON_ITEM_RE = re.compile(r"^(\*|[0-9]+(?:-[0-9]+)?)(?:/([0-9]+))?$")
_CRON_BOUNDS = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))
_TERMINAL_STATES = frozenset({"succeeded", "failed", "cancelled"})


def validate_cron(expression: str) -> str:
    cleaned = " ".join(expression.strip().split())
    fields = cleaned.split(" ")

    def valid_field(field: str, lower: int, upper: int) -> bool:
        for item in field.split(","):
            match = _CRON_ITEM_RE.fullmatch(item)
            if match is None:
                return False
            base, step = match.groups()
            if step is not None and not 1 <= int(step) <= upper - lower + 1:
                return False
            if base != "*":
                values = [int(value) for value in base.split("-")]
                if not all(lower <= value <= upper for value in values):
                    return False
                if len(values) == 2 and values[0] > values[1]:
                    return False
        return True

    if len(fields) != 5 or not all(
        valid_field(field, *bounds) for field, bounds in zip(fields, _CRON_BOUNDS, strict=True)
    ):
        raise HTTPException(
            status_code=422,
            detail="cron must be a valid 5-field expression",
        )
    return cleaned


class JobService:
    def __init__(
        self,
        db: Session,
        *,
        airflow_client: AirflowClient | None = None,
        spark_yarn: SparkYarnService | None = None,
        storage: StorageService | None = None,
    ) -> None:
        self.db = db
        self.projects = ProjectService(db)
        self.airflow = airflow_client
        self.spark_yarn = spark_yarn
        self.storage = storage or StorageService()

    def _sync_airflow_schedules(self) -> None:
        """Persist enabled workflow schedules to shared storage for Airflow DAG discovery."""
        rows = self.db.scalars(
            select(ScheduledJob)
            .where(ScheduledJob.enabled.is_(True))
            .order_by(ScheduledJob.created_at)
        ).all()
        payload = [
            {
                "id": row.id,
                "workflow_id": row.workflow_id,
                "project_id": row.project_id,
                "cron": row.cron,
                "dag_id": row.airflow_dag_id,
            }
            for row in rows
        ]
        target = self.storage.resolve("airflow/schedules.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        os.replace(tmp, target)

    def schedule(
        self,
        *,
        workflow_id: str,
        user_id: str,
        cron: str,
    ) -> ScheduledJob:
        wf = self.db.get(Workflow, workflow_id)
        if wf is None:
            raise HTTPException(status_code=404, detail="workflow not found")
        self.projects.require_access(wf.project_id, user_id, write=True)
        normalized_cron = validate_cron(cron)

        schedule_id = str(uuid.uuid4())
        scheduled = ScheduledJob(
            id=schedule_id,
            workflow_id=wf.id,
            project_id=wf.project_id,
            created_by=user_id,
            cron=normalized_cron,
            airflow_dag_id=f"platform_workflow_{uuid.UUID(schedule_id).hex}",
            enabled=True,
        )
        self.db.add(scheduled)
        self.db.commit()
        self.db.refresh(scheduled)
        self._sync_airflow_schedules()
        return scheduled

    def set_schedule_enabled(self, schedule_id: str, user_id: str, enabled: bool) -> ScheduledJob:
        scheduled = self.db.get(ScheduledJob, schedule_id)
        if scheduled is None:
            raise HTTPException(status_code=404, detail="schedule not found")
        self.projects.require_access(scheduled.project_id, user_id, write=True)
        scheduled.enabled = enabled
        self.db.commit()
        self.db.refresh(scheduled)
        self._sync_airflow_schedules()
        return scheduled

    def trigger_workflow(self, *, workflow_id: str, user_id: str) -> Job:
        wf = self.db.get(Workflow, workflow_id)
        if wf is None:
            raise HTTPException(status_code=404, detail="workflow not found")
        self.projects.require_access(wf.project_id, user_id, write=True)

        job = Job(
            workflow_id=wf.id,
            project_id=wf.project_id,
            triggered_by=user_id,
            kind="workflow",
            status="queued",
        )
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)

        client = self.airflow or AirflowClient()
        try:
            airflow_run_id = client.trigger(
                workflow_id=wf.id, project_id=wf.project_id, run_id=job.id
            )
        except Exception as exc:
            job.status = "failed"
            job.error = str(exc)
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"failed to trigger Airflow workflow: {exc}",
            ) from exc

        job.airflow_run_id = airflow_run_id
        job.status = "running"
        self.db.commit()
        self.db.refresh(job)
        return job

    def list_jobs(self, user_id: str, project_id: str | None = None) -> list[Job]:
        if project_id is not None:
            self.projects.require_access(project_id, user_id, write=False)
            return list(
                self.db.scalars(
                    select(Job).where(Job.project_id == project_id).order_by(Job.created_at)
                ).all()
            )
        accessible = [p.id for p, _ in self.projects.list_projects(user_id)]
        if not accessible:
            return []
        return list(
            self.db.scalars(
                select(Job).where(Job.project_id.in_(accessible)).order_by(Job.created_at)
            ).all()
        )

    def get_job(self, job_id: str, user_id: str) -> Job:
        job = self.db.get(Job, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="job not found")
        self.projects.require_access(job.project_id, user_id, write=False)
        return job

    def cancel_job(self, job_id: str, user_id: str) -> Job:
        job = self.db.get(Job, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="job not found")
        self.projects.require_access(job.project_id, user_id, write=True)
        if job.status in _TERMINAL_STATES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"cannot cancel job in terminal state '{job.status}'",
            )

        if job.airflow_run_id:
            client = self.airflow or AirflowClient()
            client.cancel(job.airflow_run_id)
        if job.yarn_application_id:
            yarn = self.spark_yarn or SparkYarnService()
            yarn.cancel(job.yarn_application_id)

        job.status = "cancelled"
        self.db.commit()
        self.db.refresh(job)
        return job
