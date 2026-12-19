"""Regression cases for file boundaries, disk-backed profiling and cleanup."""

import io
import json
from decimal import Decimal
import pytest
from fastapi import HTTPException
from backend.app.intake import FIELDS, analyze, ingest, iter_rows


def test_json_crosses_chunk_and_preserves_decimal_text():
    row = dict(zip(FIELDS, ["X0", "C0", "2026-12-01", "22.50", "web", "Z0"]))
    payload = json.dumps([row] * 650).encode()
    assert len(payload) > 65536
    result, sample = analyze(iter_rows(io.BytesIO(payload), ".json"), {"C0"})
    assert result["accepted"] == 1 and result["issues"]["duplicate_id"] == 649
    assert len(sample) == 100 and result["quantiles"]["0.5"] == 22.5
    for bad in (payload + b"x", payload[:-1], payload[:-1] + b",]"):
        with pytest.raises(ValueError):
            list(iter_rows(io.BytesIO(bad), ".json"))


def test_stream_upload_limit_and_failed_file_cleanup(tmp_path):
    class Bounded(io.BytesIO):
        def read(self, n=-1):
            assert 0 < n <= 256 * 1024
            return super().read(n)

    with pytest.raises(HTTPException) as e:
        ingest(
            None, tmp_path, "analyst", "test.csv", Bounded(b"a" * 300000), limit=280000
        )
    assert e.value.status_code == 413 and list(tmp_path.iterdir()) == []
    with pytest.raises(HTTPException) as e:
        ingest(None, tmp_path, "analyst", "test.csv", Bounded(b"bad headers"))
    assert e.value.status_code == 422 and list(tmp_path.iterdir()) == []


def test_only_well_formed_locale_values_normalized():
    def row(i, date, amount):
        return dict(zip(FIELDS, [str(i), "C0", date, amount, "APP", str(i)]))

    inputs = [
        row(1, "01/02/2024", "12,34,567.89"),
        row(2, "29/02/2024", "1,234,567.00"),
        row(3, "29/02/2025", "123"),
        row(4, "01/01/2026", "1,23"),
        row(5, "2026-01-01", "-1,000.50"),
    ]
    saved = []
    profile, _ = analyze(
        inputs,
        {"C0"},
        True,
        day_first=True,
        grouped=True,
        publish_rows=lambda _, rows: saved.extend(rows),
    )
    assert profile["accepted"] == 2 and profile["issues"] == {
        "invalid_date": 1,
        "invalid_amount": 1,
        "negative": 1,
    }
    assert saved[0]["date"] == "2024-02-01" and saved[0][
        "amount"
    ].to_decimal() == Decimal("1234567.89")


@pytest.mark.parametrize("ext", [".json", ".xlsx"])
def test_receipt_mapping_preserves_id_and_customer(ext):
    from openpyxl import Workbook

    mapping = ["receipt", "client", "day", "total", "channel"]
    row = dict(zip(reversed(mapping), ["branch", "12.25", "2026-01-01", "C0", "R1"]))
    if ext == ".json":
        stream = io.BytesIO(json.dumps([row]).encode())
    else:
        book = Workbook()
        book.active.append(list(row))
        book.active.append(list(row.values()))
        stream = io.BytesIO()
        book.save(stream)
        book.close()
        stream.seek(0)
    assert list(iter_rows(stream, ext, mapping, "receipt-v1")) == [
        dict(
            external_id="R1",
            customer_id="C0",
            date="2026-01-01",
            amount="12.25",
            source="branch",
            event_key="R1",
        )
    ]
