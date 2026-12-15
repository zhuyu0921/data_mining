"""Tests for JupyterHub DockerSpawner isolation, shared project mounts, and EG config."""

from __future__ import annotations

import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).parents[2]
HUB_CONFIG_PATH = REPO_ROOT / "jupyterhub" / "jupyterhub_config.py"


def _load_hub_config(monkeypatch):
    monkeypatch.setenv("HUB_ADMIN_USERS", "admin")
    monkeypatch.setenv("HUB_PUBLIC_URL", "https://hub.example")
    monkeypatch.setenv("JUPYTERHUB_SERVICE_TOKEN", "super-secret-service-token")
    config = SimpleNamespace(
        JupyterHub=SimpleNamespace(),
        Authenticator=SimpleNamespace(),
        NativeAuthenticator=SimpleNamespace(),
        DockerSpawner=SimpleNamespace(),
        Spawner=SimpleNamespace(),
    )
    namespace = runpy.run_path(
        str(HUB_CONFIG_PATH),
        init_globals={"get_config": lambda: config},
    )
    return config, namespace


def test_hub_spawner_enforces_unprivileged_isolation_and_no_docker_sock(monkeypatch) -> None:
    config, _ = _load_hub_config(monkeypatch)

    volumes = getattr(config.DockerSpawner, "volumes", {})
    assert not any("docker.sock" in str(k) or "docker.sock" in str(v) for k, v in volumes.items())
    assert any("/home/jovyan" in str(v) for v in volumes.values())

    host_cfg = getattr(config.DockerSpawner, "extra_host_config", {})
    assert host_cfg.get("privileged") is False

    env = getattr(config.DockerSpawner, "environment", {})
    assert "JUPYTERHUB_SERVICE_TOKEN" not in env
    assert "SECRET_KEY" not in env
    assert "JUPYTER_GATEWAY_URL" in env


def test_build_project_volumes_enforces_ro_and_rw_modes(monkeypatch) -> None:
    _, namespace = _load_hub_config(monkeypatch)
    build_project_volumes = namespace["build_project_volumes"]

    mounts = build_project_volumes(
        [
            {"id": "11111111-1111-1111-1111-111111111111", "access": "owner"},
            {"id": "22222222-2222-2222-2222-222222222222", "access": "edit"},
            {"id": "33333333-3333-3333-3333-333333333333", "access": "view"},
        ],
        storage_root="/var/lib/dm-platform",
    )

    assert mounts["/var/lib/dm-platform/projects/11111111-1111-1111-1111-111111111111"] == {
        "bind": "/home/jovyan/projects/11111111-1111-1111-1111-111111111111",
        "mode": "rw",
    }
    assert mounts["/var/lib/dm-platform/projects/22222222-2222-2222-2222-222222222222"] == {
        "bind": "/home/jovyan/projects/22222222-2222-2222-2222-222222222222",
        "mode": "rw",
    }
    assert mounts["/var/lib/dm-platform/projects/33333333-3333-3333-3333-333333333333"] == {
        "bind": "/home/jovyan/projects/33333333-3333-3333-3333-333333333333",
        "mode": "ro",
    }


def test_build_project_volumes_rejects_traversal(monkeypatch) -> None:
    _, namespace = _load_hub_config(monkeypatch)
    build_project_volumes = namespace["build_project_volumes"]

    with pytest.raises(ValueError):
        build_project_volumes(
            [{"id": "../../etc", "access": "view"}],
            storage_root="/var/lib/dm-platform",
        )


def test_enterprise_gateway_yarn_kernelspec_has_no_embedded_secrets() -> None:
    spec_path = REPO_ROOT / "enterprise-gateway" / "kernel-py-spark-yarn.json"
    data = json.loads(spec_path.read_text())
    assert data["language"] == "python"
    assert "yarn" in data["display_name"].lower()
    raw = json.dumps(data).lower()
    assert "password" not in raw
    assert "secret" not in raw


def test_pre_spawn_hook_mounts_shared_projects_and_published_packages(monkeypatch) -> None:
    monkeypatch.setenv("PLATFORM_DATA_HOST_PATH", "/srv/dm-data")
    config, namespace = _load_hub_config(monkeypatch)
    assert config.DockerSpawner.pre_spawn_hook is namespace["configure_user_volumes"]

    spawner = SimpleNamespace(user=SimpleNamespace(name="alice"), volumes={})
    namespace["configure_user_volumes"](
        spawner,
        fetcher=lambda username: [
            {"id": "proj-rw", "access": "edit"},
            {"id": "proj-ro", "access": "view"},
        ],
    )

    assert spawner.volumes["dm-user-{username}"] == "/home/jovyan/work"
    assert spawner.volumes["/srv/dm-data/packages/versions"] == {
        "bind": "/opt/dm-packages",
        "mode": "ro",
    }
    assert spawner.volumes["/srv/dm-data/projects/proj-rw"] == {
        "bind": "/home/jovyan/projects/proj-rw",
        "mode": "rw",
    }
    assert spawner.volumes["/srv/dm-data/projects/proj-ro"] == {
        "bind": "/home/jovyan/projects/proj-ro",
        "mode": "ro",
    }


def test_internal_projects_by_user_requires_service_token(harness, monkeypatch) -> None:
    monkeypatch.setenv("JUPYTERHUB_SERVICE_TOKEN", "internal-secret-token")
    harness.as_user("alice")
    created = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "SharedData"}
    )
    assert created.status_code == 201
    proj_id = created.json()["id"]

    unauth = harness.client.get(
        "/services/dm-platform-api/api/projects/internal/by-user/alice"
    )
    assert unauth.status_code == 403

    wrong = harness.client.get(
        "/services/dm-platform-api/api/projects/internal/by-user/alice",
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert wrong.status_code == 403

    ok = harness.client.get(
        "/services/dm-platform-api/api/projects/internal/by-user/alice",
        headers={"Authorization": "Bearer internal-secret-token"},
    )
    assert ok.status_code == 200
    assert ok.json() == [{"id": proj_id, "access": "owner"}]


def test_user_dockerfile_builds_and_installs_labextension() -> None:
    dockerfile = (REPO_ROOT / "docker" / "user.Dockerfile").read_text()
    assert "npm run build" in dockerfile
    assert "jupyter labextension build" in dockerfile
    assert "labextensions/@dm-platform/sql-workbench" in dockerfile


def test_hub_config_rejects_relative_platform_data_host_path(monkeypatch) -> None:
    monkeypatch.setenv("PLATFORM_DATA_HOST_PATH", "./data/platform")
    with pytest.raises(RuntimeError, match="absolute host path"):
        _load_hub_config(monkeypatch)


def test_compose_requires_platform_data_host_path() -> None:
    compose = (REPO_ROOT / "compose.yaml").read_text()
    assert "PLATFORM_DATA_HOST_PATH:?Set PLATFORM_DATA_HOST_PATH" in compose
