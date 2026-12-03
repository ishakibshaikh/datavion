"""The streaming VALUES subset drops values while preserving subsequent schema."""

import gzip
from hashlib import sha256

import pytest

from backend.insert_stream import InsertValues
from backend.errors import ImportRejected


@pytest.mark.parametrize(("dialect", "compressed"), [("postgresql", False), ("mysql", True)])
def test_large_insert_values_upload(client, dialect, compressed):
    row = ("('é;" + "x" * 4000 + "''quoted')").encode()
    count = 2300
    raw = (b"CREATE TABLE inventory(id text);\r\nINSERT INTO inventory VALUES "
           + (row + b",\r\n") * (count - 1) + row
           + b";\r\nCREATE VIEW remainder AS SELECT id FROM inventory;\r\n")
    assert len(raw) > 8 << 20
    body = gzip.compress(raw) if compressed else raw
    response = client.post("/api/import", params={"dialect": dialect},
                           files={"file": ("large.sql.gz" if compressed else "large.sql", body)})
    assert response.status_code == 200, response.text[:1000]
    result = response.json()
    assert result["source_document"]["id"] == sha256(raw).hexdigest()
    view = next(item for item in result["objects"] if item["kind"] == "view")
    span = view["evidence"]["span"]
    assert span["start_offset"] == raw.decode().index("CREATE VIEW")
    assert span["start_line"] == count + 2
    assert span["start_column"] == 1
    assert "x" * 200 not in response.text


@pytest.mark.parametrize("chunk_size", [1, 2, 3, 5])
def test_insert_quoted_values_across_boundaries(chunk_size):
    values = r"""('food; \'still data', "more ""data"""),(-1.2e-2,NULL);"""
    state = InsertValues(mysql=True)
    for offset in range(0, len(values), chunk_size):
        end = state.feed(values[offset:offset + chunk_size])
        if end is not None:
            assert offset + end == len(values) - 1
            break
    else:
        pytest.fail("final semicolon was not recognized")


@pytest.mark.parametrize("text", ["(SELECT x);", "(1) ON CONFLICT DO NOTHING;", "(1,,2);"])
def test_unsupported_values_cannot_hide_additional_sql(text):
    with pytest.raises(ImportRejected, match="streamed INSERT"):
        InsertValues(mysql=False).feed(text)
