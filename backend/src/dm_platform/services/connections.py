"""Administrator-managed connection registry and encrypted credentials."""

from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from dm_platform.models.connection import Connection
from dm_platform.models.user import User
from dm_platform.schemas.connections import ConnectionCreate, ConnectionUpdate
from dm_platform.services.secrets import build_secret_cipher


@dataclass(frozen=True)
class DecryptedConnectionConfig:
    """Connection config returned only to internal connector code."""

    id: str
    name: str
    engine: str
    host: str | None
    port: int | None
    database: str
    username: str | None
    password: str | None
    options: dict


class ConnectionService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _require_admin(self, actor_id: str) -> User:
        actor = self.db.get(User, actor_id)
        if actor is None or not actor.is_admin:
            raise HTTPException(status_code=403, detail="administrator access required")
        return actor

    def _encrypt_password(self, password: str | None) -> str | None:
        if not password:
            return None
        return build_secret_cipher().encrypt(password)

    def list_connections(self) -> list[Connection]:
        return list(
            self.db.scalars(select(Connection).order_by(Connection.name, Connection.id))
        )

    def get(self, connection_id: str) -> Connection:
        connection = self.db.get(Connection, connection_id)
        if connection is None:
            raise HTTPException(status_code=404, detail="connection not found")
        return connection

    def create(self, actor_id: str, payload: ConnectionCreate) -> Connection:
        self._require_admin(actor_id)
        connection = Connection(
            name=payload.name,
            engine=payload.engine,
            host=payload.host,
            port=payload.port,
            database=payload.database,
            username=payload.username,
            password_encrypted=self._encrypt_password(payload.password),
            options=payload.options,
            created_by=actor_id,
        )
        self.db.add(connection)
        self.db.commit()
        self.db.refresh(connection)
        return connection

    def update(
        self, connection_id: str, actor_id: str, payload: ConnectionUpdate
    ) -> Connection:
        self._require_admin(actor_id)
        connection = self.get(connection_id)
        updates = payload.model_dump(exclude_unset=True)
        password_supplied = "password" in updates
        password = updates.pop("password", None)
        if password_supplied:
            connection.password_encrypted = self._encrypt_password(password)
        for field, value in updates.items():
            setattr(connection, field, value)
        self.db.commit()
        self.db.refresh(connection)
        return connection

    def get_for_user(
        self, connection_id: str, user_id: str
    ) -> DecryptedConnectionConfig:
        connection = self.get(connection_id)
        password = None
        if connection.password_encrypted:
            password = build_secret_cipher().decrypt(connection.password_encrypted)
        return DecryptedConnectionConfig(
            id=connection.id,
            name=connection.name,
            engine=connection.engine,
            host=connection.host,
            port=connection.port,
            database=connection.database,
            username=connection.username,
            password=password,
            options=connection.options or {},
        )
