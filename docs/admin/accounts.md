# Accounts, Signup, and Approval

The platform uses JupyterHub as the only browser entry point. JupyterHub
stores account passwords; the platform API database stores only the Hub
username and project metadata, never a password.

## Signup flow

1. A new user opens the Hub and chooses to create an account with a username
   and password.
2. The account is created in a pending state. It cannot sign in until an
   administrator approves it.
3. An administrator signs in to the Hub admin page, finds the pending user in
   the Authorization column, and authorizes the account.
4. On first authenticated request the platform API links the verified Hub
   username to its own user record.

## Administrators

List administrator usernames in `.env` as a comma-separated list:

```
HUB_ADMIN_USERS=alice,bob
```

Administrators are pre-authorized during signup and can approve pending users
from the Hub admin page. The same Hub administrator status is propagated to
the platform API, which uses it to gate connection and algorithm-package
administration.

Set `HUB_PUBLIC_URL` to the browser-visible Hub origin (for example,
`http://localhost:8000`). The OAuth callback and cookie Origin checks use this
value; Compose refuses to start when it is missing.

## Required secrets

Set real values in `.env` before starting the stack. Neither file is
committed to the repository.

- `JUPYTERHUB_CRYPT_KEY` encrypts the persistent Hub cookie secret. Generate
  it with `python3 -c "import secrets; print(secrets.token_hex(32))"`.
- `JUPYTERHUB_SERVICE_TOKEN` is the service token the platform API uses to
  validate Hub OAuth tokens. Generate it the same way.

The Hub database and cookie secret live on the `hub_data` volume and survive
container restarts.

## Privacy and isolation

Each approved user gets an isolated single-user server container. User
containers do not receive the Hub service token or a Docker socket mount.
The platform API is private on the Compose network and is reachable only
through the Hub proxy at `/services/dm-platform-api/`.
