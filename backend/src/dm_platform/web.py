"""Serve the bundled workbench without exposing storage or shadowing API paths."""

import os
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, RedirectResponse

router = APIRouter(include_in_schema=False)
WORKBENCH_PATH = "/services/dm-platform-api/workbench/"


@router.get("/")
def service_home() -> RedirectResponse:
    return RedirectResponse(WORKBENCH_PATH)


@router.get("/workbench/")
@router.get("/workbench/{asset_path:path}")
def workbench_asset(asset_path: str = "index.html") -> FileResponse:
    default_dist = Path(__file__).resolve().parents[3] / "frontend" / "dist"
    root = Path(os.environ.get("WORKBENCH_DIST", str(default_dist))).resolve()
    if not asset_path:
        asset_path = "index.html"
    target = (root / asset_path).resolve()
    if not target.is_relative_to(root) or any(
        part.startswith(".") for part in Path(asset_path).parts
    ):
        raise HTTPException(status_code=404, detail="asset not found")
    if not target.is_file():
        if asset_path == "index.html":
            raise HTTPException(
                status_code=503, detail="workbench is not built; run frontend build"
            )
        raise HTTPException(status_code=404, detail="asset not found")
    return FileResponse(
        target,
        headers={
            "Cache-Control": "no-cache",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "same-origin",
            "Content-Security-Policy": (
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; connect-src 'self'; font-src 'self'; "
                "object-src 'none'; base-uri 'self'; frame-ancestors 'self'"
            ),
        },
    )
