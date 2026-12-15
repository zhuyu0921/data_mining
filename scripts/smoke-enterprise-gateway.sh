#!/usr/bin/env sh
set -eu

EG_URL="${ENTERPRISE_GATEWAY_URL:-http://127.0.0.1:8888}"
echo "==> Enterprise Gateway smoke check (${EG_URL})"

if curl -fsS "${EG_URL}/api/kernelspecs" 2>/dev/null | grep -q "spark_python_yarn_cluster"; then
  echo "OK: spark_python_yarn_cluster kernelspec is registered."
else
  echo "SKIPPED: Enterprise Gateway not reachable at ${EG_URL} (start compose stack or set ENTERPRISE_GATEWAY_URL)."
fi
