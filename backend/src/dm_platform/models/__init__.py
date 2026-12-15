"""Persisted models; importing this package registers every table."""

from dm_platform.models.connection import Connection
from dm_platform.models.dataset import Dataset
from dm_platform.models.job import Job, ScheduledJob
from dm_platform.models.package import AlgorithmPackage
from dm_platform.models.project import Project
from dm_platform.models.project_member import ProjectMember
from dm_platform.models.user import User
from dm_platform.models.workflow import Workflow, WorkflowRun

__all__ = [
    "AlgorithmPackage",
    "Connection",
    "Dataset",
    "Job",
    "Project",
    "ProjectMember",
    "ScheduledJob",
    "User",
    "Workflow",
    "WorkflowRun",
]
