"""JupyterHub configuration for the data mining platform.

The Hub is the only browser entry point. It authenticates users with
username/password signup followed by administrator approval, and exposes the
private platform API as an OAuth service through the Hub proxy.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from urllib.parse import quote

_PROJECT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")


def _csv(value: str | None) -> list[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]


def build_project_volumes(
    projects: list[dict[str, str]],
    *,
    storage_root: str = "/var/lib/dm-platform",
) -> dict[str, dict[str, str]]:
    """Build DockerSpawner volume specs for authorized shared projects.

    ``owner`` and ``edit`` members receive read/write mounts; ``view`` members
    receive read-only mounts enforced by Docker at the filesystem layer.
    """
    base = storage_root.rstrip("/")
    mounts: dict[str, dict[str, str]] = {}
    for project in projects:
        project_id = str(project.get("id", "")).strip()
        if not _PROJECT_ID_RE.fullmatch(project_id):
            raise ValueError(f"invalid project id for mount: {project_id!r}")
        access = str(project.get("access", "")).strip()
        if access in {"owner", "edit"}:
            mode = "rw"
        elif access == "view":
            mode = "ro"
        else:
            continue
        host_path = f"{base}/projects/{project_id}"
        mounts[host_path] = {
            "bind": f"/home/jovyan/projects/{project_id}",
            "mode": mode,
        }
    return mounts


def fetch_user_projects(
    username: str,
    *,
    api_internal_url: str | None = None,
    service_token: str | None = None,
    opener=urllib.request.urlopen,
) -> list[dict[str, str]]:
    """Query the private platform API for a user's authorized projects."""
    base = (
        api_internal_url or os.getenv("PLATFORM_API_INTERNAL_URL", "http://api:8000")
    ).rstrip("/")
    token = service_token or os.getenv("JUPYTERHUB_SERVICE_TOKEN", "")
    url = f"{base}/services/dm-platform-api/api/projects/internal/by-user/{quote(username, safe='')}"
    req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        method="GET",
    )
    with opener(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return list(data) if isinstance(data, list) else []


def configure_user_volumes(
    spawner,
    *,
    fetcher=fetch_user_projects,
) -> None:
    """DockerSpawner pre_spawn_hook: mount personal home, shared projects, and versioned packages."""
    storage_root = os.getenv(
        "PLATFORM_DATA_HOST_PATH", "/var/lib/dm-platform"
    ).strip().rstrip("/")
    if not os.path.isabs(storage_root):
        raise RuntimeError(
            "PLATFORM_DATA_HOST_PATH must be an absolute host path for DockerSpawner mounts"
        )
    base_volumes = {
        "dm-user-{username}": "/home/jovyan/work",
        f"{storage_root}/packages/versions": {
            "bind": "/opt/dm-packages",
            "mode": "ro",
        },
    }
    try:
        projects = fetcher(spawner.user.name)
    except Exception:
        projects = []
    project_mounts = build_project_volumes(projects, storage_root=storage_root)
    spawner.volumes = {**base_volumes, **project_mounts}


admin_users = _csv(os.getenv("HUB_ADMIN_USERS"))
if not admin_users:
    raise RuntimeError("HUB_ADMIN_USERS must contain at least one administrator")

public_url = os.getenv("HUB_PUBLIC_URL", "").strip().rstrip("/")
if not public_url:
    raise RuntimeError("HUB_PUBLIC_URL must be configured")

platform_data_host_path = os.getenv(
    "PLATFORM_DATA_HOST_PATH", "/var/lib/dm-platform"
).strip()
if not os.path.isabs(platform_data_host_path):
    raise RuntimeError(
        "PLATFORM_DATA_HOST_PATH must be an absolute host path for DockerSpawner mounts"
    )

# Authenticate with username/password. Signup is enabled but requires
# administrator approval before a new account can sign in.
c = get_config()  # noqa: F821
c.JupyterHub.authenticator_class = "nativeauthenticator.NativeAuthenticator"
c.JupyterHub.default_url = "/services/dm-platform-api/workbench/"
c.Authenticator.admin_users = set(admin_users)
c.Authenticator.allow_all = True
c.NativeAuthenticator.enable_signup = True
c.NativeAuthenticator.open_signup = False

# Launch one isolated single-user server per account with Docker.
c.JupyterHub.spawner_class = "dockerspawner.DockerSpawner"
c.DockerSpawner.image = os.getenv(
    "DOCKER_NOTEBOOK_IMAGE", "jupyterhub/singleuser:5.5.5"
)
c.DockerSpawner.network_name = os.getenv(
    "DOCKER_NETWORK_NAME", "dm-platform"
)
c.DockerSpawner.remove = True
c.DockerSpawner.mem_limit = "4G"
c.DockerSpawner.cpu_limit = 2
c.DockerSpawner.volumes = {
    "dm-user-{username}": "/home/jovyan/work",
}
c.DockerSpawner.pre_spawn_hook = configure_user_volumes
c.DockerSpawner.extra_host_config = {
    "privileged": False,
    "security_opt": ["no-new-privileges:true"],
}
# JupyterLab/Elyra extension discovery can take close to the previous 30-second
# watchdog on a cold filesystem. Give the single-user server enough time to
# finish importing its extensions instead of treating a slow boot as a failure.
c.Spawner.http_timeout = 120
c.Spawner.start_timeout = 300
# Never forward JUPYTERHUB_SERVICE_TOKEN or SECRET_KEY into user containers.
c.DockerSpawner.environment = {
    "JUPYTER_GATEWAY_URL": os.getenv(
        "ENTERPRISE_GATEWAY_URL", "http://enterprise-gateway:8888"
    ),
    "JUPYTER_GATEWAY_VALIDATE_CERT": "false",
}

# Persist the Hub database and cookie secret on the hub_data volume.
c.JupyterHub.db_url = "sqlite:////srv/jupyterhub/jupyterhub.sqlite"
c.JupyterHub.cookie_secret_file = "/srv/jupyterhub/jupyterhub_cookie_secret"

# The private platform API, reached only through the Hub proxy. It validates
# user OAuth tokens against the Hub, so it needs a service token and the
# scope that lets it identify the authenticated user.
c.JupyterHub.services = [
    {
        "name": "dm-platform-api",
        "url": "http://api:8000",
        "api_token": os.getenv("JUPYTERHUB_SERVICE_TOKEN", ""),
        "oauth_no_confirm": True,
        "oauth_redirect_uri": (
            f"{public_url}/services/dm-platform-api/oauth_callback"
        ),
        "oauth_client_allowed_scopes": [
            "access:services!service=dm-platform-api",
            "read:users:name",
        ],
    }
]

c.JupyterHub.load_roles = [
    {
        "name": "dm-platform-api-role",
        "scopes": [
            "access:services!service=dm-platform-api",
            "read:users:name",
        ],
        "services": ["dm-platform-api"],
    }
]

# Bind the public proxy and internal Hub API on the shared Compose network.
# Compose publishes only port 8000, leaving the Hub API private on port 8081.
c.JupyterHub.public_url = public_url
c.JupyterHub.bind_url = "http://0.0.0.0:8000"
c.JupyterHub.hub_bind_url = "http://0.0.0.0:8081"
c.JupyterHub.hub_connect_url = "http://hub:8081"
