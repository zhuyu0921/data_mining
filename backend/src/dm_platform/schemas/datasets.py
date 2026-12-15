"""Dataset metadata response contract."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    name: str
    size_bytes: int
    content_type: str | None
    created_by: str
    created_at: datetime
