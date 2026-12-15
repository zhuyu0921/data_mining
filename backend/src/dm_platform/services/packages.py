"""Administrator-only immutable algorithm package registry service."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from dm_platform.models.package import AlgorithmPackage
from dm_platform.models.user import User
from dm_platform.schemas.packages import PackageManifest, PublishedPackageSummary
from dm_platform.services.manifest import validate_wheel_bytes
from dm_platform.services.storage import StorageService
from dm_platform.workflows.spec import (
    OperatorCatalog,
    OperatorDefinition,
    OperatorFn,
    PortDefinition,
)

_OPERATOR_EXEC_CODE = (
    "import importlib, json, sys; "
    "payload = json.loads(sys.stdin.read()); "
    "sys.path.insert(0, payload['wheel_path']); "
    "mod_name, fn_name = payload['entry_point'].split(':', 1); "
    "fn = getattr(importlib.import_module(mod_name), fn_name); "
    "result = fn(payload['inputs'], payload['params']); "
    "sys.stdout.write(json.dumps(result))"
)


_SITECUSTOMIZE_CODE = (
    '"""Auto-register active published algorithm package versions on sys.path."""\n\n'
    "import json\n"
    "import os\n"
    "import sys\n\n"
    "_ROOT = os.path.dirname(os.path.abspath(__file__))\n"
    '_INDEX = os.path.join(_ROOT, "index.json")\n'
    "if os.path.exists(_INDEX):\n"
    "    try:\n"
    '        with open(_INDEX, encoding="utf-8") as _fh:\n'
    "            _entries = json.load(_fh)\n"
    "        if isinstance(_entries, dict):\n"
    "            for _rel_path in _entries.values():\n"
    "                _full = os.path.normpath(os.path.join(_ROOT, str(_rel_path)))\n"
    "                if _full.startswith(_ROOT + os.sep) and _full not in sys.path:\n"
    "                    sys.path.append(_full)\n"
    "    except Exception:\n"
    "        pass\n"
)


def _update_versions_index(versions_root: Path, package_id: str, version: str) -> None:
    """Record active version path in index.json and ensure sitecustomize.py exists."""
    versions_root.mkdir(parents=True, exist_ok=True)
    index_path = versions_root / "index.json"
    entries: dict[str, str] = {}
    if index_path.exists():
        try:
            loaded = json.loads(index_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                entries = {str(k): str(v) for k, v in loaded.items()}
        except Exception:
            entries = {}
    entries[package_id] = f"{package_id}/{version}"
    tmp_index = index_path.with_suffix(".json.tmp")
    tmp_index.write_text(json.dumps(entries, indent=2), encoding="utf-8")
    os.replace(tmp_index, index_path)

    sitecustomize_path = versions_root / "sitecustomize.py"
    sitecustomize_path.write_text(_SITECUSTOMIZE_CODE, encoding="utf-8")


def _extract_wheel_to_site_packages(wheel_bytes: bytes, site_dir: Path) -> None:
    """Safely extract validated wheel contents into the shared read-only site-packages dir."""
    site_dir.mkdir(parents=True, exist_ok=True)
    root = site_dir.resolve()
    with zipfile.ZipFile(io.BytesIO(wheel_bytes), "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            member = info.filename
            if member.startswith("/") or "\\" in member or ".." in PurePosixPath(member).parts:
                raise ValueError(f"unsafe wheel member: {member!r}")
            target = (root / member).resolve()
            if not target.is_relative_to(root):
                raise ValueError(f"wheel extraction escaped root: {member!r}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(info))


def _make_wheel_executor(
    wheel_path: Path, entry_point: str, *, timeout_seconds: int = 60
) -> OperatorFn:
    """Return an isolated subprocess executor that runs a published wheel entry point."""

    def _execute(inputs: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
        if not wheel_path.exists():
            raise RuntimeError(f"published wheel artifact missing: {wheel_path.name}")
        env = {
            "PATH": os.environ.get("PATH", ""),
            "PYTHONNOUSERSITE": "1",
        }
        payload = json.dumps(
            {
                "wheel_path": str(wheel_path),
                "entry_point": entry_point,
                "inputs": inputs,
                "params": params,
            }
        )
        completed = subprocess.run(
            [sys.executable, "-I", "-c", _OPERATOR_EXEC_CODE],
            input=payload,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env=env,
            shell=False,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"published operator '{entry_point}' failed: {completed.stderr.strip()}"
            )
        output = json.loads(completed.stdout)
        if not isinstance(output, dict):
            raise RuntimeError(f"published operator '{entry_point}' must return a dict")
        return output

    return _execute


def _to_summary(pkg: AlgorithmPackage) -> PublishedPackageSummary:
    manifest = PackageManifest.model_validate(pkg.manifest_json)
    return PublishedPackageSummary(
        id=pkg.id,
        package_id=pkg.package_id,
        version=pkg.version,
        display_name=pkg.display_name,
        entry_point=pkg.entry_point,
        wheel_sha256=pkg.wheel_sha256,
        inputs=manifest.inputs,
        outputs=manifest.outputs,
        parameters=manifest.parameters,
        published_at=pkg.published_at,
    )


class PackageService:
    def __init__(self, db: Session, storage: StorageService | None = None) -> None:
        self.db = db
        self.storage = storage or StorageService()

    def publish(
        self,
        *,
        actor: User,
        wheel_filename: str,
        wheel_bytes: bytes,
        manifest: PackageManifest,
    ) -> PublishedPackageSummary:
        if not actor.is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="administrator privileges are required to publish algorithm packages",
            )

        try:
            actual_sha = validate_wheel_bytes(wheel_bytes, manifest, wheel_filename)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        existing = self.db.scalar(
            select(AlgorithmPackage).where(
                AlgorithmPackage.package_id == manifest.id,
                AlgorithmPackage.version == manifest.version,
            )
        )
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"package '{manifest.id}@{manifest.version}' already exists",
            )

        storage_key = f"packages/{manifest.id}/{manifest.version}/{wheel_filename}"
        wheel_path: Path = self.storage.resolve(storage_key)
        wheel_path.parent.mkdir(parents=True, exist_ok=True)
        wheel_path.write_bytes(wheel_bytes)

        manifest_key = f"packages/{manifest.id}/{manifest.version}/manifest.json"
        self.storage.resolve(manifest_key).write_text(
            json.dumps(manifest.model_dump(), indent=2),
            encoding="utf-8",
        )

        # Extract into an immutable, version-isolated directory so publishing a new
        # version never overwrites earlier versions mounted at /opt/dm-packages,
        # and update index.json + sitecustomize.py so Notebooks can import directly.
        versions_root = self.storage.resolve("packages/versions")
        version_dir = self.storage.resolve(
            f"packages/versions/{manifest.id}/{manifest.version}"
        )
        _extract_wheel_to_site_packages(wheel_bytes, version_dir)
        _update_versions_index(versions_root, manifest.id, manifest.version)

        pkg = AlgorithmPackage(
            package_id=manifest.id,
            version=manifest.version,
            display_name=manifest.display_name,
            entry_point=manifest.entry_point,
            wheel_sha256=actual_sha,
            wheel_storage_key=storage_key,
            manifest_json=manifest.model_dump(),
            published_by=actor.id,
        )
        self.db.add(pkg)
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            self.storage.delete(storage_key)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"package '{manifest.id}@{manifest.version}' already exists",
            ) from exc
        self.db.refresh(pkg)
        return _to_summary(pkg)

    def list_for_user(self, user_id: str) -> list[PublishedPackageSummary]:
        _ = user_id
        rows = self.db.scalars(
            select(AlgorithmPackage).order_by(
                AlgorithmPackage.package_id, AlgorithmPackage.version
            )
        ).all()
        return [_to_summary(pkg) for pkg in rows]

    def get_wheel_path(self, package_record_id: str) -> tuple[AlgorithmPackage, Path]:
        pkg = self.db.get(AlgorithmPackage, package_record_id)
        if pkg is None:
            raise HTTPException(status_code=404, detail="package not found")
        path = self.storage.resolve(pkg.wheel_storage_key)
        if not path.exists():
            raise HTTPException(status_code=404, detail="package wheel artifact missing")
        return pkg, path


def register_published_operators(
    db: Session,
    catalog: OperatorCatalog,
    *,
    storage: StorageService | None = None,
) -> None:
    """Register every published algorithm package as an executable typed operator."""
    store = storage or StorageService()
    rows = db.scalars(select(AlgorithmPackage)).all()
    for pkg in rows:
        manifest = PackageManifest.model_validate(pkg.manifest_json)
        wheel_path = store.resolve(pkg.wheel_storage_key)
        catalog.register(
            OperatorDefinition(
                id=manifest.id,
                version=manifest.version,
                display_name=manifest.display_name,
                inputs=[PortDefinition.model_validate(p) for p in manifest.inputs],
                outputs=[PortDefinition.model_validate(p) for p in manifest.outputs],
                parameters=manifest.parameters,
                entry_point=manifest.entry_point,
            ),
            executor=_make_wheel_executor(wheel_path, manifest.entry_point),
        )
