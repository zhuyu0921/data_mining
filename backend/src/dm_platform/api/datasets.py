"""Streaming dataset upload and download routes."""

from typing import Annotated

from fastapi import APIRouter, File, UploadFile

from dm_platform.api.deps import DbSession, HubIdentityDep
from dm_platform.config import settings
from dm_platform.schemas.datasets import DatasetOut
from dm_platform.services.datasets import DatasetService
from dm_platform.services.projects import ProjectService
from dm_platform.services.storage import StorageService
from dm_platform.services.users import resolve_user

router = APIRouter()


@router.post(
    "/projects/{project_id}/datasets", response_model=DatasetOut, status_code=201
)
def upload_dataset(
    project_id: str,
    db: DbSession,
    identity: HubIdentityDep,
    file: Annotated[UploadFile, File()],
) -> DatasetOut:
    user = resolve_user(db, identity.username, identity.is_admin)
    ProjectService(db).require_access(project_id, user.id, write=True)
    storage = StorageService()
    stored = storage.save_upload(
        project_id,
        file.filename,
        file.file,
        settings.max_upload_size,
        content_type=file.content_type,
    )
    try:
        return DatasetService(db).create_record(project_id, user.id, stored)
    except Exception:
        storage.delete(stored.storage_key)
        raise


@router.get("/datasets/{dataset_id}", response_model=DatasetOut)
def get_dataset(dataset_id: str, db: DbSession, identity: HubIdentityDep) -> DatasetOut:
    user = resolve_user(db, identity.username, identity.is_admin)
    return DatasetService(db).get(dataset_id, user.id)


@router.get("/datasets/{dataset_id}/content")
def download_dataset(dataset_id: str, db: DbSession, identity: HubIdentityDep):
    user = resolve_user(db, identity.username, identity.is_admin)
    return DatasetService(db).open_download(dataset_id, user.id)
