import pytest
from fastapi import HTTPException
from starlette.requests import Request

from dm_platform.services.identity import (
    DEFAULT_REQUIRED_SCOPES,
    HubIdentity,
    HubIdentityService,
    _required_scopes_from_env,
    extract_bearer_token,
)


class FakeVerifier:
    def __init__(self, tokens: dict[str, dict]):
        self.tokens = tokens

    def user_for_token(self, token: str):
        return self.tokens.get(token)


def _request(headers: dict[str, str] | None = None) -> Request:
    raw = []
    for key, value in (headers or {}).items():
        raw.append((key.lower().encode(), value.encode()))
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/projects",
        "raw_path": b"/api/projects",
        "query_string": b"",
        "headers": raw,
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
        "scheme": "http",
        "root_path": "",
    }
    return Request(scope)


def test_extract_bearer_token() -> None:
    assert extract_bearer_token("Bearer abc") == "abc"
    assert extract_bearer_token("bearer abc") == "abc"
    assert extract_bearer_token("Bearer    abc") == "abc"
    assert extract_bearer_token("Basic abc") is None
    assert extract_bearer_token(None) is None
    assert extract_bearer_token("") is None


def test_extract_bearer_token_rejects_malformed() -> None:
    assert extract_bearer_token("Bearer") is None
    assert extract_bearer_token("Bearer    ") is None
    assert extract_bearer_token("Bearer abc def") is None
    assert extract_bearer_token("Bearer abc\tdef") is None
    assert extract_bearer_token("Bearer bad@token") is None


def test_default_required_scopes_are_least_privilege() -> None:
    assert DEFAULT_REQUIRED_SCOPES == (
        "access:services!service=dm-platform-api",
        "read:users:name",
    )


def test_authenticate_valid_token_maps_user() -> None:
    service = HubIdentityService(
        FakeVerifier(
            {"tok": {"name": "alice", "admin": True, "scopes": list(DEFAULT_REQUIRED_SCOPES)}}
        )
    )
    identity = service.authenticate(_request({"Authorization": "Bearer tok"}))
    assert identity == HubIdentity(
        username="alice",
        is_admin=True,
        scopes=DEFAULT_REQUIRED_SCOPES,
    )


def test_authenticate_insufficient_scope_is_401() -> None:
    service = HubIdentityService(
        FakeVerifier(
            {
                "tok": {
                    "name": "alice",
                    "admin": False,
                    "scopes": ["access:services!service=dm-platform-api"],
                }
            }
        )
    )
    with pytest.raises(HTTPException) as exc_info:
        service.authenticate(_request({"Authorization": "Bearer tok"}))
    assert exc_info.value.status_code == 401


def test_authenticate_requires_every_configured_scope() -> None:
    service = HubIdentityService(
        FakeVerifier({"tok": {"name": "alice", "scopes": ["scope:read"]}}),
        ("scope:read", "scope:write"),
    )
    with pytest.raises(HTTPException) as exc_info:
        service.authenticate(_request({"Authorization": "Bearer tok"}))
    assert exc_info.value.status_code == 401


def test_empty_required_scope_configuration_fails_closed(monkeypatch) -> None:
    monkeypatch.setenv("HUB_REQUIRED_SCOPES", " , ")
    with pytest.raises(HTTPException) as exc_info:
        _required_scopes_from_env()
    assert exc_info.value.status_code == 401


def test_one_scope_override_cannot_weaken_authentication(monkeypatch) -> None:
    monkeypatch.setenv("HUB_REQUIRED_SCOPES", "access:services!service=dm-platform-api")
    with pytest.raises(HTTPException) as exc_info:
        _required_scopes_from_env()
    assert exc_info.value.status_code == 401


def test_empty_service_scope_set_fails_closed() -> None:
    service = HubIdentityService(FakeVerifier({"tok": {"name": "alice", "scopes": []}}), ())
    with pytest.raises(HTTPException) as exc_info:
        service.authenticate(_request({"Authorization": "Bearer tok"}))
    assert exc_info.value.status_code == 401


def test_authenticate_missing_header_is_401() -> None:
    service = HubIdentityService(FakeVerifier({}))
    with pytest.raises(HTTPException) as exc_info:
        service.authenticate(_request())
    assert exc_info.value.status_code == 401


def test_authenticate_invalid_token_is_401() -> None:
    service = HubIdentityService(FakeVerifier({"tok": {"name": "alice"}}))
    with pytest.raises(HTTPException) as exc_info:
        service.authenticate(_request({"Authorization": "Bearer wrong"}))
    assert exc_info.value.status_code == 401


def test_authenticate_ignores_x_forwarded_user() -> None:
    service = HubIdentityService(FakeVerifier({}))
    with pytest.raises(HTTPException) as exc_info:
        service.authenticate(_request({"X-Forwarded-User": "alice"}))
    assert exc_info.value.status_code == 401
