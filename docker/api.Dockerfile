FROM node:22-alpine AS workbench-build

WORKDIR /workbench

COPY frontend/package.json frontend/package-lock.json ./
ARG NPM_REGISTRY=https://registry.npmjs.org
RUN npm ci --registry="${NPM_REGISTRY}" --replace-registry-host=always \
    --maxsockets=3 --foreground-scripts

COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    WORKBENCH_DIST=/app/workbench

# uv is vendored from a pinned release so installs use the committed lock file.
COPY --from=ghcr.io/astral-sh/uv:0.13.9@sha256:d3b601f0c7b118bc1753febf7c41cc80981df678445e0254284eecf84db79a7d /uv /uvx /bin/

WORKDIR /app

COPY backend/pyproject.toml backend/uv.lock backend/README.md ./
COPY backend/alembic.ini ./alembic.ini
COPY backend/alembic ./alembic
COPY backend/src ./src
COPY --from=workbench-build /workbench/dist ./workbench

# Install runtime dependencies first for layer caching, then the project itself.
RUN uv sync --locked --no-dev --no-install-project
RUN uv sync --locked --no-dev

EXPOSE 8000

CMD ["/bin/sh", "-c", ".venv/bin/alembic upgrade head && exec .venv/bin/uvicorn dm_platform.main:app --host 0.0.0.0 --port 8000"]
