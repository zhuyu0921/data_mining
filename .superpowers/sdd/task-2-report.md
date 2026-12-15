# Task 2 Browser OAuth Implementation Report

## What was implemented

- Completed the FastAPI browser OAuth routes under
  `/services/dm-platform-api/`: login, callback, and logout.
- Added short-lived server-side OAuth state storage, HttpOnly state/access
  cookies scoped to the service path, SameSite=Lax behavior, HTTPS Secure
  behavior, safe service-local `next` redirects, and one-time state
  consumption.
- Completed callback token validation with JupyterHub `HubOAuth`, including
  all-required OAuth scope checks. The implementation uses the pinned
  `HubOAuth.check_scopes()` helper when available and compares the matching
  scope set against every required scope.
- Added cookie-backed API authentication alongside Bearer authentication,
  rejecting missing/invalid tokens and client-supplied identity headers.
- Added same-origin `Origin` enforcement for cookie-authenticated mutations,
  including logout; Bearer-authenticated mutations remain independent of
  ambient cookies.
- Added `HUB_PUBLIC_URL` configuration and documentation, Compose
  interpolation requirements for both public origin and `HUB_ADMIN_USERS`, and
  Hub startup fail-fast checks for empty administrator/public-origin settings.
- Preserved the private API service topology: only the Hub publishes a host
  port, and notebook containers receive no Hub service token.

## TDD evidence

### RED

Command:

```text
cd backend && uv run --locked pytest tests/test_oauth_browser_flow.py -q
```

Before implementation, the newly added tests failed as expected:

- Safe `next` was not preserved (`400` callback instead of `307`).
- A callback token missing `read:users:name` was accepted (`307` instead of
  `401`).
- Cross-origin logout was accepted (`204` instead of `403`).
- Compose lacked required `HUB_PUBLIC_URL`/`HUB_ADMIN_USERS` interpolation.
- Hub config did not reject an empty admin list.

### GREEN

Focused browser/OAuth tests and existing Hub OAuth tests:

```text
cd backend && uv run --locked pytest tests/test_oauth_browser_flow.py tests/test_hub_oauth.py -q
```

Result: `27 passed`.

Task 2 focused suite:

```text
cd backend && uv run --locked pytest tests/test_projects_api.py tests/test_project_permissions.py tests/test_hub_oauth.py tests/test_oauth_browser_flow.py -q
```

Result: `37 passed`.

Full project check:

```text
./scripts/dev-check.sh
```

Result: all `58` tests passed, Ruff passed, and positive Compose config passed.
At that point the Starlette/httpx deprecation warning was still emitted; the
reviewer fix follow-up below resolves it.

Additional verification:

- `cd backend && uv run --locked ruff check src tests` — passed.
- `DATABASE_URL=sqlite:////tmp/dm-task2-migration2.sqlite uv run --locked alembic upgrade head` — fresh `0001` migration applied.
- Compose with `HUB_ADMIN_USERS=admin` and `HUB_PUBLIC_URL=http://localhost:8000` — passed.
- Compose with either required variable unset — failed with the expected
  required-variable error.
- Hub config with either `HUB_ADMIN_USERS` or `HUB_PUBLIC_URL` unset — failed
  with the expected `RuntimeError`.
- Valid Hub config loading with `get_config`/Traitlets stub — passed and
  contained the least-privilege OAuth scopes.

## Pinned Hub API inspection

The installed/pinned JupyterHub package is 5.5.5. `HubAuth.user_for_token()`
requests `/hub/api/user`, which is implemented by `SelfAPIHandler`; that
handler explicitly adds the authenticated token's expanded `scopes` list to
the returned user model. `HubOAuth` inherits this behavior and exposes
`check_scopes()`. This confirms that scope validation is based on the actual
Hub adapter contract rather than a test-only field.

## Files changed

- `.env.example`
- `backend/src/dm_platform/api/auth.py`
- `backend/src/dm_platform/config.py`
- `backend/src/dm_platform/main.py`
- `backend/src/dm_platform/services/identity.py`
- `backend/tests/test_oauth_browser_flow.py`
- `compose.yaml`
- `docs/admin/accounts.md`
- `jupyterhub/jupyterhub_config.py`
- `scripts/dev-check.sh`

The untracked resume note under `docs/superpowers/progress/` was intentionally
not staged or committed.

## Self-review

- Safe redirects are limited to the service path and are stored server-side
  with a ten-minute expiry; callback query parameters cannot override them.
- Callback state is consumed before code exchange, preventing replay.
- Both callback and API authentication require every configured scope; the
  JupyterHub scope helper's “any matching scope” result is not treated as
  sufficient.
- Missing Hub credentials fail closed.
- No live Compose/browser smoke test was run because it requires a running Hub,
  configured credentials, and Docker socket-backed single-user launch. The
  report does not claim that smoke test.

## Issues or concerns

No known correctness blockers remain. OAuth state is held in process memory,
which is appropriate for the single API service in the current Compose
deployment; a multi-replica deployment would need shared state or sticky
routing.

## Reviewer fix follow-up

Implemented the three reviewer findings:

- `HUB_REQUIRED_SCOPES` is no longer injected by Compose. Any runtime override
  must exactly match both mandated scopes; a one-scope override fails closed
  with HTTP 401.
- `_safe_next` repeatedly decodes and POSIX-normalizes the path, rejecting
  literal and encoded traversal that escapes `/services/dm-platform-api/`
  while preserving local service redirects and their query strings.
- Replaced the deprecated Starlette TestClient fallback with the locked
  `httpx2` dev dependency (and removed `httpx`), eliminating the warning.

TDD RED (before fixes):

```text
cd backend && uv run --locked pytest tests/test_hub_oauth.py::test_one_scope_override_cannot_weaken_authentication tests/test_oauth_browser_flow.py::test_login_rejects_literal_path_traversal tests/test_oauth_browser_flow.py::test_login_rejects_encoded_path_traversal tests/test_oauth_browser_flow.py::test_testclient_uses_httpx2_backend -q
FFFF                                                                     [100%]
4 failed
```

Verification after fixes:

```text
cd backend && uv run --locked pytest tests/test_hub_oauth.py tests/test_oauth_browser_flow.py -q
...............................                                          [100%]

cd backend && uv run --locked ruff check src tests
All checks passed!

./scripts/dev-check.sh
==> backend tests
..............................................................           [100%]
==> backend lint
All checks passed!
==> compose config
dev-check passed

cd backend && uv lock --check
Resolved 79 packages in 9ms
```

The focused and full test outputs are warning-free.

## Reviewer fix follow-up (deep redirect decoding and query preservation)

Added focused regression coverage before changing production code:

- `test_login_rejects_deeply_nested_encoded_path_traversal` proves traversal
  remains rejected after more than five nested percent-decoding layers.
- `test_callback_preserves_encoded_query_value_from_login_round_trip` proves
  an encoded query value such as `q=a%26b` remains one query value through
  login and callback.

TDD RED (before the implementation change):

```text
cd backend && uv run --locked pytest tests/test_oauth_browser_flow.py::test_login_rejects_deeply_nested_encoded_path_traversal tests/test_oauth_browser_flow.py::test_callback_preserves_encoded_query_value_from_login_round_trip -q
FF                                                                       [100%]
=================================== FAILURES ===================================
___________ test_login_rejects_deeply_nested_encoded_path_traversal ____________
E       assert 307 == 400
E        +  where 307 = <Response [307 Temporary Redirect]>.status_code
______ test_callback_preserves_encoded_query_value_from_login_round_trip _______
E       AssertionError: assert '/services/dm...rojects?q=a&b' == '/services/dm...rojects?q=a%26b'
E
E         - /services/dm-platform-api/api/projects?q=a%26b
E         ?                                           ^^^
E         + /services/dm-platform-api/api/projects?q=a&b
E         ?                                           ^
2 failed
```

Implemented the minimal path-only fix: `_safe_next` parses the URL before
decoding, repeatedly decodes only `parts.path` until stable, normalizes and
checks that path against the service prefix, and reassembles the redirect
with the original query string untouched.

TDD GREEN and required verification:

```text
cd backend && uv run --locked pytest tests/test_oauth_browser_flow.py::test_login_rejects_deeply_nested_encoded_path_traversal tests/test_oauth_browser_flow.py::test_callback_preserves_encoded_query_value_from_login_round_trip -q
..                                                                       [100%]

cd backend && uv run --locked pytest tests/test_oauth_browser_flow.py -q
.....................                                                    [100%]

cd backend && uv run --locked ruff check src tests
All checks passed!
```

## Reviewer fix follow-up (Hub OAuth callback URI)

Added a regression test that executes `jupyterhub/jupyterhub_config.py` with a
lightweight config stub and compares the registered service
`oauth_redirect_uri` with the API's absolute callback derived from the same
normalized `HUB_PUBLIC_URL`.

TDD RED (before the Hub configuration change):

```text
cd backend && uv run --locked pytest tests/test_oauth_browser_flow.py::test_hub_config_registers_api_oauth_redirect_uri -q
F                                                                        [100%]
E       KeyError: 'oauth_redirect_uri'
```

GREEN after registering the explicit callback URI:

```text
cd backend && uv run --locked pytest tests/test_oauth_browser_flow.py::test_hub_config_registers_api_oauth_redirect_uri -q
.                                                                        [100%]
```

Required verification:

```text
cd backend && uv run --locked ruff check src tests
All checks passed!

cd backend && uv run --locked pytest tests/test_oauth_browser_flow.py -q
......................                                                   [100%]

./scripts/dev-check.sh
==> backend tests
.................................................................        [100%]
==> backend lint
All checks passed!
==> compose config
dev-check passed

cd backend && uv lock --check
Resolved 79 packages in 9ms
```

The Hub service now registers
`<normalized HUB_PUBLIC_URL>/services/dm-platform-api/oauth_callback`, matching
the URI sent by the API's `HubOAuth` client for exact JupyterHub redirect URI
validation.
