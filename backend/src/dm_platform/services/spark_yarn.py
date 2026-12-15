"""Spark/YARN job submission adapter with strict argument-list construction."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass

_APP_ID_RE = re.compile(r"application_\d+_\d+")
_SAFE_QUEUE_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_MAX_OUTPUT_CHARS = 16_384


@dataclass(frozen=True)
class SubmittedJob:
    application_id: str
    stdout: str = ""
    stderr: str = ""


@dataclass(frozen=True)
class JobStatus:
    application_id: str
    state: str
    detail: str = ""


class SparkYarnService:
    """Submit and monitor Spark jobs on an existing YARN cluster without shell invocation."""

    def __init__(
        self,
        *,
        spark_submit_bin: str = "spark-submit",
        yarn_bin: str = "yarn",
        timeout_seconds: int = 120,
        runner=subprocess.run,
    ) -> None:
        self.spark_submit_bin = spark_submit_bin
        self.yarn_bin = yarn_bin
        self.timeout_seconds = timeout_seconds
        self._runner = runner

    def build_submit_command(
        self,
        application: str,
        args: list[str],
        *,
        queue: str | None = None,
    ) -> list[str]:
        if not application or any(ch in application for ch in ("\x00", "\n", "\r")):
            raise ValueError("invalid Spark application path")
        if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
            raise ValueError("Spark arguments must be a list of strings")

        cmd = [
            self.spark_submit_bin,
            "--master",
            "yarn",
            "--deploy-mode",
            "cluster",
        ]
        if queue is not None:
            if not _SAFE_QUEUE_RE.fullmatch(queue):
                raise ValueError(f"invalid YARN queue name: {queue!r}")
            cmd.extend(["--queue", queue])
        cmd.append(application)
        cmd.extend(args)
        return cmd

    def submit(
        self,
        application: str,
        args: list[str],
        *,
        queue: str | None = None,
    ) -> SubmittedJob:
        cmd = self.build_submit_command(application, args, queue=queue)
        completed = self._runner(
            cmd,
            shell=False,
            capture_output=True,
            text=True,
            timeout=self.timeout_seconds,
            check=False,
            env=os.environ.copy(),
        )
        stdout = (completed.stdout or "")[:_MAX_OUTPUT_CHARS]
        stderr = (completed.stderr or "")[:_MAX_OUTPUT_CHARS]
        if completed.returncode != 0:
            raise RuntimeError(
                f"spark-submit failed with exit code {completed.returncode}: {stderr or stdout}"
            )
        match = _APP_ID_RE.search(stderr) or _APP_ID_RE.search(stdout)
        if not match:
            raise RuntimeError("spark-submit succeeded but no YARN application ID was reported")
        return SubmittedJob(
            application_id=match.group(0),
            stdout=stdout,
            stderr=stderr,
        )

    def status(self, application_id: str) -> JobStatus:
        if not _APP_ID_RE.fullmatch(application_id):
            raise ValueError(f"invalid YARN application id: {application_id!r}")
        completed = self._runner(
            [self.yarn_bin, "application", "-status", application_id],
            shell=False,
            capture_output=True,
            text=True,
            timeout=self.timeout_seconds,
            check=False,
            env=os.environ.copy(),
        )
        output = ((completed.stdout or "") + "\n" + (completed.stderr or ""))[:_MAX_OUTPUT_CHARS]
        if completed.returncode != 0:
            return JobStatus(application_id=application_id, state="unknown", detail=output.strip())
        for state in ("FINISHED", "SUCCEEDED", "FAILED", "KILLED", "RUNNING", "ACCEPTED"):
            if state in output:
                return JobStatus(
                    application_id=application_id,
                    state=state.lower(),
                    detail=output.strip(),
                )
        return JobStatus(application_id=application_id, state="unknown", detail=output.strip())

    def cancel(self, application_id: str) -> None:
        """Terminate a running YARN application via ``yarn application -kill``."""
        if not _APP_ID_RE.fullmatch(application_id):
            raise ValueError(f"invalid YARN application id: {application_id!r}")
        completed = self._runner(
            [self.yarn_bin, "application", "-kill", application_id],
            shell=False,
            capture_output=True,
            text=True,
            timeout=self.timeout_seconds,
            check=False,
            env=os.environ.copy(),
        )
        if completed.returncode != 0:
            err = ((completed.stderr or "") + "\n" + (completed.stdout or ""))[:_MAX_OUTPUT_CHARS]
            raise RuntimeError(
                f"yarn application -kill failed for '{application_id}': {err.strip()}"
            )
