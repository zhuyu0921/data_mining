"""Browser OAuth flow tests for the private platform API."""

from __future__ import annotations

import runpy
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, quote, urlparse

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from dm_platform.api import auth
from dm_platform.main import app
from dm_platform.services.identity import (
    DEFAULT_REQUIRED_SCOPES,
    HubIdentity,
    HubIdentityService,
)


def _client_with_cookie(cookie: str | None = None) -> TestClient:
    client = TestClient(app, base_url="https://testserver")
    if cookie:
        client.cookies.set("dm-platform-oauth", cookie)
    return client


def _build_request(
    *, method: str, headers: dict[str, str], cookies: dict[str, str] | None = None
) -> Request:
    raw = [(key.lower().encode(), value.encode()) for key, value in headers.items()]
    scope = {
        "type": "http",
        "method": method,
        "path": "/services/dm-platform-api/api/projects",
        "raw_path": b"/services/dm-platform-api/api/projects",
        "query_string": b"",
        "headers": raw,
        "client": ("testclient", 50000),
        "server": ("testserver", 80),
        "scheme": "http",
        "root_path": "",
    }
    request = Request(scope)
    if cookies:
        for name, value in cookies.items():
            request.cookies[name] = value
    return request


class FakeOAuth:
    def __init__(
        self,
        code_token: dict[str, str] | None = None,
        *,
        user_scopes: tuple[str, ...] = DEFAULT_REQUIRED_SCOPES,
    ) -> None:
        self.code_token = code_token or {}
        self.user_scopes = user_scopes
        self.authorize_url = "https://hub.example/hub/api/oauth2/authorize"

    def token_for_code(self, code: str) -> str | None:
        return self.code_token.get(code)

    def user_for_token(self, token: str) -> dict | None:
        return {
            "name": "alice",
            "admin": False,
            "scopes": list(self.user_scopes),
        }

    def check_scopes(self, required_scopes, user):
        return set(required_scopes) & set(user["scopes"])

    def login_url_for(self, state: str) -> str:
        from urllib.parse import urlencode

        params = urlencode(
            {
                "client_id": "service-dm-platform-api",
                "redirect_uri": "https://hub.example/services/dm-platform-api/oauth_callback",
                "response_type": "code",
                "state": state,
                "scope": "access:services!service=dm-platform-api read:users:name",
            }
        )
        return f"https://hub.example/hub/api/oauth2/authorize?{params}"


def test_login_redirects_to_hub_and_sets_state_cookie(monkeypatch) -> None:
    monkeypatch.setattr(auth, "build_oauth", lambda: FakeOAuth())
    monkeypatch.setattr(auth.settings, "hub_public_url", "https://hub.example")
    client = TestClient(app)
    response = client.get(
        "/services/dm-platform-api/oauth_login",
        params={"next": "/services/dm-platform-api/api/projects"},
        follow_redirects=False,
    )
    assert response.status_code == 307
    location = response.headers["location"]
    assert location.startswith("https://hub.example/hub/api/oauth2/authorize?")
    assert "service-dm-platform-api" in location
    assert "state=" in location
    query = parse_qs(urlparse(location).query)
    assert query["scope"] == [
        "access:services!service=dm-platform-api read:users:name"
    ]
    state_cookie = client.cookies.get("dm-platform-oauth-state")
    assert state_cookie is not None


def test_login_rejects_unsafe_next_path(monkeypatch) -> None:
    monkeypatch.setattr(auth, "build_oauth", lambda: FakeOAuth())
    monkeypatch.setattr(auth.settings, "hub_public_url", "https://hub.example")
    client = TestClient(app)
    response = client.get(
        "/services/dm-platform-api/oauth_login",
        params={"next": "https://evil.example/steal"},
    )
    assert response.status_code == 400


def test_login_rejects_literal_path_traversal(monkeypatch) -> None:
    monkeypatch.setattr(auth, "build_oauth", lambda: FakeOAuth())
    client = TestClient(app)
    response = client.get(
        "/services/dm-platform-api/oauth_login",
        params={"next": "/services/dm-platform-api/../../hub/admin"},
        follow_redirects=False,
    )
    assert response.status_code == 400


def test_login_rejects_encoded_path_traversal(monkeypatch) -> None:
    monkeypatch.setattr(auth, "build_oauth", lambda: FakeOAuth())
    client = TestClient(app)
    response = client.get(
        "/services/dm-platform-api/oauth_login"
        "?next=%2Fservices%2Fdm-platform-api%2F%252e%252e%2Fhub%2Fadmin",
        follow_redirects=False,
    )
    assert response.status_code == 400


def test_login_rejects_deeply_nested_encoded_path_traversal(monkeypatch) -> None:
    monkeypatch.setattr(auth, "build_oauth", lambda: FakeOAuth())
    nested_parent = "%2e%2e"
    for _ in range(5):
        nested_parent = quote(nested_parent, safe="")
    client = TestClient(app)
    response = client.get(
        "/services/dm-platform-api/oauth_login",
        params={
            "next": f"/services/dm-platform-api/{nested_parent}/hub/admin",
        },
        follow_redirects=False,
    )
    assert response.status_code == 400


def test_callback_missing_state_is_bad_request(monkeypatch) -> None:
    monkeypatch.setattr(auth, "build_oauth", lambda: FakeOAuth())
    monkeypatch.setattr(auth.settings, "hub_public_url", "https://hub.example")
    client = TestClient(app)
    response = client.get(
        "/services/dm-platform-api/oauth_callback",
        params={"code": "good"},
    )
    assert response.status_code == 400


def test_callback_state_mismatch_is_bad_request(monkeypatch) -> None:
    monkeypatch.setattr(auth, "build_oauth", lambda: FakeOAuth())
    monkeypatch.setattr(auth.settings, "hub_public_url", "https://hub.example")
    client = TestClient(app)
    client.cookies.set("dm-platform-oauth-state", "expected-state")
    auth._remember_state("expected-state", "/services/dm-platform-api/")
    response = client.get(
        "/services/dm-platform-api/oauth_callback",
        params={"code": "good", "state": "wrong-state"},
    )
    assert response.status_code == 400


def test_callback_exchanges_code_and_sets_access_cookie(monkeypatch) -> None:
    monkeypatch.setattr(
        auth,
        "build_oauth",
        lambda: FakeOAuth(code_token={"good": "hub-access-token"}),
    )
    monkeypatch.setattr(auth.settings, "hub_public_url", "https://hub.example")
    client = TestClient(app)
    client.cookies.set("dm-platform-oauth-state", "expected-state")
    auth._remember_state("expected-state", "/services/dm-platform-api/")
    response = client.get(
        "/services/dm-platform-api/oauth_callback",
        params={"code": "good", "state": "expected-state"},
        follow_redirects=False,
    )
    assert response.status_code == 307
    assert response.headers["location"] == "/services/dm-platform-api/"
    access_cookie = client.cookies.get("dm-platform-oauth")
    assert access_cookie == "hub-access-token"


def test_callback_preserves_safe_next_from_login_round_trip(monkeypatch) -> None:
    oauth = FakeOAuth(code_token={"good": "hub-access-token"})
    monkeypatch.setattr(auth, "build_oauth", lambda: oauth)
    monkeypatch.setattr(auth.settings, "hub_public_url", "https://hub.example")
    client = TestClient(app, base_url="https://testserver")
    login = client.get(
        "/services/dm-platform-api/oauth_login",
        params={"next": "/services/dm-platform-api/api/projects?owned=true"},
        follow_redirects=False,
    )
    state = client.cookies.get("dm-platform-oauth-state")
    assert state
    callback = client.get(
        "/services/dm-platform-api/oauth_callback",
        params={"code": "good", "state": state},
        follow_redirects=False,
    )
    assert callback.status_code == 307
    assert callback.headers["location"] == (
        "/services/dm-platform-api/api/projects?owned=true"
    )
    assert login.headers["location"].find(f"state={state}") >= 0


def test_callback_preserves_encoded_query_value_from_login_round_trip(monkeypatch) -> None:
    oauth = FakeOAuth(code_token={"good": "hub-access-token"})
    monkeypatch.setattr(auth, "build_oauth", lambda: oauth)
    monkeypatch.setattr(auth.settings, "hub_public_url", "https://hub.example")
    client = TestClient(app, base_url="https://testserver")
    login = client.get(
        "/services/dm-platform-api/oauth_login",
        params={"next": "/services/dm-platform-api/api/projects?q=a%26b"},
        follow_redirects=False,
    )
    state = client.cookies.get("dm-platform-oauth-state")
    assert state
    callback = client.get(
        "/services/dm-platform-api/oauth_callback",
        params={"code": "good", "state": state},
        follow_redirects=False,
    )
    assert callback.status_code == 307
    assert callback.headers["location"] == (
        "/services/dm-platform-api/api/projects?q=a%26b"
    )
    assert login.headers["location"].find(f"state={state}") >= 0


def test_callback_rejects_token_missing_required_scope(monkeypatch) -> None:
    monkeypatch.setattr(
        auth,
        "build_oauth",
        lambda: FakeOAuth(
            code_token={"good": "hub-access-token"},
            user_scopes=("access:services!service=dm-platform-api",),
        ),
    )
    monkeypatch.setattr(auth.settings, "hub_public_url", "https://hub.example")
    client = TestClient(app)
    client.cookies.set("dm-platform-oauth-state", "expected-state")
    auth._remember_state("expected-state", "/services/dm-platform-api/")
    response = client.get(
        "/services/dm-platform-api/oauth_callback",
        params={"code": "good", "state": "expected-state"},
        follow_redirects=False,
    )
    assert response.status_code == 401


def test_callback_rejects_unknown_code(monkeypatch) -> None:
    monkeypatch.setattr(auth, "build_oauth", lambda: FakeOAuth(code_token={}))
    monkeypatch.setattr(auth.settings, "hub_public_url", "https://hub.example")
    client = TestClient(app)
    client.cookies.set("dm-platform-oauth-state", "expected-state")
    auth._remember_state("expected-state", "/services/dm-platform-api/")
    response = client.get(
        "/services/dm-platform-api/oauth_callback",
        params={"code": "unknown", "state": "expected-state"},
    )
    assert response.status_code == 400


def test_logout_clears_access_cookie(monkeypatch) -> None:
    monkeypatch.setattr(auth, "build_oauth", lambda: FakeOAuth())
    monkeypatch.setattr(auth.settings, "hub_public_url", "https://hub.example")
    client = TestClient(app)
    client.cookies.set("dm-platform-oauth", "hub-access-token")
    response = client.post(
        "/services/dm-platform-api/oauth_logout",
        headers={"Origin": "https://hub.example"},
    )
    assert response.status_code == 204
    assert 'dm-platform-oauth=""' in response.headers["set-cookie"]
    assert "Max-Age=0" in response.headers["set-cookie"]


def test_logout_rejects_cross_origin_cookie_mutation(monkeypatch) -> None:
    monkeypatch.setattr(auth.settings, "hub_public_url", "https://hub.example")
    client = TestClient(app)
    client.cookies.set("dm-platform-oauth", "hub-access-token", path="/services/dm-platform-api")
    response = client.post(
        "/services/dm-platform-api/oauth_logout",
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403


def test_identity_accepts_oauth_cookie() -> None:
    service = HubIdentityService(FakeOAuth(), public_origin="https://hub.example")
    request = _build_request(
        method="GET",
        headers={},
        cookies={"dm-platform-oauth": "hub-access-token"},
    )
    identity = service.authenticate(request)
    assert identity == HubIdentity(
        username="alice",
        is_admin=False,
        scopes=DEFAULT_REQUIRED_SCOPES,
    )


def test_identity_rejects_missing_cookie() -> None:
    service = HubIdentityService(FakeOAuth(), public_origin="https://hub.example")
    request = _build_request(method="GET", headers={})
    with pytest.raises(HTTPException) as exc_info:
        service.authenticate(request)
    assert exc_info.value.status_code == 401


def test_identity_rejects_cookie_write_with_mismatched_origin() -> None:
    service = HubIdentityService(FakeOAuth(), public_origin="https://hub.example")
    request = _build_request(
        method="POST",
        headers={"origin": "https://evil.example"},
        cookies={"dm-platform-oauth": "hub-access-token"},
    )
    with pytest.raises(HTTPException) as exc_info:
        service.authenticate(request)
    assert exc_info.value.status_code == 403


def test_identity_accepts_cookie_write_with_matching_origin() -> None:
    service = HubIdentityService(FakeOAuth(), public_origin="https://hub.example")
    request = _build_request(
        method="POST",
        headers={"origin": "https://hub.example"},
        cookies={"dm-platform-oauth": "hub-access-token"},
    )
    identity = service.authenticate(request)
    assert identity.username == "alice"


def test_compose_requires_admin_and_public_origin() -> None:
    compose = Path(__file__).parents[2] / "compose.yaml"
    text = compose.read_text()
    assert "HUB_PUBLIC_URL: ${HUB_PUBLIC_URL:?Set HUB_PUBLIC_URL in .env}" in text
    assert "HUB_ADMIN_USERS: ${HUB_ADMIN_USERS:?Set HUB_ADMIN_USERS in .env}" in text


def test_hub_config_rejects_empty_admin_users(monkeypatch) -> None:
    monkeypatch.delenv("HUB_ADMIN_USERS", raising=False)
    with pytest.raises(RuntimeError, match="HUB_ADMIN_USERS"):
        runpy.run_path(
            str(Path(__file__).parents[2] / "jupyterhub" / "jupyterhub_config.py"),
            init_globals={"get_config": lambda: type("Config", (), {})()},
        )


def test_hub_config_registers_api_oauth_redirect_uri(monkeypatch) -> None:
    public_url = "https://hub.test/"
    monkeypatch.setenv("HUB_ADMIN_USERS", "admin")
    monkeypatch.setenv("HUB_PUBLIC_URL", public_url)
    monkeypatch.setattr(auth.settings, "hub_public_url", public_url)
    config = SimpleNamespace(
        JupyterHub=SimpleNamespace(),
        Authenticator=SimpleNamespace(),
        NativeAuthenticator=SimpleNamespace(),
        DockerSpawner=SimpleNamespace(),
        Spawner=SimpleNamespace(),
    )
    runpy.run_path(
        str(Path(__file__).parents[2] / "jupyterhub" / "jupyterhub_config.py"),
        init_globals={"get_config": lambda: config},
    )
    service = next(
        item
        for item in config.JupyterHub.services
        if item["name"] == "dm-platform-api"
    )
    expected_callback = (
        auth.settings.hub_public_origin
        + "/services/dm-platform-api/oauth_callback"
    )
    assert service["oauth_redirect_uri"] == expected_callback


def test_oauth_return_redirects_to_safe_user_path() -> None:
    client = TestClient(app)
    response = client.get(
        "/services/dm-platform-api/oauth_return",
        params={"path": "/user/alice/lab/tree/sales?tab=sql&q=a%26b"},
        follow_redirects=False,
    )
    assert response.status_code == 307
    assert response.headers["location"] == "/user/alice/lab/tree/sales?tab=sql&q=a%26b"


@pytest.mark.parametrize(
    "bad_path",
    [
        None,
        "",
        "https://evil.example/user/alice/lab",
        "//evil.example/user/alice/lab",
        "/hub/admin",
        "/user/",
        "/user",
        "/users/alice/lab",
        "/services/dm-platform-api/api/projects",
        "/user/alice/../../hub/admin",
        "/user/alice/%2e%2e/%2e%2e/hub/admin",
        "/user/alice/%252e%252e/%252e%252e/hub/admin",
        "/user/alice\\..\\..\\hub/admin",
        "/user/alice/lab\r\nX-Injected: 1",
    ],
)
def test_oauth_return_rejects_unsafe_paths(bad_path: str | None) -> None:
    client = TestClient(app)
    params = {} if bad_path is None else {"path": bad_path}
    response = client.get(
        "/services/dm-platform-api/oauth_return",
        params=params,
        follow_redirects=False,
    )
    assert response.status_code == 400


def test_oauth_login_callback_round_trip_returns_to_user_path(monkeypatch) -> None:
    oauth = FakeOAuth(code_token={"good": "hub-access-token"})
    monkeypatch.setattr(auth, "build_oauth", lambda: oauth)
    monkeypatch.setattr(auth.settings, "hub_public_url", "https://hub.example")
    client = TestClient(app, base_url="https://testserver")
    return_next = (
        "/services/dm-platform-api/oauth_return"
        "?path=%2Fuser%2Falice%2Flab%2Ftree%2Fsales%3Ftab%3Dsql"
    )
    login = client.get(
        "/services/dm-platform-api/oauth_login",
        params={"next": return_next},
        follow_redirects=False,
    )
    assert login.status_code == 307
    state = client.cookies.get("dm-platform-oauth-state")
    assert state
    callback = client.get(
        "/services/dm-platform-api/oauth_callback",
        params={"code": "good", "state": state},
        follow_redirects=False,
    )
    assert callback.status_code == 307
    assert callback.headers["location"] == return_next
    returned = client.get(callback.headers["location"], follow_redirects=False)
    assert returned.status_code == 307
    assert returned.headers["location"] == "/user/alice/lab/tree/sales?tab=sql"


def test_testclient_uses_httpx2_backend() -> None:
    import starlette.testclient

    assert starlette.testclient.httpx.__name__ == "httpx2"
