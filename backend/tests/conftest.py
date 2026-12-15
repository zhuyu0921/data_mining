from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from dm_platform import models  # noqa: F401 - register tables on Base.metadata
from dm_platform.db import Base, get_db
from dm_platform.main import app
from dm_platform.services.identity import HubIdentity, get_current_identity


@dataclass
class ApiHarness:
    client: TestClient
    session_factory: sessionmaker

    def as_user(self, username: str, is_admin: bool = False) -> "ApiHarness":
        def override_identity() -> HubIdentity:
            return HubIdentity(
                username=username,
                is_admin=is_admin,
                scopes=("access:services",),
            )

        app.dependency_overrides[get_current_identity] = override_identity
        return self

    def seed_user(self, username: str, is_admin: bool = False):
        from sqlalchemy import select

        from dm_platform.models.user import User

        db = self.session_factory()
        try:
            user = db.scalar(select(User).where(User.hub_username == username))
            if user is None:
                user = User(hub_username=username, is_admin=is_admin)
                db.add(user)
                db.commit()
                db.refresh(user)
            elif user.is_admin != is_admin:
                user.is_admin = is_admin
                db.commit()
                db.refresh(user)
            return user.id
        finally:
            db.close()


@pytest.fixture()
def harness() -> ApiHarness:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield ApiHarness(client=client, session_factory=session_factory)
    app.dependency_overrides.clear()
