import json
import numpy as np
import pandas as pd
import pytest
from backend.app.credit_model import FEATURES, score
from backend.app.risk import PATH, bundle, decode
from scripts.train_models import partition, pipeline, TARGET
from sklearn.linear_model import LogisticRegression


def test_T21_group_split_and_train_preprocessing():
    assert len(FEATURES) == 19 and not set(FEATURES) & {
        "ID",
        "AGE",
        "SEX",
        "EDUCATION",
        "MARRIAGE",
        TARGET,
    }
    x = pd.DataFrame({k: np.repeat(np.arange(160), 2) for k in FEATURES})
    y = x.LIMIT_BAL % 2
    first = partition(x, y)
    second = partition(x, y)
    assert all(np.array_equal(a, b) for a, b in zip(first, second))
    assert len(set.union(*(set(x.LIMIT_BAL.iloc[idx]) for idx in first))) == sum(
        len(set(x.LIMIT_BAL.iloc[idx])) for idx in first
    )
    train = x.iloc[first[0]]
    pipe = pipeline(LogisticRegression()).fit(train, y.iloc[first[0]])
    assert (
        pipe.named_steps["prepare"]
        .named_transformers_["numeric"]
        .named_steps["scale"]
        .mean_[0]
        == train.LIMIT_BAL.mean()
    )


def test_T22_artifact():
    card, model, _ = bundle()
    assert (
        sum(v["n"] for v in card["splits"].values())
        == card["source_rows"] - card["removed"]
    )
    assert card["max_probability_error"] < 1e-12
    assert card["selected"] == max(
        card["models"],
        key=lambda k: card["models"][k]["validation"]["average_precision"],
    )
    for row in card["models"].values():
        t = row["test"]
        assert np.sum(t["matrix"]) == card["splits"]["test"]["n"]
        assert 0 <= t["roc_auc"] <= 1
    assert score(model, card["sample"]) == score(model, card["sample"])
    raw = (PATH / "weights.json.gz").read_bytes()
    with pytest.raises(ValueError):
        decode(raw + b"!", json.dumps(card).encode())
    with pytest.raises(ValueError):
        decode(raw, json.dumps({**card, "features": ["ID"]}).encode())
