"""Validation for algorithm package manifests and Python wheel archives."""

from __future__ import annotations

import hashlib
import io
import re
import zipfile
from pathlib import PurePosixPath

from dm_platform.schemas.packages import PackageManifest

_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$")
_VERSION_RE = re.compile(r"^[0-9]+(\.[0-9]+){1,3}([a-zA-Z0-9.-]*)?$")
_ENTRY_POINT_RE = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*:[A-Za-z_][A-Za-z0-9_]*$"
)
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def validate_manifest(manifest: PackageManifest) -> None:
    if not _ID_RE.fullmatch(manifest.id) or ".." in manifest.id or "/" in manifest.id:
        raise ValueError(f"invalid package id: {manifest.id!r}")
    if not _VERSION_RE.fullmatch(manifest.version):
        raise ValueError(f"invalid package version: {manifest.version!r}")
    if not _ENTRY_POINT_RE.fullmatch(manifest.entry_point):
        raise ValueError(f"invalid entry_point: {manifest.entry_point!r}")
    if not _SHA256_RE.fullmatch(manifest.wheel_sha256):
        raise ValueError("wheel_sha256 must be a 64-character hex SHA-256 digest")


def validate_wheel_bytes(
    wheel_bytes: bytes,
    manifest: PackageManifest,
    filename: str,
) -> str:
    """Validate wheel archive safety, hash, and top-level module presence."""
    validate_manifest(manifest)

    if not filename.endswith(".whl") or "/" in filename or "\\" in filename or ".." in filename:
        raise ValueError("wheel filename must be a simple .whl file name")

    actual_sha = hashlib.sha256(wheel_bytes).hexdigest()
    if actual_sha.lower() != manifest.wheel_sha256.lower():
        raise ValueError(
            f"wheel sha256 mismatch: expected {manifest.wheel_sha256}, got {actual_sha}"
        )

    module_root = manifest.entry_point.split(":", 1)[0].split(".", 1)[0]
    try:
        with zipfile.ZipFile(io.BytesIO(wheel_bytes), "r") as zf:
            names = zf.namelist()
            if not names:
                raise ValueError("wheel archive is empty")
            has_dist_info = False
            has_module = False
            for member in names:
                if member.startswith("/") or "\\" in member or ".." in PurePosixPath(member).parts:
                    raise ValueError(f"unsafe path in wheel archive: {member!r}")
                if ".dist-info/WHEEL" in member or ".dist-info/METADATA" in member:
                    has_dist_info = True
                if (
                    member == f"{module_root}.py"
                    or member.startswith(f"{module_root}/")
                ):
                    has_module = True
            if not has_dist_info:
                raise ValueError("wheel archive is missing .dist-info metadata")
            if not has_module:
                raise ValueError(
                    f"wheel archive does not contain module '{module_root}' for entry_point"
                )
    except zipfile.BadZipFile as exc:
        raise ValueError("uploaded file is not a valid wheel zip archive") from exc

    return actual_sha
