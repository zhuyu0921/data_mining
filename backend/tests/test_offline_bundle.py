"""Execute real packaging shell scripts with a fake external Docker executable."""

import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
IMAGES = [
    "dm-platform-api:latest",
    "dm-platform-hub:latest",
    "dm-platform-airflow-webserver:latest",
    "dm-platform-airflow-scheduler:latest",
    "postgres:16-alpine",
    "elyra/enterprise-gateway:3.2.3",
]


@pytest.fixture
def docker_env(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    docker = bindir / "docker"
    docker.write_text(
        f"#!{sys.executable}\n"
        + """import json, os, pathlib, sys
a = sys.argv[1:]
with open(os.environ['QA_DOCKER_LOG'], 'a') as out: out.write(json.dumps(a) + '\\n')
if 'config' in a:
    if '--images' in a: print('\\n'.join(json.loads(os.environ['QA_IMAGES'])))
    elif '--format' in a:
        names = ['api','hub','airflow-webserver','airflow-scheduler',
                 'postgres','enterprise-gateway']
        services = {n:{'image':v} for n,v in zip(names,json.loads(os.environ['QA_IMAGES']))}
        services['hub']['environment']={'DOCKER_NOTEBOOK_IMAGE':'qa/notebook:custom'}
        print(json.dumps({'services':services}))
elif a and a[0]=='save':
    i=a.index('-o'); pathlib.Path(a[i+1]).write_text(json.dumps(a[i+2:]))
"""
    )
    docker.chmod(0o755)
    log = tmp_path / "docker.jsonl"
    return {
        **os.environ,
        "PATH": str(bindir) + os.pathsep + os.environ["PATH"],
        "OUT_DIR": str(tmp_path / "out"),
        "QA_DOCKER_LOG": str(log),
        "QA_IMAGES": json.dumps(IMAGES),
    }, log


def test_bundle_contains_every_runtime_image_and_postgres_init(docker_env, tmp_path):
    env, log = docker_env
    result = subprocess.run(
        ["sh", str(REPO / "scripts/build-offline-bundle.sh")],
        env=env,
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    commands = [json.loads(line) for line in log.read_text().splitlines()]
    save = next(args for args in commands if args[0] == "save")
    exported = set(save[save.index("-o") + 2 :])
    assert set(IMAGES + ["qa/notebook:custom"]) <= exported
    with tarfile.open(Path(env["OUT_DIR"]) / "data-mining-platform-offline.tar") as archive:
        names = {name.removeprefix("./") for name in archive.getnames()}
        assert "config/docker/postgres-init.sql" in names
        assert "config/enterprise-gateway/kernel-py-spark-yarn.json" in names
        assert "images/images.txt" in names
        assert not any(name.endswith("/.env") for name in names)


def test_incomplete_bundle_is_rejected_before_docker_load(docker_env, tmp_path):
    env, log = docker_env
    incomplete = tmp_path / "bad.tar"
    with tarfile.open(incomplete, "w"):
        pass
    result = subprocess.run(
        [
            "sh",
            str(REPO / "scripts/install-offline-bundle.sh"),
            "--bundle",
            str(incomplete),
            "--target-dir",
            str(tmp_path / "install"),
        ],
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert not log.exists() or all(
        json.loads(line)[0] != "load" for line in log.read_text().splitlines()
    )


def test_digest_pinned_image_is_exported_with_a_loadable_tag(docker_env):
    env, log = docker_env
    images = [*IMAGES]
    pinned = "postgres:16-alpine@sha256:" + "a" * 64
    images[4] = pinned
    env["QA_IMAGES"] = json.dumps(images)
    result = subprocess.run(
        ["sh", str(REPO / "scripts/build-offline-bundle.sh")],
        env=env,
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    commands = [json.loads(line) for line in log.read_text().splitlines()]
    save = next(args for args in commands if args[0] == "save")
    exported = set(save[save.index("-o") + 2 :])
    assert all("@" not in image for image in exported), "digest-only saves lose RepoTags"
    with tarfile.open(Path(env["OUT_DIR"]) / "data-mining-platform-offline.tar") as archive:
        override = json.load(archive.extractfile("config/compose.override.yaml"))
        alias = override["services"]["postgres"]["image"]
        assert alias in exported and alias != pinned
        assert ["tag", pinned, alias] in commands
