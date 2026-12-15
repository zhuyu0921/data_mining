import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import URL

import dm_platform.main as health_module
from dm_platform.main import app


def _clear_optional_dependencies(monkeypatch) -> None:
    monkeypatch.setattr(health_module.settings, "database_url", None)
    monkeypatch.setattr(health_module.settings, "database_host", None)
    monkeypatch.setattr(health_module.settings, "database_port", None)
    monkeypatch.setattr(health_module.settings, "database_name", None)
    monkeypatch.setattr(health_module.settings, "database_user", None)
    monkeypatch.setattr(health_module.settings, "database_password", None)
    monkeypatch.setattr(health_module.settings, "s3_endpoint", None)
    monkeypatch.setattr(health_module.settings, "s3_bucket", None)
    monkeypatch.setattr(health_module.settings, "s3_access_key", None)
    monkeypatch.setattr(health_module.settings, "s3_secret_key", None)
    monkeypatch.setattr(health_module.settings, "hub_internal_url", None)


def test_liveness_returns_ok() -> None:
    response = TestClient(app).get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_liveness_works_behind_jupyterhub_service_prefix() -> None:
    response = TestClient(app).get("/services/dm-platform-api/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_is_ready_when_storage_writable_and_optional_deps_unset(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr(health_module.settings, "storage_root", str(tmp_path))
    _clear_optional_dependencies(monkeypatch)

    response = TestClient(app).get("/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert set(body["checks"]) == {"storage"}
    assert body["checks"]["storage"]["status"] == "up"


def test_readiness_reports_missing_storage(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(health_module.settings, "storage_root", str(tmp_path / "missing"))
    _clear_optional_dependencies(monkeypatch)

    response = TestClient(app).get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["storage"]["status"] == "down"


def test_readiness_reports_storage_that_is_not_a_directory(monkeypatch, tmp_path) -> None:
    file_path = tmp_path / "not-a-directory"
    file_path.write_text("placeholder")
    monkeypatch.setattr(health_module.settings, "storage_root", str(file_path))
    _clear_optional_dependencies(monkeypatch)

    response = TestClient(app).get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["checks"]["storage"]["status"] == "down"


def test_readiness_reports_unwritable_storage(monkeypatch, tmp_path) -> None:
    if os.geteuid() == 0:
        pytest.skip("root ignores write-permission bits")
    root = tmp_path / "read-only"
    root.mkdir()
    root.chmod(0o555)
    monkeypatch.setattr(health_module.settings, "storage_root", str(root))
    _clear_optional_dependencies(monkeypatch)

    response = TestClient(app).get("/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"]["storage"]["status"] == "down"


def test_readiness_reports_storage_when_probe_write_fails(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(health_module.settings, "storage_root", str(tmp_path))
    _clear_optional_dependencies(monkeypatch)
    monkeypatch.setattr(health_module, "_probe_storage", lambda: "storage root is not writable")

    response = TestClient(app).get("/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"]["storage"]["status"] == "down"


def test_readiness_omits_hub_when_unset(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(health_module.settings, "storage_root", str(tmp_path))
    _clear_optional_dependencies(monkeypatch)

    response = TestClient(app).get("/health/ready")

    assert "hub" not in response.json()["checks"]


def test_readiness_omits_optional_s3_when_unset(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(health_module.settings, "storage_root", str(tmp_path))
    _clear_optional_dependencies(monkeypatch)

    response = TestClient(app).get("/health/ready")

    assert "object_storage" not in response.json()["checks"]


def test_readiness_reports_failing_dependency_without_leaking_details(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setattr(health_module.settings, "storage_root", str(tmp_path))
    monkeypatch.setattr(
        health_module.settings, "database_url", "postgresql://user:secret@example/db"
    )
    monkeypatch.setattr(health_module.settings, "s3_endpoint", None)
    monkeypatch.setattr(health_module.settings, "s3_bucket", None)
    monkeypatch.setattr(health_module.settings, "hub_internal_url", None)
    monkeypatch.setattr(health_module, "_probe_database", lambda: "database is not reachable")

    response = TestClient(app).get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"]["status"] == "down"
    assert "secret" not in str(body)
    assert "postgresql://" not in str(body)


def test_readiness_handles_malformed_database_url(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(health_module.settings, "storage_root", str(tmp_path))
    monkeypatch.setattr(health_module.settings, "database_url", "not-a-database-url")
    monkeypatch.setattr(health_module.settings, "s3_endpoint", None)
    monkeypatch.setattr(health_module.settings, "s3_bucket", None)
    monkeypatch.setattr(health_module.settings, "hub_internal_url", None)

    response = TestClient(app).get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"]["status"] == "down"


def test_sqlalchemy_url_builds_from_components_and_preserves_password(monkeypatch) -> None:
    _clear_optional_dependencies(monkeypatch)
    monkeypatch.setattr(health_module.settings, "database_host", "postgres")
    monkeypatch.setattr(health_module.settings, "database_port", "5432")
    monkeypatch.setattr(health_module.settings, "database_name", "dm")
    monkeypatch.setattr(health_module.settings, "database_user", "dm")
    monkeypatch.setattr(health_module.settings, "database_password", "p@ss:w/rd#100%")

    url = health_module.settings.sqlalchemy_url

    assert isinstance(url, URL)
    assert url.password == "p@ss:w/rd#100%"
    assert url.drivername == "postgresql+psycopg"
    assert url.host == "postgres"
    assert url.port == 5432
    assert url.database == "dm"
    assert "p%40ss%3Aw%2Frd%23100%25" in url.render_as_string(hide_password=False)


def test_sqlalchemy_url_prefers_explicit_override(monkeypatch) -> None:
    _clear_optional_dependencies(monkeypatch)
    monkeypatch.setattr(
        health_module.settings, "database_url", "postgresql+psycopg://u:p%40ss@host/db"
    )
    monkeypatch.setattr(health_module.settings, "database_host", "postgres")
    monkeypatch.setattr(health_module.settings, "database_user", "dm")

    assert health_module.settings.sqlalchemy_url == "postgresql+psycopg://u:p%40ss@host/db"


def test_readiness_checks_database_when_components_configured(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(health_module.settings, "storage_root", str(tmp_path))
    _clear_optional_dependencies(monkeypatch)
    monkeypatch.setattr(health_module.settings, "database_host", "postgres")
    monkeypatch.setattr(health_module.settings, "database_name", "dm")
    monkeypatch.setattr(health_module.settings, "database_user", "dm")
    monkeypatch.setattr(health_module.settings, "database_password", "p@ss")
    monkeypatch.setattr(health_module, "_probe_database", lambda: None)

    response = TestClient(app).get("/health/ready")

    assert response.status_code == 200
    assert response.json()["checks"]["database"]["status"] == "up"


def test_readiness_reports_hub_failure_without_leaking_details(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(health_module.settings, "storage_root", str(tmp_path))
    _clear_optional_dependencies(monkeypatch)
    monkeypatch.setattr(health_module.settings, "hub_internal_url", "http://user:secret@hub:8000")
    monkeypatch.setattr(health_module, "_probe_hub", lambda: "hub is not reachable")

    response = TestClient(app).get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["checks"]["hub"]["status"] == "down"
    assert "secret" not in str(body)
    assert "http://user" not in str(body)


def test_readiness_reports_s3_failure_without_leaking_details(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(health_module.settings, "storage_root", str(tmp_path))
    _clear_optional_dependencies(monkeypatch)
    monkeypatch.setattr(health_module.settings, "s3_endpoint", "http://s3:9000")
    monkeypatch.setattr(health_module.settings, "s3_bucket", "dm-platform")
    monkeypatch.setattr(health_module.settings, "s3_access_key", "access-key")
    monkeypatch.setattr(health_module.settings, "s3_secret_key", "secret-key")
    monkeypatch.setattr(health_module, "_probe_s3", lambda: "object storage is not reachable")

    response = TestClient(app).get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["checks"]["object_storage"]["status"] == "down"
    assert "access-key" not in str(body)
    assert "secret-key" not in str(body)
    assert "http://s3" not in str(body)


def test_s3_probe_uses_configured_credentials_and_checks_bucket(monkeypatch) -> None:
    captured: dict[str, str] = {}

    class FakeClient:
        def head_bucket(self, Bucket: str) -> dict:
            captured["Bucket"] = Bucket
            return {}

    def fake_client(service_name: str, **kwargs: str) -> FakeClient:
        captured["service_name"] = service_name
        captured.update(kwargs)
        return FakeClient()

    monkeypatch.setattr(
        health_module, "boto3", type("FakeBoto3", (), {"client": staticmethod(fake_client)})
    )
    monkeypatch.setattr(health_module.settings, "s3_endpoint", "http://s3:9000")
    monkeypatch.setattr(health_module.settings, "s3_bucket", "dm-platform")
    monkeypatch.setattr(health_module.settings, "s3_access_key", "access-key")
    monkeypatch.setattr(health_module.settings, "s3_secret_key", "secret-key")

    assert health_module._probe_s3() is None
    assert captured["endpoint_url"] == "http://s3:9000"
    assert captured["aws_access_key_id"] == "access-key"
    assert captured["aws_secret_access_key"] == "secret-key"
    assert captured["Bucket"] == "dm-platform"


def test_readiness_reports_incomplete_database_configuration(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(health_module.settings, "storage_root", str(tmp_path))
    _clear_optional_dependencies(monkeypatch)
    monkeypatch.setattr(health_module.settings, "database_host", "postgres")

    response = TestClient(app).get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"]["status"] == "down"


def test_readiness_reports_invalid_database_port(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(health_module.settings, "storage_root", str(tmp_path))
    _clear_optional_dependencies(monkeypatch)
    monkeypatch.setattr(health_module.settings, "database_host", "postgres")
    monkeypatch.setattr(health_module.settings, "database_name", "dm")
    monkeypatch.setattr(health_module.settings, "database_user", "dm")
    monkeypatch.setattr(health_module.settings, "database_password", "p@ss")
    monkeypatch.setattr(health_module.settings, "database_port", "not-a-port")

    response = TestClient(app).get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["checks"]["database"]["status"] == "down"
    assert "not-a-port" not in str(body)


def test_readiness_reports_incomplete_s3_configuration(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(health_module.settings, "storage_root", str(tmp_path))
    _clear_optional_dependencies(monkeypatch)
    monkeypatch.setattr(health_module.settings, "s3_endpoint", "http://s3:9000")
    monkeypatch.setattr(health_module.settings, "s3_bucket", "dm-platform")

    response = TestClient(app).get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["checks"]["object_storage"]["status"] == "down"
    assert "http://s3" not in str(body)


def test_sqlalchemy_url_rejects_incomplete_components(monkeypatch) -> None:
    _clear_optional_dependencies(monkeypatch)
    monkeypatch.setattr(health_module.settings, "database_host", "postgres")

    assert health_module.settings.sqlalchemy_url is None


def test_hub_probe_uses_internal_api_without_public_redirect(monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace

    requested = []

    def urlopen(url, timeout):
        requested.append(url)
        assert timeout == 5
        return nullcontext(SimpleNamespace(status=200))

    monkeypatch.setattr(health_module.settings, "hub_internal_url", "http://hub:8081/")
    monkeypatch.setattr(health_module.urllib.request, "urlopen", urlopen)
    assert health_module._probe_hub() is None
    assert requested == ["http://hub:8081/hub/api"]
