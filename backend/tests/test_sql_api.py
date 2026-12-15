import sqlite3

from dm_platform.config import settings


def _set_secret(monkeypatch) -> None:
    monkeypatch.setattr(settings, "secret_key", "s" * 64)


def _seed_rows(db_path, rows):
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE things (value TEXT)")
    conn.executemany("INSERT INTO things (value) VALUES (?)", [(value,) for value in rows])
    conn.commit()
    conn.close()


def _create_connection(harness, monkeypatch, tmp_path, rows=("a", "b")):
    _set_secret(monkeypatch)
    harness.seed_user("admin", is_admin=True)
    harness.as_user("admin", is_admin=True)
    db_path = tmp_path / "sql.db"
    _seed_rows(db_path, rows)

    response = harness.client.post(
        "/services/dm-platform-api/api/connections",
        json={
            "name": "sqlite",
            "engine": "sqlite",
            "database": str(db_path),
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def _create_project(harness):
    response = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "workbench"}
    )
    assert response.status_code == 201
    return response.json()["id"]


def _execute(harness, project_id, connection_id, statement, params=None):
    return harness.client.post(
        "/services/dm-platform-api/api/sql/execute",
        json={
            "project_id": project_id,
            "connection_id": connection_id,
            "statement": statement,
            "params": params,
        },
    )


def test_execute_select_with_params(harness, monkeypatch, tmp_path) -> None:
    connection_id = _create_connection(harness, monkeypatch, tmp_path)
    project_id = _create_project(harness)

    response = _execute(
        harness,
        project_id,
        connection_id,
        "SELECT value AS value FROM things WHERE value = :wanted",
        {"wanted": "a"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["columns"] == ["value"]
    assert body["rows"] == [["a"]]
    assert body["row_count"] == 1
    assert body["truncated"] is False


def test_execute_rejects_write_statement(harness, monkeypatch, tmp_path) -> None:
    connection_id = _create_connection(harness, monkeypatch, tmp_path)
    project_id = _create_project(harness)

    response = _execute(harness, project_id, connection_id, "DELETE FROM things")

    assert response.status_code == 400


def test_execute_rejects_ddl_statement(harness, monkeypatch, tmp_path) -> None:
    connection_id = _create_connection(harness, monkeypatch, tmp_path)
    project_id = _create_project(harness)

    response = _execute(harness, project_id, connection_id, "DROP TABLE things")

    assert response.status_code == 400


def test_execute_rejects_select_into(harness, monkeypatch, tmp_path) -> None:
    connection_id = _create_connection(harness, monkeypatch, tmp_path)
    project_id = _create_project(harness)

    response = _execute(
        harness,
        project_id,
        connection_id,
        "SELECT value INTO stolen FROM things",
    )

    assert response.status_code == 400


def test_execute_rejects_row_locking_select(harness, monkeypatch, tmp_path) -> None:
    connection_id = _create_connection(harness, monkeypatch, tmp_path)
    project_id = _create_project(harness)

    response = _execute(
        harness,
        project_id,
        connection_id,
        "SELECT value FROM things FOR UPDATE",
    )

    assert response.status_code == 400


def test_execute_rejects_multiple_statements(harness, monkeypatch, tmp_path) -> None:
    connection_id = _create_connection(harness, monkeypatch, tmp_path)
    project_id = _create_project(harness)

    response = _execute(harness, project_id, connection_id, "SELECT 1; SELECT 2")

    assert response.status_code == 400


def test_execute_caps_row_count(harness, monkeypatch, tmp_path) -> None:
    connection_id = _create_connection(
        harness, monkeypatch, tmp_path, rows=("a", "b", "c", "d", "e")
    )
    project_id = _create_project(harness)
    monkeypatch.setattr(settings, "max_sql_rows", 3)

    response = _execute(
        harness,
        project_id,
        connection_id,
        "SELECT value FROM things ORDER BY value",
    )

    assert response.status_code == 200
    body = response.json()
    assert body["row_count"] == 3
    assert body["truncated"] is True
    assert len(body["rows"]) == 3


def test_execute_caps_serialized_response(harness, monkeypatch, tmp_path) -> None:
    connection_id = _create_connection(
        harness, monkeypatch, tmp_path, rows=("x" * 200 for _ in range(50))
    )
    project_id = _create_project(harness)
    monkeypatch.setattr(settings, "max_sql_response_bytes", 2000)

    response = _execute(
        harness,
        project_id,
        connection_id,
        "SELECT value FROM things ORDER BY value",
    )

    assert response.status_code == 200
    body = response.json()
    assert body["truncated"] is True
    assert len(body["rows"]) > 0
    assert len(response.content) <= 2000


def test_execute_requires_edit_access(harness, monkeypatch, tmp_path) -> None:
    connection_id = _create_connection(harness, monkeypatch, tmp_path)
    project_id = _create_project(harness)
    bob_id = harness.seed_user("bob")
    harness.client.put(
        f"/services/dm-platform-api/api/projects/{project_id}/members/{bob_id}",
        json={"access": "view"},
    )

    harness.as_user("bob")
    response = _execute(harness, project_id, connection_id, "SELECT 1")

    assert response.status_code == 403


def test_execute_unknown_connection_returns_404(harness, monkeypatch, tmp_path) -> None:
    _create_connection(harness, monkeypatch, tmp_path)
    project_id = _create_project(harness)

    response = _execute(
        harness,
        project_id,
        "00000000-0000-0000-0000-000000000000",
        "SELECT 1",
    )

    assert response.status_code == 404


def test_read_only_transaction_enforced_per_engine(tmp_path) -> None:
    import pytest
    from sqlalchemy import create_engine, text
    from sqlalchemy.exc import OperationalError

    from dm_platform.services.sql import _enable_read_only_transaction

    # SQLite: PRAGMA query_only = ON prevents any writes even if AST were bypassed.
    db_file = tmp_path / "ro.db"
    eng = create_engine(f"sqlite:///{db_file}")
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE items (id INTEGER PRIMARY KEY)"))
    with eng.connect() as conn:
        trans = conn.begin()
        try:
            _enable_read_only_transaction(conn, "sqlite")
            with pytest.raises(OperationalError, match="readonly"):
                conn.execute(text("INSERT INTO items VALUES (1)"))
        finally:
            trans.rollback()
    eng.dispose()

    # Postgres / GaussDB / MySQL / Oracle issue SET TRANSACTION READ ONLY.
    class _FakeConn:
        def __init__(self) -> None:
            self.executed: list[str] = []

        def execute(self, stmt):
            self.executed.append(str(stmt))

    for engine_name in ("postgres", "gaussdb", "mysql", "oracle"):
        fake_conn = _FakeConn()
        _enable_read_only_transaction(fake_conn, engine_name)
        assert fake_conn.executed == ["SET TRANSACTION READ ONLY"]
