# Unprivileged JupyterLab 4 + Elyra 4 single-user notebook image.
#
# - Stage 1 compiles the platform JupyterLab TypeScript/React extension.
# - Stage 2 builds the JupyterLab 4 federated labextension and installs it into
#   the single-user JupyterLab environment alongside Elyra 4 and approved DB drivers.
# - Runs as the unprivileged jovyan user (UID 1000).

FROM node:20-slim AS extension-builder

WORKDIR /build/extension
COPY jupyterlab/extension/package.json jupyterlab/extension/package-lock.json ./
ARG NPM_REGISTRY=https://registry.npmjs.org
RUN npm ci --registry="${NPM_REGISTRY}" --replace-registry-host=always \
    --maxsockets=3 --foreground-scripts
COPY jupyterlab/extension/ ./
RUN npm run build

FROM jupyterhub/singleuser:5.5.5

ARG PIP_NO_INDEX=0
ARG WHEELHOUSE_DIR=/tmp/wheelhouse
ARG UV_DEFAULT_INDEX=https://pypi.org/simple

USER root
RUN mkdir -p /home/jovyan/projects /opt/dm-packages /opt/dm-extension "${WHEELHOUSE_DIR}" \
    && chown -R 1000:100 /home/jovyan/projects /opt/dm-packages /opt/dm-extension

# Provide uv (cached from api build) and node/npm for fast Python & labextension builds.
COPY --from=ghcr.io/astral-sh/uv:0.13.9@sha256:d3b601f0c7b118bc1753febf7c41cc80981df678445e0254284eecf84db79a7d /uv /usr/local/bin/uv
COPY --from=extension-builder /usr/local/bin/node /usr/local/bin/node
COPY --from=extension-builder /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -sf /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -sf /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx

USER 1000
WORKDIR /home/jovyan

# Install Elyra 4 generic pipeline editor and approved analysis/DB drivers using uv for fast resolution.
RUN if [ "${PIP_NO_INDEX}" = "1" ]; then \
      uv pip install --python /opt/conda/bin/python --no-cache --no-index --find-links="${WHEELHOUSE_DIR}" \
        "elyra-pipeline-editor-extension==4.1.1" \
        "pandas>=2.2,<3" \
        "matplotlib>=3.9,<4" \
        "sqlalchemy>=2.0,<3" \
        "psycopg[binary]>=3.2,<4" \
        "pymysql>=1.1,<2" \
        "oracledb>=2.3,<4"; \
    else \
      UV_HTTP_TIMEOUT=120 UV_DEFAULT_INDEX="${UV_DEFAULT_INDEX}" \
      uv pip install --python /opt/conda/bin/python --no-cache \
        "elyra-pipeline-editor-extension==4.1.1" \
        "pandas>=2.2,<3" \
        "matplotlib>=3.9,<4" \
        "sqlalchemy>=2.0,<3" \
        "psycopg[binary]>=3.2,<4" \
        "pymysql>=1.1,<2" \
        "oracledb>=2.3,<4"; \
    fi

# Copy compiled extension and build/install the JupyterLab 4 federated labextension.
COPY --from=extension-builder --chown=1000:100 /build/extension /opt/dm-extension
RUN cd /opt/dm-extension \
    && jupyter labextension build . \
    && LABEXT_DIR="$(jupyter --data-dir)/labextensions/@dm-platform/sql-workbench" \
    && mkdir -p "${LABEXT_DIR}" \
    && cp -R /opt/dm-extension/dm-platform-sql-workbench/labextension/* "${LABEXT_DIR}/"

# Disable runtime pip installs from public indexes by default in offline deployments
# and expose the managed administrator package directory on PYTHONPATH.
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/opt/dm-packages \
    ELYRA_ENABLE_PIPELINE_INFO=true

USER 1000
