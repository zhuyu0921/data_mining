#!/usr/bin/env sh
set -eu

USERS="${2:-20}"
DURATION="${4:-10}"
HUB_URL="${HUB_PUBLIC_URL:-http://localhost:8000}"

echo "==> Concurrency smoke (${USERS} concurrent workers for ${DURATION}s against ${HUB_URL})"

if ! curl -fsS "${HUB_URL}/services/dm-platform-api/health/live" >/dev/null 2>&1; then
  echo "SKIPPED: Live Compose stack not running at ${HUB_URL}. Start stack before running load-smoke."
  exit 0
fi

END_TS=$(( $(date +%s) + DURATION ))
i=1
while [ "$i" -le "${USERS}" ]; do
  (
    while [ "$(date +%s)" -lt "${END_TS}" ]; do
      curl -fsS "${HUB_URL}/services/dm-platform-api/health/live" >/dev/null
    done
  ) &
  i=$((i + 1))
done
wait
echo "Concurrency smoke completed cleanly."
