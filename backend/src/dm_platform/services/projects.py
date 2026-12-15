"""Project ownership and membership access control."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from dm_platform.models.project import Project
from dm_platform.models.project_member import ProjectMember
from dm_platform.models.user import User


class ProjectService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create_project(self, owner_id: str, name: str) -> Project:
        project = Project(name=name, owner_id=owner_id)
        self.db.add(project)
        self.db.commit()
        self.db.refresh(project)
        return project

    def set_member(
        self, project_id: str, actor_id: str, user_id: str, access: str
    ) -> ProjectMember:
        project = self.db.get(Project, project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="project not found")
        actor = self.db.get(User, actor_id)
        if project.owner_id != actor_id and not (actor is not None and actor.is_admin):
            raise HTTPException(
                status_code=403,
                detail="only the owner or an administrator can manage members",
            )
        target = self.db.get(User, user_id)
        if target is None:
            raise HTTPException(status_code=404, detail="user not found")
        if access not in ("view", "edit"):
            raise HTTPException(status_code=400, detail="access must be view or edit")

        member = self.db.scalar(
            select(ProjectMember).where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id == user_id,
            )
        )
        if member is None:
            member = ProjectMember(project_id=project_id, user_id=user_id, access=access)
            self.db.add(member)
        else:
            member.access = access
        self.db.commit()
        self.db.refresh(member)
        return member

    def require_access(self, project_id: str, user_id: str, write: bool = False) -> Project:
        project = self.db.get(Project, project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="project not found")
        if project.owner_id == user_id:
            return project
        member = self.db.scalar(
            select(ProjectMember).where(
                ProjectMember.project_id == project_id,
                ProjectMember.user_id == user_id,
            )
        )
        if member is None:
            raise HTTPException(status_code=404, detail="project not found")
        if write and member.access != "edit":
            raise HTTPException(status_code=403, detail="read-only access")
        return project

    def rename_project(self, project_id: str, user_id: str, name: str) -> Project:
        project = self.require_access(project_id, user_id, write=True)
        project.name = name
        self.db.commit()
        self.db.refresh(project)
        return project

    def access_level(self, project: Project, user_id: str) -> str:
        if project.owner_id == user_id:
            return "owner"
        member = self.db.scalar(
            select(ProjectMember).where(
                ProjectMember.project_id == project.id,
                ProjectMember.user_id == user_id,
            )
        )
        if member is None:
            raise HTTPException(status_code=404, detail="project not found")
        return member.access

    def list_projects(self, user_id: str) -> list[tuple[Project, str]]:
        owned = self.db.scalars(
            select(Project).where(Project.owner_id == user_id)
        ).all()
        results = [(project, "owner") for project in owned]
        owned_ids = {project.id for project in owned}
        shared = self.db.execute(
            select(Project, ProjectMember.access)
            .join(ProjectMember, ProjectMember.project_id == Project.id)
            .where(ProjectMember.user_id == user_id)
        ).all()
        results.extend(
            (project, access)
            for project, access in shared
            if project.id not in owned_ids
        )
        results.sort(key=lambda entry: (entry[0].name, entry[0].id))
        return results

    def members(self, project_id: str) -> list[ProjectMember]:
        return list(
            self.db.scalars(
                select(ProjectMember)
                .options(joinedload(ProjectMember.user))
                .where(ProjectMember.project_id == project_id)
                .join(User, ProjectMember.user_id == User.id)
                .order_by(ProjectMember.user_id)
            ).all()
        )
