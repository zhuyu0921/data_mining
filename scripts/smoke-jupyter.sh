#!/usr/bin/env sh
set -eu

HUB_URL="${HUB_PUBLIC_URL:-http://localhost:8000}"
EG_URL="${ENTERPRISE_GATEWAY_URL:-http://localhost:8888}"

echo "==> Checking JupyterHub login page at ${HUB_URL}/hub/login"
curl -fsS "${HUB_URL}/hub/login" >/dev/null

echo "==> Checking private API health via Hub proxy"
curl -fsS "${HUB_URL}/services/dm-platform-api/health/live" | grep -q '"ok"'

echo "==> Checking Enterprise Gateway kernelspecs (if reachable)"
if curl -fsS "${EG_URL}/api/kernelspecs" 2>/dev/null | grep -q "spark_python_yarn_cluster"; then
  echo "Enterprise Gateway YARN kernelspec found."
else
  echo "NOTE: Enterprise Gateway not directly exposed on host (expected in private-network Compose); verify inside network with: docker compose exec enterprise-gateway curl -fsS http://127.0.0.1:8888/api/kernelspecs"
fi

echo "Jupyter smoke checks completed."
