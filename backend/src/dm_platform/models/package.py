"""Persisted administrator-published algorithm packages."""

import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from dm_platform.db import Base


class AlgorithmPackage(Base):
    __tablename__ = "algorithm_packages"
    __table_args__ = (
        UniqueConstraint("package_id", "version", name="uq_algorithm_packages_id_version"),
    )

    id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    package_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    entry_point: Mapped[str] = mapped_column(String(255), nullable=False)
    wheel_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    wheel_storage_key: Mapped[str] = mapped_column(String(1000), nullable=False)
    manifest_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    published_by: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("users.id"), nullable=False
    )
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
