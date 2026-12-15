"""JupyterHub OAuth login, callback, and logout routes."""

from __future__ import annotations

import os
import posixpath
import secrets
import time
from urllib.parse import unquote, urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse, Response

from dm_platform.config import settings
from dm_platform.services.identity import OAUTH_COOKIE_NAME, _required_scopes_from_env

router = APIRouter()

COOKIE_NAME = OAUTH_COOKIE_NAME
STATE_COOKIE_NAME = "dm-platform-oauth-state"
SERVICE_PREFIX = "/services/dm-platform-api"
OAUTH_SCOPES = (
    "access:services!service=dm-platform-api",
    "read:users:name",
)
_STATE_MAX_AGE = 600
_oauth_states: dict[str, tuple[str, float]] = {}


def _cookie_kwargs(*, max_age: int | None = None) -> dict:
    return {
        "path": SERVICE_PREFIX,
        "httponly": True,
        "samesite": "lax",
        "secure": settings.hub_public_url.startswith("https://"),
        **({"max_age": max_age} if max_age is not None else {}),
    }


def _remember_state(state: str, next_url: str) -> None:
    now = time.monotonic()
    _oauth_states[state] = (next_url, now + _STATE_MAX_AGE)
    for key, (_, expires_at) in tuple(_oauth_states.items()):
        if expires_at <= now:
            _oauth_states.pop(key, None)


def _consume_state(state: str) -> str | None:
    now = time.monotonic()
    stored = _oauth_states.pop(state, None)
    if stored is None or stored[1] <= now:
        return None
    return stored[0]


def build_oauth():
    """Return a JupyterHub ``HubOAuth`` configured for this service."""
    from jupyterhub.services.auth import HubOAuth

    service_token = os.environ.get("JUPYTERHUB_API_TOKEN") or os.environ.get(
        "JUPYTERHUB_SERVICE_TOKEN"
    )
    if not service_token:
        raise HTTPException(status_code=503, detail="hub OAuth is not configured")
    return HubOAuth(
        api_token=service_token,
        api_url=_hub_api_url(),
        oauth_client_id="service-dm-platform-api",
        oauth_redirect_uri=settings.hub_public_origin + SERVICE_PREFIX + "/oauth_callback",
        base_url=SERVICE_PREFIX + "/",
        oauth_authorization_url=settings.hub_public_origin + "/hub/api/oauth2/authorize",
    )


def _hub_api_url() -> str:
    if settings.hub_internal_url:
        return settings.hub_internal_url.rstrip("/") + "/hub/api"
    return "http://hub:8081/hub/api"


def _safe_next(value: str | None) -> str:
    if value is None:
        return SERVICE_PREFIX + "/"
    parts = urlsplit(value)
    if parts.scheme or parts.netloc:
        raise HTTPException(status_code=400, detail="unsafe next path")
    decoded_path = parts.path
    while True:
        unquoted = unquote(decoded_path)
        if unquoted == decoded_path:
            break
        decoded_path = unquoted
    if not decoded_path.startswith("/") or "\\" in decoded_path:
        raise HTTPException(status_code=400, detail="unsafe next path")
    normalized_path = posixpath.normpath(decoded_path)
    if decoded_path.endswith("/") and not normalized_path.endswith("/"):
        normalized_path += "/"
    if normalized_path != SERVICE_PREFIX and not normalized_path.startswith(
        SERVICE_PREFIX + "/"
    ):
        raise HTTPException(status_code=400, detail="unsafe next path")
    return urlunsplit(("", "", normalized_path, parts.query, ""))


def _safe_user_return_path(value: str | None) -> str:
    if not value:
        raise HTTPException(status_code=400, detail="unsafe return path")
    if any(ch in value for ch in ("\r", "\n", "\x00")):
        raise HTTPException(status_code=400, detail="unsafe return path")
    parts = urlsplit(value)
    if parts.scheme or parts.netloc:
        raise HTTPException(status_code=400, detail="unsafe return path")
    decoded_path = parts.path
    while True:
        unquoted = unquote(decoded_path)
        if unquoted == decoded_path:
            break
        decoded_path = unquoted
    if (
        not decoded_path.startswith("/")
        or decoded_path.startswith("//")
        or "\\" in decoded_path
        or any(ch in decoded_path for ch in ("\r", "\n", "\x00"))
    ):
        raise HTTPException(status_code=400, detail="unsafe return path")
    normalized_path = posixpath.normpath(decoded_path)
    if decoded_path.endswith("/") and not normalized_path.endswith("/"):
        normalized_path += "/"
    if not normalized_path.startswith("/user/") or normalized_path == "/user/":
        raise HTTPException(status_code=400, detail="unsafe return path")
    return urlunsplit(("", "", normalized_path, parts.query, ""))


def _check_cookie_origin(request: Request) -> None:
    if request.cookies.get(OAUTH_COOKIE_NAME) is None:
        return
    if request.headers.get("origin") != settings.hub_public_origin:
        raise HTTPException(status_code=403, detail="cross-origin cookie request rejected")


def _has_required_scopes(oauth, user: dict) -> bool:
    required = frozenset(_required_scopes_from_env())
    raw_scopes = user.get("scopes") or ()
    scopes = {raw_scopes} if isinstance(raw_scopes, str) else set(raw_scopes)
    check_scopes = getattr(oauth, "check_scopes", None)
    if callable(check_scopes):
        matching = set(check_scopes(required, {"scopes": scopes}))
        return required.issubset(matching)
    return required.issubset(scopes)


@router.get("/oauth_login", name="oauth_login")
def oauth_login(request: Request, next: str | None = None) -> RedirectResponse:
    safe_next = _safe_next(next)
    state = secrets.token_urlsafe(32)
    _remember_state(state, safe_next)
    oauth = build_oauth()
    params = {
        "client_id": getattr(oauth, "oauth_client_id", "service-dm-platform-api"),
        "redirect_uri": getattr(
            oauth,
            "oauth_redirect_uri",
            settings.hub_public_origin + SERVICE_PREFIX + "/oauth_callback",
        ),
        "response_type": "code",
        "state": state,
        "scope": " ".join(OAUTH_SCOPES),
    }
    authorization_url = getattr(
        oauth,
        "oauth_authorization_url",
        settings.hub_public_origin + "/hub/api/oauth2/authorize",
    )
    authorize_url = f"{authorization_url}?{urlencode(params)}"
    response = RedirectResponse(authorize_url, status_code=307)
    response.set_cookie(STATE_COOKIE_NAME, state, **_cookie_kwargs(max_age=600))
    return response


@router.get("/oauth_callback", name="oauth_callback")
def oauth_callback(
    request: Request, code: str | None = None, state: str | None = None
) -> RedirectResponse:
    if not code or not state:
        raise HTTPException(status_code=400, detail="missing code or state")
    expected_state = request.cookies.get(STATE_COOKIE_NAME)
    if expected_state != state:
        raise HTTPException(status_code=400, detail="oauth state mismatch")
    next_url = _consume_state(state)
    if next_url is None:
        raise HTTPException(status_code=400, detail="oauth state expired")
    oauth = build_oauth()
    try:
        token = oauth.token_for_code(code)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="oauth code exchange failed") from exc
    if not token:
        raise HTTPException(status_code=400, detail="oauth code exchange failed")
    try:
        user = oauth.user_for_token(token)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="oauth user validation failed") from exc
    if not user:
        raise HTTPException(status_code=401, detail="oauth user validation failed")
    if not isinstance(user, dict) or not _has_required_scopes(oauth, user):
        raise HTTPException(status_code=401, detail="insufficient token scope")
    response = RedirectResponse(next_url, status_code=307)
    response.set_cookie(OAUTH_COOKIE_NAME, token, **_cookie_kwargs())
    response.delete_cookie(STATE_COOKIE_NAME, path=SERVICE_PREFIX)
    return response


@router.get("/oauth_return", name="oauth_return")
def oauth_return(path: str | None = None) -> RedirectResponse:
    safe_path = _safe_user_return_path(path)
    return RedirectResponse(safe_path, status_code=307)


@router.post("/oauth_logout", name="oauth_logout")
def oauth_logout(request: Request) -> Response:
    _check_cookie_origin(request)
    response = Response(status_code=204)
    response.delete_cookie(OAUTH_COOKIE_NAME, path=SERVICE_PREFIX)
    # Also clear an unscoped legacy cookie so upgrades cannot leave a stale token.
    response.delete_cookie(OAUTH_COOKIE_NAME, path="/")
    return response
