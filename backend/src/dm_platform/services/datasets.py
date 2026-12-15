"""Dataset metadata and authorized streaming downloads."""

from urllib.parse import quote

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from dm_platform.models.dataset import Dataset
from dm_platform.services.projects import ProjectService
from dm_platform.services.storage import StorageService, StoredFile


class DatasetService:
    def __init__(self, db: Session, storage: StorageService | None = None) -> None:
        self.db = db
        self.storage = storage or StorageService()

    def create_record(self, project_id: str, user_id: str, stored: StoredFile) -> Dataset:
        dataset = Dataset(
            project_id=project_id,
            name=stored.display_name,
            storage_key=stored.storage_key,
            size_bytes=stored.size_bytes,
            content_type=stored.content_type,
            created_by=user_id,
        )
        self.db.add(dataset)
        self.db.commit()
        self.db.refresh(dataset)
        return dataset

    def get(self, dataset_id: str, user_id: str) -> Dataset:
        dataset = self.db.get(Dataset, dataset_id)
        if dataset is None:
            raise HTTPException(status_code=404, detail="dataset not found")
        ProjectService(self.db).require_access(dataset.project_id, user_id)
        return dataset

    def open_download(self, dataset_id: str, user_id: str) -> StreamingResponse:
        dataset = self.get(dataset_id, user_id)
        path = self.storage.resolve(dataset.storage_key)
        if not path.is_file():
            raise HTTPException(status_code=404, detail="dataset content not found")

        def _iter_file() -> object:
            with path.open("rb") as handle:
                yield from handle

        filename = quote(dataset.name)
        return StreamingResponse(
            _iter_file(),
            media_type=dataset.content_type or "application/octet-stream",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
