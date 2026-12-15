"""Read-only, bounded SQL execution over administrator-managed connections."""

import json
import uuid
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool
from sqlglot import exp, parse

from dm_platform.config import settings
from dm_platform.services.connections import (
    ConnectionService,
    DecryptedConnectionConfig,
)

_SQLGLOT_DIALECTS = {
    "sqlite": "sqlite",
    "mysql": "mysql",
    "oracle": "oracle",
    "postgres": "postgres",
    "gaussdb": "postgres",
}

_DATA_MODIFYING_EXPRESSIONS = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Merge,
    exp.Create,
    exp.Drop,
    exp.Alter,
    exp.TruncateTable,
    exp.Command,
    exp.Copy,
    exp.Into,
    exp.Lock,
    exp.Set,
    exp.Use,
    exp.Grant,
    exp.Revoke,
    exp.Commit,
    exp.Rollback,
    exp.Transaction,
    exp.Attach,
    exp.Detach,
    exp.Pragma,
    exp.Cache,
    exp.Uncache,
    exp.LoadData,
    exp.Export,
    exp.Install,
    exp.Kill,
    exp.Execute,
)


@dataclass(frozen=True)
class SqlResult:
    columns: list[str]
    rows: list[list[object]]
    row_count: int
    truncated: bool


def _jsonable(value: object) -> object:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", "replace")
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return str(value)


def _json_default(value: object) -> object:
    return _jsonable(value)


def _validate_read_only_statement(statement: str, engine: str) -> None:
    dialect = _SQLGLOT_DIALECTS.get(engine)
    if dialect is None:
        raise HTTPException(status_code=400, detail="unsupported connection engine")
    try:
        expressions = parse(statement, read=dialect)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="unsupported SQL") from exc
    if len(expressions) != 1:
        raise HTTPException(status_code=400, detail="only one SQL statement is allowed")
    root = expressions[0]
    if not isinstance(root, exp.Select):
        raise HTTPException(status_code=400, detail="only read-only SELECT statements are allowed")
    with_ = root.args.get("with_")
    if with_ is not None:
        for cte in with_.expressions:
            if not isinstance(cte.this, exp.Select):
                raise HTTPException(
                    status_code=400, detail="data-modifying CTEs are not allowed"
                )
    if any(isinstance(node, _DATA_MODIFYING_EXPRESSIONS) for node in root.walk()):
        raise HTTPException(
            status_code=400,
            detail="read-only statements cannot include data-modifying or locking operations",
        )


def _build_engine_url(config: DecryptedConnectionConfig) -> URL:
    options = dict(config.options or {})
    if config.engine == "sqlite":
        return URL.create("sqlite", database=config.database)
    if config.engine == "mysql":
        return URL.create(
            "mysql+pymysql",
            username=config.username,
            password=config.password,
            host=config.host,
            port=config.port,
            database=config.database,
            query=options,
        )
    if config.engine in {"postgres", "gaussdb"}:
        return URL.create(
            "postgresql+psycopg",
            username=config.username,
            password=config.password,
            host=config.host,
            port=config.port,
            database=config.database,
            query=options,
        )
    if config.engine == "oracle":
        return URL.create(
            "oracle+oracledb",
            username=config.username,
            password=config.password,
            host=config.host,
            port=config.port,
            query={**options, "service_name": config.database},
        )
    raise HTTPException(status_code=400, detail="unsupported connection engine")


def _enable_read_only_transaction(conn, engine: str) -> None:
    """Enforce read-only mode at the database session/transaction layer."""
    if engine == "sqlite":
        conn.execute(text("PRAGMA query_only = ON"))
    elif engine in {"postgres", "gaussdb", "mysql", "oracle"}:
        conn.execute(text("SET TRANSACTION READ ONLY"))
    else:
        raise HTTPException(status_code=400, detail="unsupported connection engine")


class SqlService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def execute(
        self,
        connection_id: str,
        user_id: str,
        statement: str,
        params: dict[str, object] | None = None,
    ) -> SqlResult:
        config = ConnectionService(self.db).get_for_user(connection_id, user_id)
        _validate_read_only_statement(statement, config.engine)
        engine = create_engine(_build_engine_url(config), poolclass=NullPool)
        try:
            with engine.connect() as conn:
                trans = conn.begin()
                try:
                    _enable_read_only_transaction(conn, config.engine)
                    result = conn.execute(text(statement), params or {})
                    columns = list(result.keys())
                    max_rows = settings.max_sql_rows
                    max_bytes = settings.max_sql_response_bytes
                    base_size = len(
                        json.dumps(
                            {
                                "columns": columns,
                                "rows": [],
                                "row_count": max_rows,
                                "truncated": False,
                            },
                            default=_json_default,
                            separators=(",", ":"),
                        )
                    )

                    rows: list[list[object]] = []
                    rows_content_size = 0
                    row_count = 0
                    truncated = False
                    while True:
                        row = result.fetchone()
                        if row is None:
                            break
                        if row_count >= max_rows:
                            truncated = True
                            break
                        row_value = [_jsonable(value) for value in row]
                        row_json = json.dumps(
                            row_value, default=_json_default, separators=(",", ":")
                        )
                        addition = len(row_json) + (1 if row_count > 0 else 0)
                        if base_size + rows_content_size + addition > max_bytes:
                            truncated = True
                            break
                        rows.append(row_value)
                        rows_content_size += addition
                        row_count += 1

                    return SqlResult(
                        columns=columns,
                        rows=rows,
                        row_count=row_count,
                        truncated=truncated,
                    )
                finally:
                    trans.rollback()
        finally:
            engine.dispose()
