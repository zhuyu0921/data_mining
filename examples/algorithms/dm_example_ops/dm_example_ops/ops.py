"""Deterministic numeric scaling operator for example workflows and notebooks."""

from __future__ import annotations

from typing import Any


def scale_column(
    inputs: dict[str, Any], params: dict[str, Any]
) -> dict[str, Any]:
    """Multiply a numeric column by a constant factor."""
    table = inputs["table"]
    column = str(params["column"])
    factor = float(params.get("factor", 1.0))
    scaled_rows = []
    for row in table["rows"]:
        new_row = dict(row)
        if column in new_row and new_row[column] is not None:
            new_row[column] = float(new_row[column]) * factor
        scaled_rows.append(new_row)
    return {"table": {"columns": list(table["columns"]), "rows": scaled_rows}}
