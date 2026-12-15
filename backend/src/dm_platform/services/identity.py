"""Verified Hub identity and request authentication.

The platform API never trusts a client-supplied username or an
``X-Forwarded-User`` header. Every request carries a JupyterHub OAuth bearer
token that is resolved against the Hub's user endpoint with JupyterHub's own
``HubAuth`` helper before an identity is constructed. When the Hub OAuth
configuration is absent the request-scoped dependency fails closed with 401.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Protocol

from fastapi import HTTPException, Request

from dm_platform.config import settings

DEFAULT_REQUIRED_SCOPES = (
    "access:services!service=dm-platform-api",
    "read:users:name",
)
OAUTH_COOKIE_NAME = "dm-platform-oauth"


@dataclass(frozen=True)
class HubIdentity:
    """A verified JupyterHub identity with no password or client-supplied data."""

    username: str
    is_admin: bool
    scopes: tuple[str, ...] = ()


class TokenVerifier(Protocol):
    """Anything that resolves a Hub OAuth token to a user model dict."""

    def user_for_token(self, token: str) -> dict | None: ...


def extract_bearer_token(value: str | None) -> str | None:
    """Return the bearer token from an Authorization header value, else None."""
    if not value:
        return None
    match = re.fullmatch(
        r"(?i:Bearer) +([A-Za-z0-9._~+/-]+=*)",
        value.strip(),
    )
    if match is None:
        return None
    return match.group(1)


class HubIdentityService:
    """Resolve bearer tokens into HubIdentity values and fail closed on error."""

    def __init__(
        self,
        verifier: TokenVerifier,
        required_scopes: tuple[str, ...] = DEFAULT_REQUIRED_SCOPES,
        public_origin: str | None = None,
    ) -> None:
        self._verifier = verifier
        self._required_scopes = frozenset(required_scopes)
        self._public_origin = public_origin.rstrip("/") if public_origin else None

    def _check_origin(self, request: Request, from_cookie: bool) -> None:
        if not from_cookie or request.method in {"GET", "HEAD", "OPTIONS"}:
            return
        origin = request.headers.get("origin")
        expected = self._public_origin or settings.hub_public_origin
        if origin != expected:
            raise HTTPException(status_code=403, detail="cross-origin cookie request rejected")

    def authenticate(self, request: Request) -> HubIdentity:
        if not self._required_scopes:
            raise HTTPException(status_code=401, detail="required token scopes are not configured")
        token = extract_bearer_token(request.headers.get("Authorization"))
        from_cookie = token is None
        if from_cookie:
            token = request.cookies.get(OAUTH_COOKIE_NAME)
        if token is None:
            raise HTTPException(status_code=401, detail="missing authentication")
        self._check_origin(request, from_cookie)
        try:
            user = self._verifier.user_for_token(token)
        except Exception as exc:
            raise HTTPException(status_code=401, detail="invalid bearer token") from exc
        if not isinstance(user, dict):
            raise HTTPException(status_code=401, detail="invalid bearer token")
        raw_scopes = user.get("scopes") or ()
        scopes = (raw_scopes,) if isinstance(raw_scopes, str) else tuple(raw_scopes)
        check_scopes = getattr(self._verifier, "check_scopes", None)
        if callable(check_scopes):
            scope_match = set(check_scopes(self._required_scopes, {"scopes": scopes}))
            scopes_valid = self._required_scopes.issubset(scope_match)
        else:
            scopes_valid = self._required_scopes.issubset(scopes)
        if not scopes_valid:
            raise HTTPException(status_code=401, detail="insufficient token scope")
        username = user.get("name")
        if not username:
            raise HTTPException(status_code=401, detail="invalid bearer token")
        return HubIdentity(
            username=username,
            is_admin=bool(user.get("admin")),
            scopes=scopes,
        )


def _default_verifier() -> TokenVerifier:
    """Build the HubAuth token verifier from deployment configuration."""
    from jupyterhub.services.auth import HubAuth

    api_token = os.environ.get("JUPYTERHUB_API_TOKEN") or os.environ.get(
        "HUB_SERVICE_API_TOKEN"
    )
    api_url = os.environ.get("HUB_API_URL") or _derive_hub_api_url()
    if not api_token or not api_url:
        raise HTTPException(status_code=401, detail="hub OAuth is not configured")
    return HubAuth(api_token=api_token, api_url=api_url)


def _derive_hub_api_url() -> str | None:
    if not settings.hub_internal_url:
        return None
    return settings.hub_internal_url.rstrip("/") + "/hub/api"


def _required_scopes_from_env() -> tuple[str, ...]:
    raw = os.environ.get("HUB_REQUIRED_SCOPES")
    if raw is None:
        return DEFAULT_REQUIRED_SCOPES
    scopes = tuple(scope.strip() for scope in raw.split(",") if scope.strip())
    if frozenset(scopes) != frozenset(DEFAULT_REQUIRED_SCOPES):
        raise HTTPException(
            status_code=401,
            detail="required token scopes must include the mandated Hub scopes",
        )
    return scopes


def get_current_identity(request: Request) -> HubIdentity:
    """FastAPI dependency: resolve the authenticated Hub identity or fail 401."""
    return HubIdentityService(
        _default_verifier(),
        required_scopes=_required_scopes_from_env(),
    ).authenticate(request)
