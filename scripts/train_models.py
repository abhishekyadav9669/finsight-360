"""Train the UCI research experiment, then verify exported probabilities."""

import gzip, json, platform, subprocess
from pathlib import Path
import numpy as np
import pandas as pd
import sklearn
from sklearn.calibration import calibration_curve
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier
from threadpoolctl import threadpool_limits
from scripts.audit import ROOT, digest, load_frame, SOURCES
from backend.app.credit_model import FEATURES, NUMERIC, STATUS, score

SEED = 57
TARGET = SOURCES["UCI-CC"][3]
OUT = ROOT / "models/credit"


def partition(x, y):
    groups = pd.util.hash_pandas_object(x, index=False).to_numpy()
    splitter = StratifiedGroupKFold(20, shuffle=True, random_state=SEED)
    folds = [idx for _, idx in splitter.split(x, y, groups)]
    parts = [np.sort(np.concatenate(f)) for f in (folds[:14], folds[14:17], folds[17:])]
    assert len(set(np.concatenate(parts))) == len(y)
    assert sum(len(set(groups[g])) for g in parts) == len(set(groups))
    return parts


def pipeline(estimator):
    numeric = Pipeline(
        [("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())]
    )
    transform = ColumnTransformer(
        [
            ("numeric", numeric, NUMERIC),
            (
                "status",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                STATUS,
            ),
        ]
    )
    return Pipeline([("prepare", transform), ("classifier", estimator)])


def stats(y, p, threshold):
    pred = p >= threshold
    return dict(
        threshold=float(threshold),
        precision=float(precision_score(y, pred, zero_division=0)),
        recall=float(recall_score(y, pred, zero_division=0)),
        f1=float(f1_score(y, pred, zero_division=0)),
    )


def evaluate(y, p, t):
    observed, estimated = calibration_curve(y, p, n_bins=10, strategy="quantile")
    return dict(
        **stats(y, p, t),
        accuracy=float(accuracy_score(y, p >= t)),
        matrix=confusion_matrix(y, p >= t, labels=[0, 1]).tolist(),
        roc_auc=float(roc_auc_score(y, p)),
        average_precision=float(average_precision_score(y, p)),
        brier=float(brier_score_loss(y, p)),
        calibration=dict(observed=observed.tolist(), estimated=estimated.tolist()),
        support=len(y),
        positive=int(y.sum()),
    )


def export(pipe, name):
    tr = pipe.named_steps["prepare"].named_transformers_
    scale = tr["numeric"].named_steps["scale"]
    model = dict(
        kind=name,
        mean=scale.mean_.tolist(),
        scale=scale.scale_.tolist(),
        levels={k: list(map(int, v)) for k, v in zip(STATUS, tr["status"].categories_)},
    )
    clf = pipe.named_steps["classifier"]
    if name == "logistic":
        model.update(weights=clf.coef_[0].tolist(), intercept=float(clf.intercept_[0]))
    else:
        model["trees"] = []
        for estimator in clf.estimators_ if name == "forest" else [clf]:
            t = estimator.tree_
            nodes = []
            for i in range(t.node_count):
                if t.children_left[i] == -1:
                    nodes.append([-1, float(t.value[i, 0, 1] / t.value[i, 0].sum())])
                else:
                    nodes.append(
                        [
                            int(t.children_left[i]),
                            int(t.children_right[i]),
                            int(t.feature[i]),
                            float(t.threshold[i]),
                        ]
                    )
            model["trees"].append(nodes)
    return model


def run():
    manifest = json.loads((ROOT / "data/manifests/UCI-CC.json").read_text())
    blob = (ROOT / "data/raw" / Path(SOURCES["UCI-CC"][0]).name).read_bytes()
    if digest(blob) != manifest["sha256"]:
        raise ValueError("UCI archive checksum mismatch")
    raw, content = load_frame("UCI-CC", blob)
    assert content == manifest["table_sha256"] and len(raw) == 30000
    frame = raw.drop_duplicates(subset=[k for k in raw if k != "ID"]).reset_index(
        drop=True
    )
    x = frame[FEATURES].astype(int)
    y = frame[TARGET].astype(int)
    assert set(y) == {0, 1} and not frame.isna().any().any()
    parts = partition(x, y)
    a, b, c = parts
    splits = {
        key: dict(
            n=len(idx),
            positive=int(y.iloc[idx].sum()),
            sha256=digest(idx.astype("<i8").tobytes()),
        )
        for key, idx in zip(["train", "validation", "test"], parts)
    }
    print("Split", [(k, v["n"], v["positive"]) for k, v in splits.items()], flush=True)
    estimators = dict(
        dummy=DummyClassifier(strategy="most_frequent"),
        logistic=LogisticRegression(max_iter=1000, random_state=SEED),
        tree=DecisionTreeClassifier(
            max_depth=5, min_samples_leaf=60, random_state=SEED
        ),
        forest=RandomForestClassifier(
            n_estimators=96,
            max_depth=10,
            min_samples_leaf=15,
            n_jobs=1,
            random_state=SEED,
        ),
    )
    models = {}
    fitted = {}
    for name, est in estimators.items():
        pipe = pipeline(est).fit(x.iloc[a], y.iloc[a])
        fitted[name] = pipe
        p = pipe.predict_proba(x.iloc[b])[:, 1]
        curve = [stats(y.iloc[b], p, i / 100) for i in range(5, 96, 5)]
        t = (
            0.5
            if name == "dummy"
            else max(curve, key=lambda row: (row["f1"], row["precision"]))["threshold"]
        )
        models[name] = dict(
            params=est.get_params(),
            validation=evaluate(y.iloc[b], p, t),
            tradeoff=curve,
        )
    # Lock selection before any holdout inference.
    selected = max(
        (n for n in models if n != "dummy"),
        key=lambda n: models[n]["validation"]["average_precision"],
    )
    print("Validation winner", selected, flush=True)
    pipe = fitted[selected]
    for name, m in models.items():
        p = fitted[name].predict_proba(x.iloc[c])[:, 1]
        m["test"] = evaluate(y.iloc[c], p, m["validation"]["threshold"])
        print(
            name,
            {
                k: round(m["test"][k], 4)
                for k in ("roc_auc", "average_precision", "f1", "brier")
            },
            flush=True,
        )
    exported = export(pipe, selected)
    p = pipe.predict_proba(x.iloc[c])[:, 1]
    restored = np.array([score(exported, r) for r in x.iloc[c].to_dict("records")])
    np.testing.assert_allclose(p, restored, atol=1e-12, rtol=0)
    rng = np.random.default_rng(SEED)
    base = models[selected]["validation"]["average_precision"]
    importance = {}
    for key in FEATURES:
        perm = x.iloc[b].copy()
        perm[key] = rng.permutation(perm[key].values)
        importance[key] = float(
            base - average_precision_score(y.iloc[b], pipe.predict_proba(perm)[:, 1])
        )
    intervals = []
    for _ in range(200):
        idx = rng.integers(0, len(c), len(c))
        intervals.append(roc_auc_score(y.to_numpy()[c][idx], p[idx]))
    audit = []
    for label, mask in [
        ("Under 35", frame.AGE.iloc[c] < 35),
        ("35 to 49", frame.AGE.iloc[c].between(35, 49)),
        ("50 and over", frame.AGE.iloc[c] >= 50),
    ]:
        group = y.iloc[c][mask]
        if len(group) >= 100 and min(group.sum(), len(group) - group.sum()) >= 30:
            matrix = confusion_matrix(
                group, p[mask] >= models[selected]["test"]["threshold"], labels=[0, 1]
            )
            tn, fp, fn, tp = matrix.ravel()
            audit.append(
                dict(
                    group=label,
                    n=len(group),
                    recall=float(tp / (tp + fn)),
                    false_positive_rate=float(fp / (fp + tn)),
                )
            )
    bounds = {k: [int(x.iloc[a][k].min()), int(x.iloc[a][k].max())] for k in NUMERIC}
    sample = {k: int(x.iloc[a][k].median()) for k in FEATURES}
    params = gzip.compress(
        json.dumps(exported, allow_nan=False, separators=(",", ":")).encode(), mtime=0
    )
    code = digest(
        Path(__file__).read_bytes()
        + (ROOT / "backend/app/credit_model.py").read_bytes()
    )
    commit = (
        subprocess.check_output(
            [
                "git",
                "log",
                "-1",
                "--format=%H",
                "--",
                "scripts/train_models.py",
                "backend/app/credit_model.py",
            ],
            cwd=ROOT,
            text=True,
        ).strip()
        if (ROOT / ".git").exists()
        else "source-archive"
    )
    card = dict(
        family="UCI-CC",
        version="cc-" + digest(params)[:12],
        seed=SEED,
        sha256=digest(params),
        source_sha256=manifest["sha256"],
        doi=manifest["doi"],
        commit=commit,
        code_sha256=code,
        source_rows=len(raw),
        removed=len(raw) - len(frame),
        splits=splits,
        packages=dict(
            python=platform.python_version(),
            numpy=np.__version__,
            pandas=pd.__version__,
            sklearn=sklearn.__version__,
        ),
        features=FEATURES,
        bounds=bounds,
        levels=exported["levels"],
        sample=sample,
        models=models,
        selected=selected,
        importance=sorted(importance.items(), key=lambda item: -item[1]),
        audit=audit,
        auc_interval=np.percentile(intervals, [2.5, 97.5]).tolist(),
        max_probability_error=float(abs(p - restored).max()),
        target=TARGET,
        warning="Educational research only. Never use this score for loan eligibility or approval.",
        limitations="Taiwan, April to September 2005, NT dollars. Historical selection and proxy bias are possible. No external validation or transfer to Indian loans. Permutation importance measures model sensitivity, not cause.",
    )
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT / "weights.json.gz").write_bytes(params)
    (OUT / "card.json").write_text(
        json.dumps(card, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        run()
