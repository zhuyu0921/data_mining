"""Current authenticated identity for the independent workbench."""

from fastapi import APIRouter
from pydantic import BaseModel

from dm_platform.api.deps import DbSession, HubIdentityDep
from dm_platform.services.users import resolve_user

router = APIRouter()


class SessionOut(BaseModel):
    id: str
    username: str
    is_admin: bool
    notebook_url: str = "/hub/user-redirect/lab"


@router.get("/api/session", response_model=SessionOut)
def current_session(db: DbSession, identity: HubIdentityDep) -> SessionOut:
    user = resolve_user(db, identity.username, identity.is_admin)
    return SessionOut(id=user.id, username=user.hub_username, is_admin=identity.is_admin)
