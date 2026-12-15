"""Incremental standalone workbench API."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from dm_platform.api.deps import DbSession, HubIdentityDep
from dm_platform.api.jobs import _to_schedule_out
from dm_platform.api.workflows import _to_run_response, _to_summary, get_operator_catalog
from dm_platform.models.dataset import Dataset
from dm_platform.models.job import ScheduledJob
from dm_platform.models.project import Project
from dm_platform.models.user import User
from dm_platform.models.workflow import Workflow, WorkflowRun
from dm_platform.schemas.datasets import DatasetOut
from dm_platform.schemas.jobs import ScheduledJobOut
from dm_platform.schemas.projects import ProjectMemberOut
from dm_platform.schemas.workbench import (
    DatasetPreview,
    MemberByUsername,
    ScheduleUpdate,
    WorkflowUpdate,
    WorkflowValidationIssue,
    WorkflowValidationRequest,
    WorkflowValidationResponse,
)
from dm_platform.schemas.workflows import WorkflowRunResponse, WorkflowSummary
from dm_platform.services.dataset_preview import preview_dataset
from dm_platform.services.jobs import JobService
from dm_platform.services.projects import ProjectService
from dm_platform.services.storage import StorageService
from dm_platform.services.users import resolve_user
from dm_platform.workflows.validation import WorkflowValidator

router = APIRouter()


@router.get("/projects/{project_id}/datasets", response_model=list[DatasetOut])
def list_project_datasets(
    project_id: str, db: DbSession, identity: HubIdentityDep
) -> list[Dataset]:
    user = resolve_user(db, identity.username, identity.is_admin)
    ProjectService(db).require_access(project_id, user.id, write=False)
    return list(
        db.scalars(
            select(Dataset)
            .where(Dataset.project_id == project_id)
            .order_by(Dataset.created_at.desc())
        ).all()
    )


@router.get("/datasets/{dataset_id}/preview", response_model=DatasetPreview)
def dataset_preview(dataset_id: str, db: DbSession, identity: HubIdentityDep) -> DatasetPreview:
    user = resolve_user(db, identity.username, identity.is_admin)
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="dataset not found")
    ProjectService(db).require_access(dataset.project_id, user.id, write=False)
    path = StorageService().resolve(dataset.storage_key)
    return preview_dataset(path, dataset.name)


@router.post("/workflows/validate", response_model=WorkflowValidationResponse)
def validate_workflow(
    payload: WorkflowValidationRequest, db: DbSession, identity: HubIdentityDep
) -> WorkflowValidationResponse:
    user = resolve_user(db, identity.username, identity.is_admin)
    ProjectService(db).require_access(payload.project_id, user.id, write=False)
    report = WorkflowValidator.validate(payload.spec, get_operator_catalog(db))
    return WorkflowValidationResponse(
        valid=report.valid,
        issues=[
            WorkflowValidationIssue(code=i.code, message=i.message, node_id=i.node_id)
            for i in report.issues
        ],
        execution_order=report.execution_order,
    )


@router.put("/workflows/{workflow_id}", response_model=WorkflowSummary)
def update_workflow(
    workflow_id: str, payload: WorkflowUpdate, db: DbSession, identity: HubIdentityDep
) -> WorkflowSummary:
    user = resolve_user(db, identity.username, identity.is_admin)
    workflow = db.get(Workflow, workflow_id)
    if workflow is None:
        raise HTTPException(status_code=404, detail="workflow not found")
    ProjectService(db).require_access(workflow.project_id, user.id, write=True)
    report = WorkflowValidator.validate(payload.spec, get_operator_catalog(db))
    if not report.valid:
        raise HTTPException(
            status_code=422,
            detail=[
                {"code": i.code, "message": i.message, "node_id": i.node_id} for i in report.issues
            ],
        )
    workflow.name = payload.name
    workflow.version = payload.spec.version
    workflow.spec_json = payload.spec.model_dump()
    db.commit()
    db.refresh(workflow)
    return _to_summary(workflow)


@router.get("/workflows/{workflow_id}/runs", response_model=list[WorkflowRunResponse])
def list_workflow_runs(
    workflow_id: str, db: DbSession, identity: HubIdentityDep
) -> list[WorkflowRunResponse]:
    user = resolve_user(db, identity.username, identity.is_admin)
    workflow = db.get(Workflow, workflow_id)
    if workflow is None:
        raise HTTPException(status_code=404, detail="workflow not found")
    ProjectService(db).require_access(workflow.project_id, user.id, write=False)
    runs = db.scalars(
        select(WorkflowRun)
        .where(WorkflowRun.workflow_id == workflow_id)
        .order_by(WorkflowRun.created_at.desc())
    ).all()
    return [_to_run_response(run) for run in runs]


@router.get("/schedules", response_model=list[ScheduledJobOut])
def list_schedules(
    db: DbSession, identity: HubIdentityDep, project_id: str = Query(...)
) -> list[ScheduledJobOut]:
    user = resolve_user(db, identity.username, identity.is_admin)
    ProjectService(db).require_access(project_id, user.id, write=False)
    rows = db.scalars(
        select(ScheduledJob)
        .where(ScheduledJob.project_id == project_id)
        .order_by(ScheduledJob.created_at.desc())
    ).all()
    return [_to_schedule_out(row) for row in rows]


@router.patch("/schedules/{schedule_id}", response_model=ScheduledJobOut)
def update_schedule(
    schedule_id: str, payload: ScheduleUpdate, db: DbSession, identity: HubIdentityDep
) -> ScheduledJobOut:
    user = resolve_user(db, identity.username, identity.is_admin)
    return _to_schedule_out(
        JobService(db).set_schedule_enabled(schedule_id, user.id, payload.enabled)
    )


@router.post("/projects/{project_id}/members", response_model=ProjectMemberOut)
def add_project_member(
    project_id: str, payload: MemberByUsername, db: DbSession, identity: HubIdentityDep
) -> ProjectMemberOut:
    actor = resolve_user(db, identity.username, identity.is_admin)
    service = ProjectService(db)
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="project not found")
    if project.owner_id != actor.id and not actor.is_admin:
        raise HTTPException(
            status_code=403, detail="only the owner or an administrator can manage members"
        )
    target = db.scalar(select(User).where(User.hub_username == payload.username))
    if target is None:
        raise HTTPException(status_code=404, detail="user not found")
    member = service.set_member(project_id, actor.id, target.id, payload.access)
    return ProjectMemberOut(
        id=member.id, user_id=member.user_id, username=target.hub_username, access=member.access
    )
