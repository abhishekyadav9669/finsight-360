from datetime import date, timedelta
import gzip
import json
import pandas as pd
import pytest
from fastapi import HTTPException
from backend.app import advanced
from backend.app.advanced_metrics import (
    detect,
    fixture_score,
    forecast,
    profiles,
    segment,
    series,
)
from scripts.train_bank import boundaries, FEATURES, restore


def test_T24_cutoff():
    t = date(2026, 1, 1)
    tomorrow = t + timedelta(days=1)
    row = dict(
        app=dict(customer_id="X"),
        loan=dict(principal=500, disbursed_date=t),
        dues=[(t, 50, [(t, 30, 25), (tomorrow, 20, 15)]), (tomorrow, 55, [])],
    )
    future = dict(row, loan=dict(principal=900, disbursed_date=tomorrow))
    assert profiles([row, future], t) == [[1, 500.0, 0.0, 475.0]]
    assert profiles([row], tomorrow) == [[1, 500.0, 0.0, 460.0]]


def test_T24_edge_cases():
    assert segment([[1, 1, 1, 1]] * 5)["reason"]
    assert segment([[1, 1, 1, 1]] * 40)["reason"]
    assert segment([[1, 1, None, 1]] * 40)["reason"]
    x = [[1, 20, 100, 10]] * 18 + [[1, 100, 100, 30]] * 22
    r = segment(x)
    assert r["selected"] == 2 and r["constant"] == ["loans", "on_time_pct"]
    assert r["comparison"][0]["stability"] == 1
    assert [g["size"] for g in r["groups"]] == [18, 22]


def test_T25_backtest_no_future():
    history = series([], date(2026, 12, 1), date(2024, 12, 2))
    assert len(history) == 23 and "2026-12" not in history
    x = dict(zip(history, range(23)))
    assert forecast(dict(list(x.items())[:11]))["reason"]
    assert forecast(dict(list(x.items())[:12]))["future"][0]["low"] is None
    before = forecast(x)
    x["2026-11"] = 100000
    after = forecast(x)
    assert [r["prediction"] for r in before["backtest"]] == [
        r["prediction"] for r in after["backtest"]
    ]
    assert all(r["through"] < r["month"] for r in before["backtest"])
    assert [r["estimate"] for r in before["future"]] == [22, 22, 22]


def test_T26_truth_and_constant():
    rows = [
        dict(ref=str(i), schedule=i, paid_at="2025-04-01", amount=10, due=10)
        for i in range(30)
    ]
    assert not detect(rows, {"2025-01": 10, "2025-02": 10})
    f = fixture_score()
    assert f["precision"] == f["recall"] == 1 and f["planted"] == 4
    assert {"IQR", "Z-score"} <= {
        x["rule"]
        for x in detect(
            [dict(r, amount=i % 5 + 1) for i, r in enumerate(rows)]
            + [dict(rows[0], amount=3000)],
            {},
        )
    }


def test_T21_T22_bank_schema_and_splits():
    frame = pd.DataFrame({"month": ["may"] * 100, "day": [i // 4 for i in range(100)]})
    a, b, c = boundaries(frame)
    assert a[-1] < b[0] < b[-1] < c[0]
    assert frame.day[a[-1]] != frame.day[b[0]]
    r = advanced.bank_card()
    assert sum(s["rows"] for s in r["split"].values()) == 45211
    assert not set(FEATURES) & {"duration", "campaign", "contact", "month", "day", "y"}
    model = json.loads(
        gzip.decompress((advanced.ROOT / "models/bank/model.json.gz").read_bytes())
    )
    example = pd.DataFrame(
        [[150, -1, 0, "no", "no", "no", "unknown"]], columns=FEATURES
    )
    assert 0 <= restore(model, example)[0] <= 1
    with pytest.raises(ValueError):
        restore(model, example.assign(duration=2))
    for row in r["models"].values():
        assert sum(map(sum, row["test"]["matrix"])) == r["split"]["test"]["rows"]
        assert row["validation"]["threshold"] == row["test"]["threshold"]


def test_T22_bank_tamper(tmp_path, monkeypatch):
    import shutil

    for sub in (
        "models/bank/card.json",
        "models/bank/model.json.gz",
        "scripts/train_bank.py",
        "data/manifests/UCI-BM.json",
    ):
        dest = tmp_path / sub
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(advanced.ROOT / sub, dest)
    monkeypatch.setattr(advanced, "ROOT", tmp_path)
    assert advanced.bank_card()["schema"] == 1
    (tmp_path / "models/bank/model.json.gz").write_bytes(b"modified")
    with pytest.raises(HTTPException) as failure:
        advanced.bank_card()
    assert failure.value.status_code == 503
