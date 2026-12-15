"""Administrator-managed connection routes."""

from fastapi import APIRouter

from dm_platform.api.deps import DbSession, HubIdentityDep
from dm_platform.schemas.connections import (
    ConnectionCreate,
    ConnectionSummary,
    ConnectionUpdate,
)
from dm_platform.services.connections import ConnectionService
from dm_platform.services.users import resolve_user

router = APIRouter()


@router.get("", response_model=list[ConnectionSummary])
def list_connections(db: DbSession, identity: HubIdentityDep) -> list[ConnectionSummary]:
    resolve_user(db, identity.username, identity.is_admin)
    return ConnectionService(db).list_connections()


@router.get("/{connection_id}", response_model=ConnectionSummary)
def get_connection(
    connection_id: str, db: DbSession, identity: HubIdentityDep
) -> ConnectionSummary:
    resolve_user(db, identity.username, identity.is_admin)
    return ConnectionService(db).get(connection_id)


@router.post("", response_model=ConnectionSummary, status_code=201)
def create_connection(
    payload: ConnectionCreate, db: DbSession, identity: HubIdentityDep
) -> ConnectionSummary:
    user = resolve_user(db, identity.username, identity.is_admin)
    return ConnectionService(db).create(user.id, payload)


@router.patch("/{connection_id}", response_model=ConnectionSummary)
def update_connection(
    connection_id: str,
    payload: ConnectionUpdate,
    db: DbSession,
    identity: HubIdentityDep,
) -> ConnectionSummary:
    user = resolve_user(db, identity.username, identity.is_admin)
    return ConnectionService(db).update(connection_id, user.id, payload)
