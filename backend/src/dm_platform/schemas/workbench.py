"""Request and response contracts for the standalone workbench."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from dm_platform.workflows.spec import WorkflowSpec


class PreviewField(BaseModel):
    name: str
    type: Literal["string", "number", "boolean", "empty"]
    missing_count: int
    missing_ratio: float = Field(ge=0, le=1)


class DatasetPreview(BaseModel):
    columns: list[str]
    rows: list[list[str]]
    sampled_rows: int
    truncated: bool
    fields: list[PreviewField]


class WorkflowValidationRequest(BaseModel):
    project_id: str
    spec: WorkflowSpec


class WorkflowValidationIssue(BaseModel):
    code: str
    message: str
    node_id: str | None = None


class WorkflowValidationResponse(BaseModel):
    valid: bool
    issues: list[WorkflowValidationIssue]
    execution_order: list[str]


class WorkflowUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    spec: WorkflowSpec


class ScheduleUpdate(BaseModel):
    enabled: bool


class MemberByUsername(BaseModel):
    username: str = Field(min_length=1, max_length=255)
    access: Literal["view", "edit"]

    @field_validator("username")
    @classmethod
    def trim_username(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("username must not be blank")
        return value
