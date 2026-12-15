"""algorithm_packages

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-13
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "algorithm_packages",
        sa.Column("id", sa.Uuid(as_uuid=False), nullable=False),
        sa.Column("package_id", sa.String(length=128), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("entry_point", sa.String(length=255), nullable=False),
        sa.Column("wheel_sha256", sa.String(length=64), nullable=False),
        sa.Column("wheel_storage_key", sa.String(length=1000), nullable=False),
        sa.Column("manifest_json", sa.JSON(), nullable=False),
        sa.Column("published_by", sa.Uuid(as_uuid=False), nullable=False),
        sa.Column(
            "published_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["published_by"], ["users.id"], name="fk_algorithm_packages_published_by_users"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "package_id", "version", name="uq_algorithm_packages_id_version"
        ),
    )
    op.create_index(
        "ix_algorithm_packages_package_id", "algorithm_packages", ["package_id"]
    )


def downgrade() -> None:
    op.drop_table("algorithm_packages")
