"""PostgreSQL / GaussDB(DWS) relational connector adapter."""

from __future__ import annotations

from dm_platform.services.connectors.base import DatasetReference


class PostgresConnector:
    kind = "postgres"

    def describe(
        self,
        connection_id: str,
        table: str,
        user_id: str,
        *,
        project_id: str | None = None,
        schema_preview: list[dict[str, str]] | None = None,
    ) -> DatasetReference:
        return DatasetReference(
            uri=f"postgres://{connection_id}/{table}",
            format="sql-table",
            schema_preview=list(schema_preview or []),
            project_id=project_id,
            owner_id=user_id,
        )
