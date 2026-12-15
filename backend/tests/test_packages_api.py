"""Tests for administrator-only immutable algorithm package registry API."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile

from dm_platform.config import settings


def _build_sample_wheel() -> tuple[bytes, dict]:
    buf = io.BytesIO()
    ops_source = (
        "def scale_column(inputs, params):\n"
        "    table = inputs['table']\n"
        "    col = params['column']\n"
        "    factor = float(params['factor'])\n"
        "    rows = [{**r, col: float(r[col]) * factor} for r in table['rows']]\n"
        "    return {'table': {'columns': list(table['columns']), 'rows': rows}}\n"
    )
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("dm_example_ops/__init__.py", "from .ops import scale_column\n")
        zf.writestr("dm_example_ops/ops.py", ops_source)
        zf.writestr("dm_example_ops-0.1.0.dist-info/WHEEL", "Wheel-Version: 1.0\n")
        zf.writestr(
            "dm_example_ops-0.1.0.dist-info/METADATA",
            "Name: dm-example-ops\nVersion: 0.1.0\n",
        )
    wheel_bytes = buf.getvalue()
    manifest = {
        "id": "dm_example_ops.scale_column",
        "version": "0.1.0",
        "display_name": "Scale Numeric Column",
        "entry_point": "dm_example_ops.ops:scale_column",
        "inputs": [{"name": "table", "data_type": "table", "required": True}],
        "outputs": [{"name": "table", "data_type": "table", "required": True}],
        "parameters": {
            "type": "object",
            "properties": {"column": {"type": "string"}, "factor": {"type": "number"}},
            "required": ["column", "factor"],
        },
        "wheel_sha256": hashlib.sha256(wheel_bytes).hexdigest(),
    }
    return wheel_bytes, manifest


def test_non_admin_cannot_publish_package(harness, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    wheel_bytes, manifest = _build_sample_wheel()

    harness.as_user("alice", is_admin=False)
    resp = harness.client.post(
        "/services/dm-platform-api/api/packages",
        data={"manifest": json.dumps(manifest)},
        files={"wheel": ("dm_example_ops-0.1.0-py3-none-any.whl", wheel_bytes)},
    )
    assert resp.status_code == 403


def test_admin_publish_immutability_and_operator_catalog_registration(
    harness, tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    wheel_bytes, manifest = _build_sample_wheel()

    harness.as_user("admin", is_admin=True)
    published = harness.client.post(
        "/services/dm-platform-api/api/packages",
        data={"manifest": json.dumps(manifest)},
        files={"wheel": ("dm_example_ops-0.1.0-py3-none-any.whl", wheel_bytes)},
    )
    assert published.status_code == 201
    record_id = published.json()["id"]

    # Duplicate (id, version) must be rejected as immutable.
    duplicate = harness.client.post(
        "/services/dm-platform-api/api/packages",
        data={"manifest": json.dumps(manifest)},
        files={"wheel": ("dm_example_ops-0.1.0-py3-none-any.whl", wheel_bytes)},
    )
    assert duplicate.status_code == 409

    # Regular user can list packages, download wheel, and see operator in platform catalog.
    harness.as_user("alice", is_admin=False)
    listed = harness.client.get("/services/dm-platform-api/api/packages")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["package_id"] == "dm_example_ops.scale_column"

    downloaded = harness.client.get(
        f"/services/dm-platform-api/api/packages/{record_id}/wheel"
    )
    assert downloaded.status_code == 200
    assert downloaded.content == wheel_bytes

    ops = harness.client.get("/services/dm-platform-api/api/operators")
    assert ops.status_code == 200
    op_ids = {(op["id"], op["version"]) for op in ops.json()["operators"]}
    assert ("dm_example_ops.scale_column", "0.1.0") in op_ids

    # Extracted into immutable version-isolated directory for /opt/dm-packages mount.
    v1_ops = (
        tmp_path
        / "packages"
        / "versions"
        / "dm_example_ops.scale_column"
        / "0.1.0"
        / "dm_example_ops"
        / "ops.py"
    )
    assert v1_ops.exists()

    # Publish a second version (0.2.0) and verify 0.1.0 is NOT overwritten.
    buf2 = io.BytesIO()
    with zipfile.ZipFile(buf2, "w") as zf:
        zf.writestr(
            "dm_example_ops/__init__.py",
            "VERSION = '0.2.0'\nfrom .ops import scale_column\n",
        )
        zf.writestr("dm_example_ops/ops.py", "def scale_column(i, p): return {'v': 2}\n")
        zf.writestr("dm_example_ops-0.2.0.dist-info/WHEEL", "Wheel-Version: 1.0\n")
        zf.writestr(
            "dm_example_ops-0.2.0.dist-info/METADATA",
            "Name: dm-example-ops\nVersion: 0.2.0\n",
        )
    wheel2 = buf2.getvalue()
    manifest2 = {
        **manifest,
        "version": "0.2.0",
        "wheel_sha256": hashlib.sha256(wheel2).hexdigest(),
    }
    harness.as_user("admin", is_admin=True)
    pub2 = harness.client.post(
        "/services/dm-platform-api/api/packages",
        data={"manifest": json.dumps(manifest2)},
        files={"wheel": ("dm_example_ops-0.2.0-py3-none-any.whl", wheel2)},
    )
    assert pub2.status_code == 201
    v2_ops = (
        tmp_path
        / "packages"
        / "versions"
        / "dm_example_ops.scale_column"
        / "0.2.0"
        / "dm_example_ops"
        / "ops.py"
    )
    assert v2_ops.exists()
    assert "float(r[col]) * factor" in v1_ops.read_text()
    assert "return {'v': 2}" in v2_ops.read_text()

    # Verify a Notebook-like Python subprocess with PYTHONPATH=/opt/dm-packages
    # can directly `from dm_example_ops import scale_column` without manual path hacks.
    import os
    import subprocess
    import sys

    notebook_env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(tmp_path / "packages" / "versions"),
    }
    imported = subprocess.run(
        [
            sys.executable,
            "-c",
            "from dm_example_ops import scale_column; print(scale_column({}, {})['v'])",
        ],
        env=notebook_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert imported.returncode == 0, imported.stderr
    assert imported.stdout.strip() == "2"

    # Earlier immutable version 0.1.0 remains directly importable when explicitly pinned.
    pinned_env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(
            tmp_path / "packages" / "versions" / "dm_example_ops.scale_column" / "0.1.0"
        ),
    }
    pinned = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from dm_example_ops import scale_column; "
                "r = scale_column({'table': {'columns': ['a'], 'rows': [{'a': 4}]}}, "
                "{'column': 'a', 'factor': 3}); "
                "print(r['table']['rows'][0]['a'])"
            ),
        ],
        env=pinned_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert pinned.returncode == 0, pinned.stderr
    assert pinned.stdout.strip() == "12.0"
    harness.as_user("alice", is_admin=False)

    # Published operator executes end-to-end inside a workflow run.
    proj_id = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "PkgRun"}
    ).json()["id"]
    wf = harness.client.post(
        "/services/dm-platform-api/api/workflows",
        json={
            "project_id": proj_id,
            "name": "Use Published Op",
            "spec": {
                "id": "wf-pkg",
                "version": "1.0.0",
                "nodes": [
                    {
                        "id": "load",
                        "operator_id": "sample.load",
                        "operator_version": "1.0.0",
                        "parameters": {"rows": [{"region": "east", "amount": 10}]},
                    },
                    {
                        "id": "scale",
                        "operator_id": "dm_example_ops.scale_column",
                        "operator_version": "0.1.0",
                        "parameters": {"column": "amount", "factor": 2.5},
                    },
                ],
                "edges": [
                    {
                        "source_node": "load",
                        "source_port": "table",
                        "target_node": "scale",
                        "target_port": "table",
                    }
                ],
            },
        },
    )
    assert wf.status_code == 201
    run = harness.client.post(
        f"/services/dm-platform-api/api/workflows/{wf.json()['id']}/runs"
    )
    assert run.status_code == 201
    assert run.json()["status"] == "succeeded"
    assert run.json()["node_results"]["scale"]["summary"]["table"]["rows_preview"] == [
        {"region": "east", "amount": 25.0}
    ]
