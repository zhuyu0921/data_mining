"""Tests for Spark/YARN argument-list construction and status parsing."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from dm_platform.services.spark_yarn import SparkYarnService


def test_submit_passes_argument_list_without_shell() -> None:
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return SimpleNamespace(
            returncode=0,
            stdout="",
            stderr="Submitted application application_1734000000000_0042",
        )

    service = SparkYarnService(runner=fake_run)
    submitted = service.submit(
        "/opt/jobs/train.py",
        ["--input", "/data/sales.csv", "--epochs", "5"],
        queue="analytics",
    )

    assert submitted.application_id == "application_1734000000000_0042"
    assert captured["kwargs"]["shell"] is False
    assert isinstance(captured["cmd"], list)
    assert captured["cmd"] == [
        "spark-submit",
        "--master",
        "yarn",
        "--deploy-mode",
        "cluster",
        "--queue",
        "analytics",
        "/opt/jobs/train.py",
        "--input",
        "/data/sales.csv",
        "--epochs",
        "5",
    ]


def test_submit_rejects_unsafe_queue_name() -> None:
    service = SparkYarnService()
    with pytest.raises(ValueError, match="queue"):
        service.build_submit_command("/opt/jobs/train.py", [], queue="prod; rm -rf /")


def test_status_parses_yarn_application_state() -> None:
    def fake_run(cmd, **kwargs):
        assert kwargs["shell"] is False
        assert cmd == ["yarn", "application", "-status", "application_1734000000000_0042"]
        return SimpleNamespace(returncode=0, stdout="State : RUNNING\n", stderr="")

    service = SparkYarnService(runner=fake_run)
    st = service.status("application_1734000000000_0042")
    assert st.state == "running"


def test_status_rejects_invalid_application_id() -> None:
    service = SparkYarnService()
    with pytest.raises(ValueError, match="application id"):
        service.status("not-a-yarn-id")


def test_cancel_invokes_yarn_application_kill_without_shell() -> None:
    captured = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["shell"] = kwargs["shell"]
        return SimpleNamespace(returncode=0, stdout="Killed application", stderr="")

    service = SparkYarnService(runner=fake_run)
    service.cancel("application_1734000000000_0042")
    assert captured["shell"] is False
    assert captured["cmd"] == [
        "yarn",
        "application",
        "-kill",
        "application_1734000000000_0042",
    ]
