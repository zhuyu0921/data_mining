# JupyterHub with NativeAuthenticator and DockerSpawner.
#
# The base image is pinned by digest so offline rebuilds are reproducible.
# jupyterhub-nativeauthenticator provides username/password signup with
# administrator approval; dockerspawner launches one isolated single-user
# container per user.

FROM jupyterhub/jupyterhub:5.5.5@sha256:9c8a3378d87bbd8485857500117c591e688b3fb35bc219709ed148346b9cfa5c

RUN python3 -m pip install --no-cache-dir \
    "jupyterhub-nativeauthenticator==1.4.0" \
    "dockerspawner==14.0.0"

COPY jupyterhub/jupyterhub_config.py /srv/jupyterhub/jupyterhub_config.py

WORKDIR /srv/jupyterhub
