"""Connection request/response contracts without credential leakage."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ConnectionEngine = Literal["sqlite", "mysql", "oracle", "postgres", "gaussdb"]


class ConnectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    engine: ConnectionEngine
    host: str | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    database: str = Field(min_length=1, max_length=1000)
    username: str | None = None
    password: str | None = None
    options: dict[str, Any] = Field(default_factory=dict)


class ConnectionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    engine: ConnectionEngine | None = None
    host: str | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    database: str | None = Field(default=None, min_length=1, max_length=1000)
    username: str | None = None
    password: str | None = None
    options: dict[str, Any] | None = None


class ConnectionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    engine: str
    host: str | None
    port: int | None
    database: str
    username: str | None
    created_by: str
    created_at: datetime
    updated_at: datetime
