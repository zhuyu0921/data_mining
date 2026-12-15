"""Aggregate API router."""

from fastapi import APIRouter

from dm_platform.api import (
    connections,
    datasets,
    jobs,
    packages,
    projects,
    sql,
    workbench,
    workflows,
)

api_router = APIRouter(prefix="/api")
api_router.include_router(projects.router, prefix="/projects", tags=["projects"])
api_router.include_router(connections.router, prefix="/connections", tags=["connections"])
api_router.include_router(sql.router, prefix="/sql", tags=["sql"])
api_router.include_router(datasets.router, tags=["datasets"])
api_router.include_router(workflows.router, tags=["workflows"])
api_router.include_router(jobs.router, tags=["jobs"])
api_router.include_router(packages.router, tags=["packages"])
api_router.include_router(workbench.router, tags=["workbench"])
