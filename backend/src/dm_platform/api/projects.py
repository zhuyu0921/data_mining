"""Project and membership routes."""

import hmac
import os

from fastapi import APIRouter, Header, HTTPException
from sqlalchemy import select

from dm_platform.api.deps import DbSession, HubIdentityDep
from dm_platform.models.user import User
from dm_platform.schemas.projects import (
    MemberAccessUpdate,
    ProjectCreate,
    ProjectMemberOut,
    ProjectOut,
    ProjectSummary,
    ProjectUpdate,
)
from dm_platform.services.projects import ProjectService
from dm_platform.services.users import resolve_user

router = APIRouter()


def _project_out(service: ProjectService, project, user_id: str) -> ProjectOut:
    members = [
        ProjectMemberOut(
            id=member.id,
            user_id=member.user_id,
            username=member.user.hub_username,
            access=member.access,
        )
        for member in service.members(project.id)
    ]
    return ProjectOut(
        id=project.id,
        name=project.name,
        owner_id=project.owner_id,
        access=service.access_level(project, user_id),
        members=members,
    )


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(
    payload: ProjectCreate, db: DbSession, identity: HubIdentityDep
) -> ProjectOut:
    user = resolve_user(db, identity.username, identity.is_admin)
    service = ProjectService(db)
    project = service.create_project(user.id, payload.name)
    return _project_out(service, project, user.id)


@router.get("", response_model=list[ProjectSummary])
def list_projects(db: DbSession, identity: HubIdentityDep) -> list[ProjectSummary]:
    user = resolve_user(db, identity.username, identity.is_admin)
    service = ProjectService(db)
    return [
        ProjectSummary(id=project.id, name=project.name, owner_id=project.owner_id, access=access)
        for project, access in service.list_projects(user.id)
    ]


@router.get("/internal/by-user/{username}")
def list_projects_for_hub_spawner(
    username: str,
    db: DbSession,
    authorization: str | None = Header(default=None),
) -> list[dict[str, str]]:
    """Internal Hub-authenticated endpoint returning authorized project mounts for a user."""
    expected_token = os.environ.get("JUPYTERHUB_API_TOKEN") or os.environ.get(
        "JUPYTERHUB_SERVICE_TOKEN"
    )
    if not expected_token or not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=403, detail="service token required")
    provided = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(provided, expected_token):
        raise HTTPException(status_code=403, detail="invalid service token")

    user = db.scalar(select(User).where(User.hub_username == username))
    if user is None:
        return []
    service = ProjectService(db)
    return [
        {"id": project.id, "access": access}
        for project, access in service.list_projects(user.id)
    ]


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, db: DbSession, identity: HubIdentityDep) -> ProjectOut:
    user = resolve_user(db, identity.username, identity.is_admin)
    service = ProjectService(db)
    project = service.require_access(project_id, user.id)
    return _project_out(service, project, user.id)


@router.patch("/{project_id}", response_model=ProjectOut)
def rename_project(
    project_id: str, payload: ProjectUpdate, db: DbSession, identity: HubIdentityDep
) -> ProjectOut:
    user = resolve_user(db, identity.username, identity.is_admin)
    service = ProjectService(db)
    project = service.rename_project(project_id, user.id, payload.name)
    return _project_out(service, project, user.id)


@router.put("/{project_id}/members/{user_id}", response_model=ProjectMemberOut)
def set_member(
    project_id: str,
    user_id: str,
    payload: MemberAccessUpdate,
    db: DbSession,
    identity: HubIdentityDep,
) -> ProjectMemberOut:
    actor = resolve_user(db, identity.username, identity.is_admin)
    service = ProjectService(db)
    member = service.set_member(project_id, actor.id, user_id, payload.access)
    target = db.get(User, user_id)
    return ProjectMemberOut(
        id=member.id,
        user_id=member.user_id,
        username=target.hub_username if target else "",
        access=member.access,
    )
