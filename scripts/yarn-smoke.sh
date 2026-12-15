#!/usr/bin/env sh
set -eu

PROFILE="${2:-default}"
echo "==> YARN smoke test (profile=${PROFILE})"

if [ -z "${HADOOP_CONF_DIR:-}" ] || [ ! -d "${HADOOP_CONF_DIR}" ]; then
  echo "SKIPPED: HADOOP_CONF_DIR is not configured; provide an enterprise YARN profile to submit live Spark/YARN jobs."
  exit 0
fi

if ! command -v spark-submit >/dev/null 2>&1; then
  echo "SKIPPED: spark-submit not found on PATH."
  exit 0
fi

spark-submit --master yarn --deploy-mode cluster --name dm-yarn-smoke \
  "${SPARK_HOME:-/opt/spark}/examples/src/main/python/pi.py" 10
