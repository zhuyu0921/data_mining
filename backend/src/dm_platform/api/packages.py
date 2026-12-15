"""Algorithm package registry API routes (admin publish, authenticated list/download)."""

from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from dm_platform.api.deps import DbSession, HubIdentityDep
from dm_platform.schemas.packages import PackageManifest, PublishedPackageSummary
from dm_platform.services.packages import PackageService
from dm_platform.services.users import resolve_user

router = APIRouter(prefix="/packages")


@router.get("", response_model=list[PublishedPackageSummary])
def list_packages(
    db: DbSession,
    identity: HubIdentityDep,
) -> list[PublishedPackageSummary]:
    user = resolve_user(db, identity.username, identity.is_admin)
    return PackageService(db).list_for_user(user.id)


@router.post("", response_model=PublishedPackageSummary, status_code=status.HTTP_201_CREATED)
async def publish_package(
    db: DbSession,
    identity: HubIdentityDep,
    manifest: Annotated[str, Form()],
    wheel: Annotated[UploadFile, File()],
) -> PublishedPackageSummary:
    user = resolve_user(db, identity.username, identity.is_admin)
    try:
        parsed_manifest = PackageManifest.model_validate(json.loads(manifest))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"invalid manifest JSON: {exc}",
        ) from exc

    wheel_bytes = await wheel.read()
    return PackageService(db).publish(
        actor=user,
        wheel_filename=wheel.filename or "",
        wheel_bytes=wheel_bytes,
        manifest=parsed_manifest,
    )


@router.get("/{record_id}/wheel")
def download_package_wheel(
    record_id: str,
    db: DbSession,
    identity: HubIdentityDep,
) -> FileResponse:
    resolve_user(db, identity.username, identity.is_admin)
    pkg, path = PackageService(db).get_wheel_path(record_id)
    return FileResponse(
        path=path,
        media_type="application/octet-stream",
        filename=path.name,
        headers={"X-Package-Sha256": pkg.wheel_sha256},
    )
