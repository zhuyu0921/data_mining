"""Job inspection, cancellation, and workflow scheduling routes."""

from __future__ import annotations

from fastapi import APIRouter, status

from dm_platform.api.deps import DbSession, HubIdentityDep
from dm_platform.models.job import Job, ScheduledJob
from dm_platform.schemas.jobs import JobOut, ScheduleCreate, ScheduledJobOut
from dm_platform.services.jobs import JobService
from dm_platform.services.users import resolve_user

router = APIRouter()


def _to_job_out(job: Job) -> JobOut:
    return JobOut(
        id=job.id,
        workflow_id=job.workflow_id,
        project_id=job.project_id,
        kind=job.kind,
        status=job.status,
        airflow_run_id=job.airflow_run_id,
        yarn_application_id=job.yarn_application_id,
        error=job.error,
        created_at=job.created_at,
    )


def _to_schedule_out(sched: ScheduledJob) -> ScheduledJobOut:
    return ScheduledJobOut(
        id=sched.id,
        workflow_id=sched.workflow_id,
        project_id=sched.project_id,
        cron=sched.cron,
        airflow_dag_id=sched.airflow_dag_id,
        enabled=sched.enabled,
        created_at=sched.created_at,
    )


@router.get("/jobs", response_model=list[JobOut])
def list_jobs(
    db: DbSession,
    identity: HubIdentityDep,
    project_id: str | None = None,
) -> list[JobOut]:
    user = resolve_user(db, identity.username, identity.is_admin)
    return [_to_job_out(job) for job in JobService(db).list_jobs(user.id, project_id=project_id)]


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(
    job_id: str,
    db: DbSession,
    identity: HubIdentityDep,
) -> JobOut:
    user = resolve_user(db, identity.username, identity.is_admin)
    return _to_job_out(JobService(db).get_job(job_id, user.id))


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_job(
    job_id: str,
    db: DbSession,
    identity: HubIdentityDep,
) -> JobOut:
    user = resolve_user(db, identity.username, identity.is_admin)
    return _to_job_out(JobService(db).cancel_job(job_id, user.id))


@router.post(
    "/workflows/{workflow_id}/schedule",
    response_model=ScheduledJobOut,
    status_code=status.HTTP_201_CREATED,
)
def schedule_workflow(
    workflow_id: str,
    payload: ScheduleCreate,
    db: DbSession,
    identity: HubIdentityDep,
) -> ScheduledJobOut:
    user = resolve_user(db, identity.username, identity.is_admin)
    sched = JobService(db).schedule(
        workflow_id=workflow_id,
        user_id=user.id,
        cron=payload.cron,
    )
    return _to_schedule_out(sched)


@router.post(
    "/workflows/{workflow_id}/trigger",
    response_model=JobOut,
    status_code=status.HTTP_201_CREATED,
)
def trigger_workflow_job(
    workflow_id: str,
    db: DbSession,
    identity: HubIdentityDep,
) -> JobOut:
    user = resolve_user(db, identity.username, identity.is_admin)
    job = JobService(db).trigger_workflow(workflow_id=workflow_id, user_id=user.id)
    return _to_job_out(job)
