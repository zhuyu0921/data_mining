from dm_platform.config import settings


def _set_secret(monkeypatch) -> None:
    monkeypatch.setattr(settings, "secret_key", "s" * 64)


def _create_as_admin(harness, monkeypatch, name="warehouse"):
    _set_secret(monkeypatch)
    harness.seed_user("admin", is_admin=True)
    harness.as_user("admin", is_admin=True)
    response = harness.client.post(
        "/services/dm-platform-api/api/connections",
        json={
            "name": name,
            "engine": "sqlite",
            "database": "/tmp/warehouse.db",
            "username": "dw",
            "password": "p@ss",
        },
    )
    assert response.status_code == 201
    return response.json()


def test_admin_can_create_connection_without_leaking_password(harness, monkeypatch) -> None:
    body = _create_as_admin(harness, monkeypatch)

    assert body["id"]
    assert body["name"] == "warehouse"
    assert body["engine"] == "sqlite"
    assert "password" not in body
    assert "password_encrypted" not in body


def test_non_admin_cannot_create_connection(harness, monkeypatch) -> None:
    _set_secret(monkeypatch)
    harness.seed_user("alice")
    harness.as_user("alice")

    response = harness.client.post(
        "/services/dm-platform-api/api/connections",
        json={"name": "warehouse", "engine": "sqlite", "database": "/tmp/w.db"},
    )

    assert response.status_code == 403


def test_list_connections_never_contains_password(harness, monkeypatch) -> None:
    _create_as_admin(harness, monkeypatch, name="first")
    _create_as_admin(harness, monkeypatch, name="second")

    listed = harness.client.get("/services/dm-platform-api/api/connections")

    assert listed.status_code == 200
    for item in listed.json():
        assert "password" not in item
        assert "password_encrypted" not in item


def test_admin_can_update_connection_without_leaking_password(
    harness, monkeypatch
) -> None:
    created = _create_as_admin(harness, monkeypatch)

    updated = harness.client.patch(
        f"/services/dm-platform-api/api/connections/{created['id']}",
        json={"name": "renamed", "password": "new-p@ss"},
    )

    assert updated.status_code == 200
    body = updated.json()
    assert body["name"] == "renamed"
    assert "password" not in body
    assert "password_encrypted" not in body


def test_admin_can_clear_connection_password(harness, monkeypatch) -> None:
    from sqlalchemy import select

    from dm_platform.models.connection import Connection

    created = _create_as_admin(harness, monkeypatch)

    updated = harness.client.patch(
        f"/services/dm-platform-api/api/connections/{created['id']}",
        json={"password": None},
    )

    assert updated.status_code == 200
    db = harness.session_factory()
    try:
        connection = db.scalar(
            select(Connection).where(Connection.id == created["id"])
        )
        assert connection is not None
        assert connection.password_encrypted is None
    finally:
        db.close()


def test_non_admin_cannot_update_connection(harness, monkeypatch) -> None:
    created = _create_as_admin(harness, monkeypatch)
    harness.seed_user("alice")
    harness.as_user("alice")

    updated = harness.client.patch(
        f"/services/dm-platform-api/api/connections/{created['id']}",
        json={"name": "stolen"},
    )

    assert updated.status_code == 403


def test_connection_detail_redacts_password(harness, monkeypatch) -> None:
    created = _create_as_admin(harness, monkeypatch)

    detail = harness.client.get(
        f"/services/dm-platform-api/api/connections/{created['id']}"
    )

    assert detail.status_code == 200
    assert "password" not in detail.json()
    assert "password_encrypted" not in detail.json()
