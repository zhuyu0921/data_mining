"""Bounded CSV and TSV dataset sampling for the workbench."""

from __future__ import annotations

import codecs
import csv
import io
import os
from pathlib import Path

from fastapi import HTTPException

from dm_platform.schemas.workbench import DatasetPreview, PreviewField

MAX_BYTES = 1024 * 1024
MAX_ROWS = 100
MAX_COLUMNS = 200
MAX_FIELD_CHARS = 65_536


def _infer_type(values: list[str]) -> str:
    present = [value.strip() for value in values if value.strip()]
    if not present:
        return "empty"
    if all(value.lower() in {"true", "false"} for value in present):
        return "boolean"
    try:
        for value in present:
            float(value)
    except ValueError:
        return "string"
    return "number"


def preview_dataset(path: Path, filename: str) -> DatasetPreview:
    suffix = Path(filename).suffix.lower()
    if suffix not in {".csv", ".tsv"}:
        raise HTTPException(status_code=415, detail="only CSV and TSV datasets can be previewed")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="dataset content not found")

    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES)
        truncated = os.fstat(handle.fileno()).st_size > len(raw)
    try:
        # A byte boundary may bisect a UTF-8 character or a CSV record. Only
        # complete records belong in a sample; invalid interior bytes still fail.
        text = codecs.getincrementaldecoder("utf-8-sig")().decode(raw, final=not truncated)
        if truncated:
            text = text[: max(text.rfind("\n"), text.rfind("\r")) + 1]
        stream = io.StringIO(text, newline="")
        reader = csv.reader(
            stream, delimiter="\t" if suffix == ".tsv" else ",", strict=True
        )
        headers = next(reader, None)
        if headers is None or not headers or any(not header.strip() for header in headers):
            raise ValueError("table must have non-empty headers")
        if len(headers) > MAX_COLUMNS:
            raise ValueError("table exceeds the 200-column preview limit")
        if any(len(header) > MAX_FIELD_CHARS for header in headers):
            raise ValueError("header exceeds the 65536-character preview limit")
        if len(set(headers)) != len(headers):
            raise ValueError("table headers must be unique")

        rows: list[list[str]] = []
        while len(rows) < MAX_ROWS:
            try:
                row = next(reader, None)
            except csv.Error as exc:
                # A quoted multiline record can cross the byte boundary even
                # after trimming to a physical line ending.
                if truncated and str(exc) == "unexpected end of data":
                    break
                raise
            if row is None:
                break
            if len(row) != len(headers):
                raise ValueError("row has a different number of fields than the header")
            if any(len(value) > MAX_FIELD_CHARS for value in row):
                raise ValueError("field exceeds the 65536-character preview limit")
            rows.append(row)
        truncated = truncated or stream.tell() < len(text)
    except (UnicodeDecodeError, csv.Error, StopIteration, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"invalid delimited file: {exc}") from exc

    fields = []
    for index, name in enumerate(headers):
        values = [row[index] for row in rows]
        missing = sum(not value.strip() for value in values)
        fields.append(
            PreviewField(
                name=name,
                type=_infer_type(values),
                missing_count=missing,
                missing_ratio=missing / len(values) if values else 0.0,
            )
        )
    return DatasetPreview(
        columns=headers,
        rows=rows,
        sampled_rows=len(rows),
        truncated=truncated,
        fields=fields,
    )
