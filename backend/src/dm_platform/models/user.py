"""Hub-linked platform user; passwords live only in JupyterHub."""

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from dm_platform.db import Base

if TYPE_CHECKING:
    from dm_platform.models.project import Project
    from dm_platform.models.project_member import ProjectMember


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    hub_username: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True
    )
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    projects_owned: Mapped[list["Project"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )
    memberships: Mapped[list["ProjectMember"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
