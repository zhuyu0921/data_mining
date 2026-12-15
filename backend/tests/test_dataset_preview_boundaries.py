from __future__ import annotations

import pytest
from fastapi import HTTPException

from dm_platform.services import dataset_preview


def sample(tmp_path, monkeypatch, content: bytes, limit: int):
    path = tmp_path / "boundary.csv"
    path.write_bytes(content)
    monkeypatch.setattr(dataset_preview, "MAX_BYTES", limit)
    return dataset_preview.preview_dataset(path, path.name)


def test_byte_limit_inside_utf8_drops_only_incomplete_record(tmp_path, monkeypatch):
    content = "name,value\nAda,1\n李明,2\n".encode()
    result = sample(tmp_path, monkeypatch, content, len(b"name,value\nAda,1\n") + 1)
    assert result.rows == [["Ada", "1"]]
    assert result.truncated is True


def test_byte_limit_inside_unquoted_record_never_returns_partial_value(tmp_path, monkeypatch):
    result = sample(tmp_path, monkeypatch, b"name,value\nAda,1\nBob,12345\n", 23)
    assert result.rows == [["Ada", "1"]]
    assert result.truncated is True


def test_byte_limit_inside_multiline_record_keeps_complete_rows(tmp_path, monkeypatch):
    result = sample(tmp_path, monkeypatch, b'name,value\nAda,1\n"Bob\nBobby",2\n', 24)
    assert result.rows == [["Ada", "1"]]
    assert result.truncated is True


def test_complete_multiline_records_and_last_row_without_newline_are_valid(tmp_path, monkeypatch):
    result = sample(tmp_path, monkeypatch, b'name,value\n"Ada\nLovelace",1\nBob,2', 1024)
    assert result.rows == [["Ada\nLovelace", "1"], ["Bob", "2"]]
    assert result.truncated is False


@pytest.mark.parametrize("content", [b'name,value\n"Ada,1', b'name,value\n\xff,1\n' + b'x' * 100])
def test_real_invalid_encoding_and_unclosed_quote_still_fail(tmp_path, monkeypatch, content):
    with pytest.raises(HTTPException) as error:
        sample(tmp_path, monkeypatch, content, 40)
    assert error.value.status_code == 422


def test_rows_outside_sample_do_not_break_valid_preview(tmp_path, monkeypatch):
    content = b"name,value\n" + b"Ada,1\n" * 100 + b'"unclosed'
    result = sample(tmp_path, monkeypatch, content, 4096)
    assert len(result.rows) == 100
    assert result.truncated is True
