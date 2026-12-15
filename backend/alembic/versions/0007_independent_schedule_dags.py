"""Give existing schedules independent stable DAG identifiers.

Revision ID: 0007
Revises: 0006
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    # Portable for PostgreSQL UUID and SQLite's CHAR UUID representation.
    op.execute(
        "UPDATE scheduled_jobs SET airflow_dag_id = "
        "'platform_workflow_' || replace(CAST(id AS VARCHAR(36)), '-', '')"
    )


def downgrade():
    op.execute(
        "UPDATE scheduled_jobs SET airflow_dag_id = "
        "'platform_workflow_' || substr(CAST(workflow_id AS VARCHAR(36)), 1, 8)"
    )
