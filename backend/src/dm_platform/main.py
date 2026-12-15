import os
import tempfile
import urllib.request

import boto3
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, text

from dm_platform import web
from dm_platform.api import auth, session
from dm_platform.api.router import api_router
from dm_platform.config import settings

app = FastAPI(title="Data Mining Platform", version="0.1.0")
app.include_router(api_router, prefix="/services/dm-platform-api")
app.include_router(auth.router, prefix="/services/dm-platform-api")
app.include_router(session.router, prefix="/services/dm-platform-api")
app.include_router(web.router, prefix="/services/dm-platform-api")


def _probe_database() -> str | None:
    """Return an error message when the database is unreachable, else None."""
    engine = None
    try:
        engine = create_engine(settings.build_database_url(), pool_pre_ping=True)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:  # pragma: no cover - requires a live database
        return "database is not reachable"
    finally:
        if engine is not None:
            engine.dispose()
    return None


def _probe_storage() -> str | None:
    """Return an error message when the local artifact store is unusable, else None."""
    root = settings.storage_root
    if not os.path.isdir(root):
        return "storage root is not a directory"
    try:
        with tempfile.NamedTemporaryFile(dir=root) as handle:
            handle.write(b"ok")
            handle.flush()
            os.fsync(handle.fileno())
    except OSError:
        return "storage root is not writable"
    return None


def _probe_s3() -> str | None:
    """Return an error message when the object store is unreachable, else None."""
    if not settings.s3_complete:
        return "object storage configuration is incomplete"
    try:
        client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
        )
        client.head_bucket(Bucket=settings.s3_bucket)
    except Exception:  # pragma: no cover - requires a live object store
        return "object storage is not reachable"
    return None


def _probe_hub() -> str | None:
    """Return an error message when the internal hub is unreachable, else None."""
    try:
        # The Hub root redirects to the public origin. Probe the private API,
        # which stays reachable inside Docker even with a localhost public URL.
        url = settings.hub_internal_url.rstrip("/") + "/hub/api"
        with urllib.request.urlopen(url, timeout=5) as response:
            if response.status >= 500:
                return "hub is not reachable"
    except Exception:  # pragma: no cover - requires a live hub
        return "hub is not reachable"
    return None


def _run_checks() -> dict[str, dict]:
    """Probe each configured dependency; omit unconfigured, optional dependencies."""
    checks: dict[str, dict] = {"storage": _format_check(_probe_storage)}
    if settings.database_configured:
        checks["database"] = _format_check(_probe_database)
    if settings.s3_configured:
        checks["object_storage"] = _format_check(_probe_s3)
    if settings.hub_internal_url:
        checks["hub"] = _format_check(_probe_hub)
    return checks


def _format_check(probe) -> dict:
    detail = probe()
    return {"status": "up" if detail is None else "down", "detail": detail}


@app.get("/health/live")
@app.get("/services/dm-platform-api/health/live", include_in_schema=False)
def health_live() -> dict:
    return {"status": "ok"}


@app.get("/health/ready")
@app.get("/services/dm-platform-api/health/ready", include_in_schema=False)
def health_ready() -> JSONResponse:
    checks = _run_checks()
    ready = all(check["status"] == "up" for check in checks.values())
    body = {"status": "ready" if ready else "not_ready", "checks": checks}
    return JSONResponse(status_code=200 if ready else 503, content=body)
