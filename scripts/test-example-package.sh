#!/usr/bin/env sh
set -eu

cd "$(dirname "$0")/.."

echo "==> Verifying example algorithm package import and deterministic output"
PYTHONPATH="examples/algorithms/dm_example_ops" python3 - <<'PY'
from dm_example_ops import scale_column

out = scale_column(
    {"table": {"columns": ["region", "amount"], "rows": [{"region": "east", "amount": 10}]}},
    {"column": "amount", "factor": 2.5},
)
assert out["table"]["rows"][0]["amount"] == 25.0, out
print("Example algorithm package verified:", out["table"]["rows"])
PY
