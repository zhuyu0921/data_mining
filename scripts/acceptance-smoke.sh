#!/usr/bin/env sh
set -eu

cd "$(dirname "$0")/.."

echo "=== Data Mining Platform Acceptance Smoke ==="

echo "==> 1. Backend unit & API integration tests"
(cd backend && uv run --locked pytest -q)

echo "==> 2. Backend lint (Ruff)"
(cd backend && uv run --locked ruff check src tests)

echo "==> 3. Frontend extension tests, typecheck, and build"
(cd jupyterlab/extension && npm ci && npm test -- --run && npm run typecheck && npm run build)

echo "==> 4. Standalone workbench tests, typecheck, and build"
(cd frontend && npm ci && npm test -- --run && npm run typecheck && npm run build)

echo "==> 5. Synthetic example workflow execution (local, no internet)"
(cd backend && uv run --locked python - <<'PY'
import json, tempfile
from pathlib import Path
from dm_platform.services.storage import StorageService
from dm_platform.workflows.runner import WorkflowRunner
from dm_platform.workflows.spec import WorkflowSpec

spec_data = json.loads(Path("../examples/pipelines/sales_model.workflow.json").read_text())
spec_data["nodes"][0]["parameters"]["csv_path"] = str(Path("../examples/data/sales.csv").resolve())
spec = WorkflowSpec.model_validate(spec_data)
with tempfile.TemporaryDirectory() as tmp:
    record = WorkflowRunner(storage=StorageService(root=tmp), allow_local_paths=True).run(
        spec, project_id="acceptance-proj", user_id="acceptance-user"
    )
    assert record.status == "succeeded", record.error
    summary = record.node_results["group"].summary["table"]
    assert summary["row_count"] == 4, summary
    print("Synthetic workflow verified:", summary["rows_preview"])
PY
)

echo "==> 6. Example algorithm package verification"
./scripts/test-example-package.sh

echo "==> 7. Enterprise-only checks"
if [ -z "${HADOOP_CONF_DIR:-}" ]; then
  echo "SKIPPED (enterprise): Spark/YARN & HDFS live checks require HADOOP_CONF_DIR and enterprise profiles."
else
  ./scripts/yarn-smoke.sh --profile enterprise
fi

echo "=== Acceptance Smoke PASSED ==="
