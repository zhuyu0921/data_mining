"""Tests for algorithm package manifest and wheel archive validation."""

from __future__ import annotations

import hashlib
import io
import zipfile

import pytest

from dm_platform.schemas.packages import PackageManifest
from dm_platform.services.manifest import validate_wheel_bytes


def _make_wheel(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _valid_wheel_and_manifest() -> tuple[bytes, PackageManifest]:
    wheel = _make_wheel(
        {
            "dm_example_ops/__init__.py": b"from .ops import scale_column\n",
            "dm_example_ops/ops.py": b"def scale_column(i, p): return i\n",
            "dm_example_ops-0.1.0.dist-info/WHEEL": b"Wheel-Version: 1.0\n",
            "dm_example_ops-0.1.0.dist-info/METADATA": b"Name: dm-example-ops\nVersion: 0.1.0\n",
        }
    )
    sha = hashlib.sha256(wheel).hexdigest()
    manifest = PackageManifest(
        id="dm_example_ops.scale_column",
        version="0.1.0",
        display_name="Scale Column",
        entry_point="dm_example_ops.ops:scale_column",
        wheel_sha256=sha,
    )
    return wheel, manifest


def test_valid_wheel_and_manifest_pass() -> None:
    wheel, manifest = _valid_wheel_and_manifest()
    digest = validate_wheel_bytes(wheel, manifest, "dm_example_ops-0.1.0-py3-none-any.whl")
    assert digest == manifest.wheel_sha256


def test_wheel_path_traversal_is_rejected() -> None:
    wheel = _make_wheel(
        {
            "../evil.py": b"print('boom')\n",
            "dm_example_ops/ops.py": b"def scale_column(i, p): return i\n",
            "dm_example_ops-0.1.0.dist-info/WHEEL": b"Wheel-Version: 1.0\n",
        }
    )
    manifest = PackageManifest(
        id="dm_example_ops.scale_column",
        version="0.1.0",
        display_name="Scale Column",
        entry_point="dm_example_ops.ops:scale_column",
        wheel_sha256=hashlib.sha256(wheel).hexdigest(),
    )
    with pytest.raises(ValueError, match="unsafe path"):
        validate_wheel_bytes(wheel, manifest, "dm_example_ops-0.1.0-py3-none-any.whl")


def test_invalid_entry_point_is_rejected() -> None:
    wheel, manifest = _valid_wheel_and_manifest()
    bad = manifest.model_copy(update={"entry_point": "os.system;rm -rf /"})
    with pytest.raises(ValueError, match="entry_point"):
        validate_wheel_bytes(wheel, bad, "dm_example_ops-0.1.0-py3-none-any.whl")


def test_mismatched_module_in_wheel_is_rejected() -> None:
    wheel, manifest = _valid_wheel_and_manifest()
    bad = manifest.model_copy(update={"entry_point": "other_pkg.ops:run"})
    with pytest.raises(ValueError, match="does not contain module"):
        validate_wheel_bytes(wheel, bad, "dm_example_ops-0.1.0-py3-none-any.whl")


def test_sha256_mismatch_is_rejected() -> None:
    wheel, manifest = _valid_wheel_and_manifest()
    bad = manifest.model_copy(update={"wheel_sha256": "0" * 64})
    with pytest.raises(ValueError, match="sha256 mismatch"):
        validate_wheel_bytes(wheel, bad, "dm_example_ops-0.1.0-py3-none-any.whl")
