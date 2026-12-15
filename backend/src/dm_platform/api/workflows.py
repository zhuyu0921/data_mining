"""Typed workflow and operator catalog API routes."""

from __future__ import annotations

import hmac
import os
from dataclasses import asdict

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from dm_platform.api.deps import DbSession, HubIdentityDep
from dm_platform.models.dataset import Dataset
from dm_platform.models.job import Job, ScheduledJob
from dm_platform.models.workflow import Workflow, WorkflowRun
from dm_platform.schemas.workflows import (
    OperatorCatalogResponse,
    WorkflowCreate,
    WorkflowRunResponse,
    WorkflowSummary,
)
from dm_platform.services.projects import ProjectService
from dm_platform.services.storage import StorageService
from dm_platform.services.users import resolve_user
from dm_platform.workflows.builtins import build_builtin_catalog
from dm_platform.workflows.runner import WorkflowRunner
from dm_platform.workflows.spec import OperatorCatalog, WorkflowSpec
from dm_platform.workflows.validation import WorkflowValidator

router = APIRouter()


class InternalRunRequest(BaseModel):
    schedule_id: str | None = None
    airflow_run_id: str | None = None
    job_id: str | None = None


def get_operator_catalog(db: Session) -> OperatorCatalog:
    """Return built-in operators plus any administrator-published algorithm operators."""
    catalog = build_builtin_catalog()
    try:
        from dm_platform.services.packages import register_published_operators

        register_published_operators(db, catalog)
    except ImportError:
        pass
    return catalog


def _to_summary(wf: Workflow) -> WorkflowSummary:
    return WorkflowSummary(
        id=wf.id,
        project_id=wf.project_id,
        name=wf.name,
        version=wf.version,
        spec=WorkflowSpec.model_validate(wf.spec_json),
        created_at=wf.created_at,
    )


def _to_run_response(run: WorkflowRun) -> WorkflowRunResponse:
    return WorkflowRunResponse(
        id=run.id,
        workflow_id=run.workflow_id,
        project_id=run.project_id,
        status=run.status,
        node_results=run.node_results_json,
        error=run.error,
        created_at=run.created_at,
    )


def _execute_workflow_and_record_job(
    db: Session,
    *,
    wf: Workflow,
    actor_user_id: str,
    airflow_run_id: str | None = None,
    existing_job: Job | None = None,
) -> WorkflowRun:
    """Run a workflow, updating an existing Job or persisting a new Job + WorkflowRun."""
    spec = WorkflowSpec.model_validate(wf.spec_json)
    catalog = get_operator_catalog(db)
    storage = StorageService()

    def _resolve_project_dataset(project_id: str, dataset_id: str):
        dataset = db.get(Dataset, dataset_id)
        if dataset is None or dataset.project_id != project_id:
            raise ValueError(
                f"dataset '{dataset_id}' not found in project '{project_id}'"
            )
        return storage.resolve(dataset.storage_key)

    if existing_job is not None:
        job = existing_job
        job.status = "running"
        if airflow_run_id and not job.airflow_run_id:
            job.airflow_run_id = airflow_run_id
        db.commit()
        db.refresh(job)
    else:
        job = Job(
            workflow_id=wf.id,
            project_id=wf.project_id,
            triggered_by=actor_user_id,
            kind="workflow",
            status="running",
            airflow_run_id=airflow_run_id,
        )
        db.add(job)
        db.commit()
        db.refresh(job)

    runner = WorkflowRunner(
        catalog=catalog,
        storage=storage,
        dataset_resolver=_resolve_project_dataset,
        allow_local_paths=False,
    )
    record = runner.run(spec, project_id=wf.project_id, user_id=actor_user_id)

    job.status = record.status
    job.error = record.error

    db_run = WorkflowRun(
        id=record.run_id,
        workflow_id=wf.id,
        project_id=wf.project_id,
        triggered_by=actor_user_id,
        status=record.status,
        node_results_json={
            node_id: asdict(res) for node_id, res in record.node_results.items()
        },
        error=record.error,
    )
    db.add(db_run)
    db.commit()
    db.refresh(db_run)
    return db_run


@router.get("/operators", response_model=OperatorCatalogResponse)
def list_operators(
    db: DbSession,
    identity: HubIdentityDep,
) -> OperatorCatalogResponse:
    resolve_user(db, identity.username, identity.is_admin)
    catalog = get_operator_catalog(db)
    return OperatorCatalogResponse(operators=catalog.list_definitions())


@router.post("/workflows", response_model=WorkflowSummary, status_code=status.HTTP_201_CREATED)
def create_workflow(
    payload: WorkflowCreate,
    db: DbSession,
    identity: HubIdentityDep,
) -> WorkflowSummary:
    user = resolve_user(db, identity.username, identity.is_admin)
    ProjectService(db).require_access(payload.project_id, user.id, write=True)
    catalog = get_operator_catalog(db)
    report = WorkflowValidator.validate(payload.spec, catalog)
    if not report.valid:
        raise HTTPException(
            status_code=422,
            detail=[
                {"code": i.code, "message": i.message, "node_id": i.node_id}
                for i in report.issues
            ],
        )
    wf = Workflow(
        project_id=payload.project_id,
        name=payload.name,
        version=payload.spec.version,
        spec_json=payload.spec.model_dump(),
        created_by=user.id,
    )
    db.add(wf)
    db.commit()
    db.refresh(wf)
    return _to_summary(wf)


@router.get("/workflows", response_model=list[WorkflowSummary])
def list_workflows(
    db: DbSession,
    identity: HubIdentityDep,
    project_id: str | None = None,
) -> list[WorkflowSummary]:
    user = resolve_user(db, identity.username, identity.is_admin)
    project_service = ProjectService(db)
    if project_id is not None:
        project_service.require_access(project_id, user.id, write=False)
        rows = db.scalars(
            select(Workflow).where(Workflow.project_id == project_id).order_by(Workflow.created_at)
        ).all()
        return [_to_summary(wf) for wf in rows]

    accessible_ids = [p.id for p, _ in project_service.list_projects(user.id)]
    if not accessible_ids:
        return []
    rows = db.scalars(
        select(Workflow)
        .where(Workflow.project_id.in_(accessible_ids))
        .order_by(Workflow.created_at)
    ).all()
    return [_to_summary(wf) for wf in rows]


@router.get("/workflows/{workflow_id}", response_model=WorkflowSummary)
def get_workflow(
    workflow_id: str,
    db: DbSession,
    identity: HubIdentityDep,
) -> WorkflowSummary:
    user = resolve_user(db, identity.username, identity.is_admin)
    wf = db.get(Workflow, workflow_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="workflow not found")
    ProjectService(db).require_access(wf.project_id, user.id, write=False)
    return _to_summary(wf)


@router.post(
    "/workflows/{workflow_id}/runs",
    response_model=WorkflowRunResponse,
    status_code=status.HTTP_201_CREATED,
)
def run_workflow(
    workflow_id: str,
    db: DbSession,
    identity: HubIdentityDep,
) -> WorkflowRunResponse:
    user = resolve_user(db, identity.username, identity.is_admin)
    wf = db.get(Workflow, workflow_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="workflow not found")
    ProjectService(db).require_access(wf.project_id, user.id, write=True)

    db_run = _execute_workflow_and_record_job(db, wf=wf, actor_user_id=user.id)
    return _to_run_response(db_run)


@router.post(
    "/workflows/internal/{workflow_id}/runs",
    response_model=WorkflowRunResponse,
    status_code=status.HTTP_201_CREATED,
)
def run_workflow_internal(
    workflow_id: str,
    db: DbSession,
    payload: InternalRunRequest | None = None,
    authorization: str | None = Header(default=None),
) -> WorkflowRunResponse:
    """Service-authenticated internal endpoint for Airflow scheduled/triggered runs.

    Authorizes against the persisted schedule owner (or workflow creator) so
    Airflow runs are still bound by project write ACLs.
    """
    expected_token = os.environ.get("JUPYTERHUB_API_TOKEN") or os.environ.get(
        "JUPYTERHUB_SERVICE_TOKEN"
    )
    if not expected_token or not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=403, detail="service token required")
    provided = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(provided, expected_token):
        raise HTTPException(status_code=403, detail="invalid service token")

    wf = db.get(Workflow, workflow_id)
    if wf is None:
        raise HTTPException(status_code=404, detail="workflow not found")

    req = payload or InternalRunRequest()
    existing_job: Job | None = None
    if req.job_id is not None:
        existing_job = db.get(Job, req.job_id)
        if existing_job is None or existing_job.workflow_id != wf.id:
            raise HTTPException(status_code=404, detail="triggered job not found")
        actor_user_id = existing_job.triggered_by
    elif req.schedule_id is not None:
        sched = db.get(ScheduledJob, req.schedule_id)
        if sched is None or sched.workflow_id != wf.id or not sched.enabled:
            raise HTTPException(status_code=404, detail="active schedule not found")
        actor_user_id = sched.created_by
    else:
        actor_user_id = wf.created_by

    ProjectService(db).require_access(wf.project_id, actor_user_id, write=True)
    db_run = _execute_workflow_and_record_job(
        db,
        wf=wf,
        actor_user_id=actor_user_id,
        airflow_run_id=req.airflow_run_id,
        existing_job=existing_job,
    )
    return _to_run_response(db_run)
