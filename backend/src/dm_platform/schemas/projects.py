"""Project request/response contracts."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

MemberAccessValue = Literal["view", "edit"]


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("project name must not be blank")
        return value


class ProjectUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=255)

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("project name must not be blank")
        return value


class MemberAccessUpdate(BaseModel):
    access: MemberAccessValue


class ProjectMemberOut(BaseModel):
    id: str
    user_id: str
    username: str
    access: str


class ProjectOut(BaseModel):
    id: str
    name: str
    owner_id: str
    access: str
    members: list[ProjectMemberOut]


class ProjectSummary(BaseModel):
    id: str
    name: str
    owner_id: str
    access: str
