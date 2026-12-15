"""Shared FastAPI dependencies."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from dm_platform.db import get_db
from dm_platform.services.identity import HubIdentity, get_current_identity

DbSession = Annotated[Session, Depends(get_db)]
HubIdentityDep = Annotated[HubIdentity, Depends(get_current_identity)]
