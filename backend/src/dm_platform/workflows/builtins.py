"""Deterministic built-in operators for local workflow execution and tests."""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from typing import Any

from dm_platform.workflows.spec import (
    OperatorCatalog,
    OperatorDefinition,
    PortDefinition,
)


def _op_sample_load(
    inputs: dict[str, Any], params: dict[str, Any]
) -> dict[str, Any]:
    rows = params.get("rows")
    if rows is not None:
        if not isinstance(rows, list):
            raise ValueError("rows parameter must be a list of objects")
        data = [dict(item) for item in rows]
        columns = list(data[0].keys()) if data else []
        return {"table": {"columns": columns, "rows": data}}

    resolved_path = params.get("_resolved_dataset_path")
    if resolved_path:
        path = Path(str(resolved_path))
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            data = [dict(row) for row in reader]
            columns = list(reader.fieldnames or [])
        return {"table": {"columns": columns, "rows": data}}

    if params.get("dataset_id"):
        raise ValueError("dataset_id requires a project-scoped dataset resolver")

    csv_path = params.get("csv_path")
    if csv_path:
        if not params.get("_allow_local_paths"):
            raise ValueError(
                "csv_path is not permitted in project workflow runs; use dataset_id instead"
            )
        path = Path(str(csv_path))
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            data = [dict(row) for row in reader]
            columns = list(reader.fieldnames or [])
        return {"table": {"columns": columns, "rows": data}}

    raise ValueError("sample.load requires 'rows' or 'dataset_id'")


def _compare(lhs: Any, op: str, rhs: Any) -> bool:
    if op == "eq":
        return lhs == rhs
    if op == "ne":
        return lhs != rhs
    try:
        lhs_num = float(lhs)
        rhs_num = float(rhs)
    except (TypeError, ValueError):
        return False
    if op == "gt":
        return lhs_num > rhs_num
    if op == "gte":
        return lhs_num >= rhs_num
    if op == "lt":
        return lhs_num < rhs_num
    if op == "lte":
        return lhs_num <= rhs_num
    raise ValueError(f"unsupported filter op: {op}")


def _op_sample_filter(
    inputs: dict[str, Any], params: dict[str, Any]
) -> dict[str, Any]:
    table = inputs["table"]
    column = str(params["column"])
    op = str(params.get("op", "eq"))
    value = params["value"]
    filtered = [
        row for row in table["rows"] if column in row and _compare(row[column], op, value)
    ]
    return {"table": {"columns": list(table["columns"]), "rows": filtered}}


def _op_sample_group_by(
    inputs: dict[str, Any], params: dict[str, Any]
) -> dict[str, Any]:
    table = inputs["table"]
    group_col = str(params["group_by"])
    agg_col = str(params["agg_column"])
    agg = str(params.get("agg", "sum"))
    if agg not in {"sum", "count", "avg", "min", "max"}:
        raise ValueError(f"unsupported aggregation: {agg}")

    buckets: dict[Any, list[float]] = defaultdict(list)
    counts: dict[Any, int] = defaultdict(int)
    for row in table["rows"]:
        key = row.get(group_col)
        counts[key] += 1
        if agg != "count":
            buckets[key].append(float(row[agg_col]))

    out_col = f"{agg}_{agg_col}"
    out_rows: list[dict[str, Any]] = []
    for key in sorted(counts.keys(), key=lambda v: str(v)):
        if agg == "count":
            val: Any = counts[key]
        elif agg == "sum":
            val = sum(buckets[key])
        elif agg == "avg":
            val = sum(buckets[key]) / len(buckets[key]) if buckets[key] else 0.0
        elif agg == "min":
            val = min(buckets[key])
        else:
            val = max(buckets[key])
        out_rows.append({group_col: key, out_col: val})

    return {"table": {"columns": [group_col, out_col], "rows": out_rows}}


def build_builtin_catalog() -> OperatorCatalog:
    """Return an ``OperatorCatalog`` populated with deterministic built-in operators."""
    catalog = OperatorCatalog()

    catalog.register(
        OperatorDefinition(
            id="sample.load",
            version="1.0.0",
            display_name="Load Sample Table",
            description="Load inline synthetic rows or a local CSV file.",
            inputs=[],
            outputs=[PortDefinition(name="table", data_type="table")],
            parameters={
                "type": "object",
                "properties": {
                    "rows": {"type": "array"},
                    "dataset_id": {"type": "string"},
                    "csv_path": {"type": "string"},
                },
                "required": [],
            },
        ),
        _op_sample_load,
    )

    catalog.register(
        OperatorDefinition(
            id="sample.filter",
            version="1.0.0",
            display_name="Filter Rows",
            description="Filter rows by a column comparison.",
            inputs=[PortDefinition(name="table", data_type="table", required=True)],
            outputs=[PortDefinition(name="table", data_type="table")],
            parameters={
                "type": "object",
                "properties": {
                    "column": {"type": "string"},
                    "op": {
                        "type": "string",
                        "enum": ["eq", "ne", "gt", "gte", "lt", "lte"],
                    },
                    "value": {},
                },
                "required": ["column", "value"],
            },
        ),
        _op_sample_filter,
    )

    catalog.register(
        OperatorDefinition(
            id="sample.group_by",
            version="1.0.0",
            display_name="Group & Aggregate",
            description="Group rows by a column and aggregate a numeric column.",
            inputs=[PortDefinition(name="table", data_type="table", required=True)],
            outputs=[PortDefinition(name="table", data_type="table")],
            parameters={
                "type": "object",
                "properties": {
                    "group_by": {"type": "string"},
                    "agg_column": {"type": "string"},
                    "agg": {
                        "type": "string",
                        "enum": ["sum", "count", "avg", "min", "max"],
                    },
                },
                "required": ["group_by", "agg_column"],
            },
        ),
        _op_sample_group_by,
    )

    return catalog
