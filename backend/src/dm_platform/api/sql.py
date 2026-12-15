"""Read-only SQL execution route."""

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from dm_platform.api.deps import DbSession, HubIdentityDep
from dm_platform.services.projects import ProjectService
from dm_platform.services.sql import SqlService
from dm_platform.services.users import resolve_user

router = APIRouter()


class SqlExecuteRequest(BaseModel):
    project_id: str
    connection_id: str
    statement: str = Field(min_length=1)
    params: dict[str, Any] | None = None


class SqlResultOut(BaseModel):
    columns: list[str]
    rows: list[list[Any]]
    row_count: int
    truncated: bool


@router.post("/execute", response_model=SqlResultOut)
def execute_sql(
    payload: SqlExecuteRequest, db: DbSession, identity: HubIdentityDep
) -> SqlResultOut:
    user = resolve_user(db, identity.username, identity.is_admin)
    ProjectService(db).require_access(payload.project_id, user.id, write=True)
    result = SqlService(db).execute(
        payload.connection_id, user.id, payload.statement, payload.params
    )
    return SqlResultOut(
        columns=result.columns,
        rows=result.rows,
        row_count=result.row_count,
        truncated=result.truncated,
    )
