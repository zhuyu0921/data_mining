"""Pydantic schemas for jobs and workflow schedules."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ScheduleCreate(BaseModel):
    cron: str = Field(min_length=5, max_length=128)


class ScheduledJobOut(BaseModel):
    id: str
    workflow_id: str
    project_id: str
    cron: str
    airflow_dag_id: str
    enabled: bool
    created_at: datetime


class JobOut(BaseModel):
    id: str
    workflow_id: str | None = None
    project_id: str
    kind: str
    status: str
    airflow_run_id: str | None = None
    yarn_application_id: str | None = None
    error: str | None = None
    created_at: datetime
