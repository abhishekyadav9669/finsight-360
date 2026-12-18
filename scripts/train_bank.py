"""Offline pre-call experiment on UCI Bank Marketing. Never joins portfolio records."""

import json
import platform
import gzip
from pathlib import Path

import numpy as np
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier
from threadpoolctl import threadpool_limits

from scripts.audit import ROOT, digest, load_frame
from scripts.train_models import SEED, evaluate, stats

NUM = ["balance", "pdays", "previous"]
CAT = ["default", "housing", "loan", "poutcome"]
FEATURES = NUM + CAT
OUT = ROOT / "models/bank"


def source():
    manifest = json.loads((ROOT / "data/manifests/UCI-BM.json").read_text())
    raw = (ROOT / "data/raw/bank+marketing.zip").read_bytes()
    if digest(raw) != manifest["sha256"]:
        raise ValueError("Unrecognized UCI-BM archive")
    frame, sha = load_frame("UCI-BM", raw)
    if (
        sha != manifest["table_sha256"]
        or len(frame) != manifest["rows"]
        or set(frame.y) != {"yes", "no"}
    ):
        raise ValueError("UCI-BM table changed")
    return frame.drop_duplicates().reset_index(drop=True), sha


def boundaries(df):
    # bank-names.txt documents bank-full.csv in date order. Never split a contact day.
    changed = df[["month", "day"]].ne(df[["month", "day"]].shift()).any(axis=1)
    cuts = np.flatnonzero(changed)
    a, b = [int(cuts[np.argmin(abs(cuts - len(df) * ratio))]) for ratio in (0.7, 0.85)]
    if not 0 < a < b < len(df):
        raise ValueError("Insufficient distinct dates")
    return np.split(np.arange(len(df)), [a, b])


def pipeline(model):
    numeric = Pipeline(
        [("median", SimpleImputer(strategy="median")), ("scale", StandardScaler())]
    )
    return Pipeline(
        [
            (
                "prepare",
                ColumnTransformer(
                    [
                        ("numeric", numeric, NUM),
                        (
                            "categorical",
                            OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                            CAT,
                        ),
                    ]
                ),
            ),
            ("model", model),
        ]
    )


def probabilities(pipe, x):
    p = pipe.predict_proba(x)[:, 1]
    if not np.all((p >= 0) & (p <= 1)):
        raise ValueError("Invalid probability")
    return p


def freeze(fit, name):
    prep = fit.named_steps["prepare"]
    tr = prep.named_transformers_
    num = tr["numeric"]
    model = fit.named_steps["model"]
    values = dict(
        kind=name,
        features=FEATURES,
        median=num["median"].statistics_.tolist(),
        mean=num["scale"].mean_.tolist(),
        scale=num["scale"].scale_.tolist(),
        levels=[list(map(str, c)) for c in tr["categorical"].categories_],
    )
    if name == "logistic":
        values.update(
            weights=model.coef_[0].tolist(), intercept=float(model.intercept_[0])
        )
    else:
        values["trees"] = []
        for est in model.estimators_ if name == "forest" else [model]:
            t = est.tree_
            values["trees"].append(
                [
                    [
                        int(t.children_left[i]),
                        int(t.children_right[i]),
                        int(t.feature[i]),
                        float(t.threshold[i]),
                        float(t.value[i, 0, 1] / t.value[i, 0].sum()),
                    ]
                    for i in range(t.node_count)
                ]
            )
    return values


def restore(model, x):
    if list(x) != FEATURES or model["features"] != FEATURES:
        raise ValueError("Unexpected feature schema")
    raw = x[NUM].to_numpy(dtype=float)
    scaled = (np.where(np.isnan(raw), model["median"], raw) - model["mean"]) / model[
        "scale"
    ]
    matrix = np.column_stack(
        [
            scaled,
            *[
                (x[k] == level).to_numpy(dtype=float)
                for k, levels in zip(CAT, model["levels"])
                for level in levels
            ],
        ]
    )
    if model["kind"] == "logistic":
        return 1 / (1 + np.exp(-(matrix @ model["weights"] + model["intercept"])))
    out = np.zeros(len(matrix))
    for tree in model["trees"]:
        nodes = np.array(tree)
        idx = np.zeros(len(matrix), dtype=int)
        for _ in range(len(tree)):
            active = np.flatnonzero(nodes[idx, 0] != -1)
            if not len(active):
                break
            split = nodes[idx[active]]
            left = (
                matrix[active, split[:, 2].astype(int)].astype(np.float32)
                <= split[:, 3]
            )
            idx[active] = np.where(left, split[:, 0], split[:, 1]).astype(int)
        out += nodes[idx, 4]
    return out / len(model["trees"])


def train(folder=OUT):
    df, source_hash = source()
    train_idx, val, test = boundaries(df)
    x = df[FEATURES]
    y = (df.y == "yes").astype(int)
    parts = {
        k: dict(
            rows=len(i),
            positive=int(y.iloc[i].sum()),
            first_row=int(i[0]) + 1,
            last_row=int(i[-1]) + 1,
            sha256=digest(i.astype("<i8").tobytes()),
        )
        for k, i in zip(("train", "validation", "test"), (train_idx, val, test))
    }
    models = dict(
        dummy=DummyClassifier(strategy="most_frequent"),
        logistic=LogisticRegression(max_iter=1000, random_state=SEED),
        tree=DecisionTreeClassifier(
            max_depth=5, min_samples_leaf=60, random_state=SEED
        ),
        forest=RandomForestClassifier(
            n_estimators=80,
            max_depth=8,
            min_samples_leaf=30,
            random_state=SEED,
            n_jobs=1,
        ),
    )
    reports = {}
    fitted = {}
    with threadpool_limits(limits=1):
        for key, model in models.items():
            pipe = pipeline(model).fit(x.iloc[train_idx], y.iloc[train_idx])
            fitted[key] = pipe
            p = probabilities(pipe, x.iloc[val])
            grid = [
                stats(y.iloc[val], p, t / 100)
                for t in (range(5, 100, 5) if key != "dummy" else [50])
            ]
            threshold = max(grid, key=lambda r: r["f1"])["threshold"]
            reports[key] = dict(
                parameters=model.get_params(),
                tradeoff=grid,
                validation=evaluate(y.iloc[val], p, threshold),
            )
        winner = max(
            (k for k in reports if k != "dummy"),
            key=lambda k: reports[k]["validation"]["average_precision"],
        )
        for key, pipe in fitted.items():
            p = probabilities(pipe, x.iloc[test])
            reports[key]["test"] = evaluate(
                y.iloc[test], p, reports[key]["validation"]["threshold"]
            )
        payload = gzip.compress(
            json.dumps(
                freeze(fitted[winner], winner), allow_nan=False, sort_keys=True
            ).encode(),
            mtime=0,
        )
        restored = restore(json.loads(gzip.decompress(payload)), x.iloc[test])
        np.testing.assert_allclose(
            restored, probabilities(fitted[winner], x.iloc[test]), rtol=0, atol=1e-12
        )
        rng = np.random.default_rng(SEED)
        intervals = []
        for _ in range(200):
            idx = rng.integers(len(test), size=len(test))
            intervals.append(
                average_precision_score(y.iloc[test].to_numpy()[idx], restored[idx])
            )
    card = dict(
        dataset="UCI-BM",
        target="y",
        purpose="Term deposit subscription before a campaign call",
        schema=1,
        features=FEATURES,
        excluded=[k for k in df if k not in FEATURES],
        missing=df[FEATURES].isna().sum().to_dict(),
        split=parts,
        selected=winner,
        models=reports,
        sha256=digest(payload),
        table_sha256=source_hash,
        seed=SEED,
        average_precision_ci=np.quantile(intervals, [0.025, 0.975]).tolist(),
        trainer_sha256=digest(Path(__file__).read_bytes().replace(b"\r\n", b"\n")),
        versions=dict(
            python=platform.python_version(),
            sklearn=sklearn.__version__,
            numpy=np.__version__,
        ),
        limitations=[
            "Historical Portuguese marketing data. No customer ID to verify repeat contacts.",
            "Campaign composition and subscription rates vary over time.",
            "Aggregate research only. No targeting, credit assessment or contact.",
        ],
    )
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "model.json.gz").write_bytes(payload)
    (folder / "card.json").write_text(
        json.dumps(card, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf8",
    )
    return card


if __name__ == "__main__":
    result = train()
    print(result["selected"], result["split"])
    for key, item in result["models"].items():
        print(
            key,
            {
                m: round(item["test"][m], 4)
                for m in ("roc_auc", "average_precision", "f1", "brier")
            },
        )
