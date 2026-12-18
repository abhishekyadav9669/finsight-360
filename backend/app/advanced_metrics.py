"""Pure, snapshot-bounded DEMO-FIN analytics. Input IDs never enter the feature matrix."""

from collections import Counter, defaultdict
from datetime import date, timedelta
from itertools import combinations
from math import sqrt
from statistics import mean
import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
from .portfolio import allocation

COLUMNS = ["loans", "funded", "on_time_pct", "outstanding"]
SEEDS = (57, 71, 103)


def profiles(rows, cutoff):
    people = defaultdict(Counter)
    for row in rows:
        loan = row["loan"]
        if not loan or loan["disbursed_date"] > cutoff:
            continue
        totals = people[row["app"]["customer_id"]]
        totals["loans"] += 1
        totals["funded"] += loan["principal"]
        principal = loan["principal"]
        for due, amount, receipts in row["dues"]:
            _, paid, _, _, completed = allocation(due, amount, receipts, cutoff)
            principal -= paid
            if due <= cutoff:
                totals["due"] += 1
                totals["on_time"] += int(completed is not None and completed <= due)
        totals["outstanding"] += max(principal, 0)
    return [
        [
            t["loans"],
            float(t["funded"]),
            100 * t["on_time"] / t["due"] if t["due"] else None,
            float(t["outstanding"]),
        ]
        for _, t in sorted(people.items(), key=lambda item: str(item[0]))
    ]


def segment(records):
    report = dict(
        customers=len(records),
        features=COLUMNS,
        missing=0,
        comparison=[],
        groups=[],
        seeds=list(SEEDS),
    )
    if len(records) < 20:
        return dict(report, reason="At least 20 funded borrowers are required.")
    x = np.array(records, dtype=float)
    if x.shape != (len(records), 4) or np.isinf(x).any():
        raise ValueError("Invalid borrower features")
    missing = np.isnan(x)
    report["missing"] = int(missing.sum())
    if missing.all(axis=0).any():
        return dict(report, reason="A feature has no observations.")
    x = np.where(missing, np.nanmedian(x, axis=0), x)
    report["constant"] = [k for k, col in zip(COLUMNS, x.T) if np.ptp(col) == 0]
    z = StandardScaler().fit_transform(x)
    distinct = len(np.unique(z, axis=0))
    best = -float("inf")
    chosen = None
    with threadpool_limits(limits=1):
        for k in range(2, min(8, distinct) + 1):
            runs = [
                KMeans(n_clusters=k, random_state=seed, n_init=6).fit_predict(z)
                for seed in SEEDS
            ]
            if any(len(np.unique(labels)) < k for labels in runs):
                continue
            stability = mean(
                float(adjusted_rand_score(a, b)) for a, b in combinations(runs, 2)
            )
            quality = mean(float(silhouette_score(z, r)) for r in runs)
            smallest = min(int(np.bincount(r).min()) for r in runs)
            eligible = smallest >= 10 and stability >= 0.75
            report["comparison"].append(
                dict(
                    k=k,
                    stability=round(stability, 4),
                    silhouette=round(quality, 4),
                    smallest=smallest,
                    eligible=eligible,
                )
            )
            if eligible and quality > best:
                best = quality
                report["selected"] = k
                chosen = runs[0]
    if chosen is None:
        return dict(
            report, reason="No stable split with at least 10 borrowers per group."
        )
    overall = x.mean(axis=0)
    for j, label in enumerate(
        sorted(set(chosen), key=lambda a: x[chosen == a, 1].mean()), 1
    ):
        group = x[chosen == label]
        center = group.mean(axis=0)
        borrowing = "Mostly single loan" if center[0] < 1.5 else "Repeat borrowing"
        funding = "above" if center[1] >= overall[1] else "below"
        report["groups"].append(
            dict(
                group=j,
                label=f"{borrowing}, {funding} average funding",
                size=len(group),
                **{k: round(float(v), 2) for k, v in zip(COLUMNS, center)},
            )
        )
    return report


def next_month(day):
    return (day.replace(day=28) + timedelta(days=4)).replace(day=1)


def series(rows, cutoff, coverage):
    counts = Counter(
        row["loan"]["disbursed_date"].replace(day=1)
        for row in rows
        if row["loan"] and row["loan"]["disbursed_date"] <= cutoff
    )
    day = coverage if coverage.day == 1 else next_month(coverage)
    history = {}
    while next_month(day) - timedelta(days=1) <= cutoff:
        history[day.isoformat()[:7]] = counts[day]
        day = next_month(day)
    return history


def forecast(history):
    report = dict(history=history, comparison=[], future=[], backtest=[])
    if len(history) < 12:
        return dict(report, reason="Need at least 12 complete months.")
    values = list(history.values())
    months = list(history)

    def estimate(past, h, method):
        if method == "Last month":
            return past[-1]
        if method == "Seasonal":
            return past[-12 + h - 1]
        return mean(past[-3:])

    methods = ["Last month", "Seasonal", "Three-month mean"]
    # Expanding origins. All candidates see exactly the same dates at every horizon.
    errors = {method: defaultdict(list) for method in methods}
    for i in range(12, len(values)):
        for h in range(1, min(3, len(values) - i) + 1):
            actual = values[i + h - 1]
            for method in methods:
                pred = estimate(values[:i], h, method)
                errors[method][h].append(actual - pred)
                report["backtest"].append(
                    dict(
                        method=method,
                        through=months[i - 1],
                        month=months[i + h - 1],
                        horizon=h,
                        actual=actual,
                        prediction=round(pred, 2),
                    )
                )
    for method in methods:
        residuals = sum(errors[method].values(), [])
        if residuals:
            report["comparison"].append(
                dict(
                    method=method,
                    n=len(residuals),
                    mae=round(mean(map(abs, residuals)), 2),
                    rmse=round(sqrt(mean(v * v for v in residuals)), 2),
                )
            )
    winner = (
        min(report["comparison"], key=lambda a: (a["mae"], a["rmse"]))["method"]
        if report["comparison"]
        else methods[0]
    )
    report["selected"] = winner
    day = date.fromisoformat(months[-1] + "-01")
    for h in range(1, 4):
        day = next_month(day)
        point = estimate(values, h, winner)
        e = errors[winner][h]
        spread = (
            float(np.quantile(np.abs(e), 0.9, method="higher")) if len(e) >= 8 else None
        )
        report["future"].append(
            dict(
                month=day.isoformat()[:7],
                estimate=round(point, 1),
                errors=len(e),
                low=max(0, round(point - spread, 1)) if spread is not None else None,
                high=round(point + spread, 1) if spread is not None else None,
            )
        )
    return report


def detect(payments, history):
    """Payments are successful allocations through as_of, sorted by timestamp and reference."""
    flags = []
    seen = set()
    positive = [r["amount"] for r in payments if r["amount"] > 0]
    fences = []
    if len(positive) >= 10 and np.ptp(positive) > 0:
        q1, q3 = np.quantile(positive, [0.25, 0.75])
        if q3 > q1:
            fences.append(("IQR", q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)))
        avg, dev = np.mean(positive), np.std(positive)
        if dev > 0:
            fences.append(("Z-score", avg - 3 * dev, avg + 3 * dev))

    def flag(ref, rule, observed, expected, severity, unit):
        flags.append(
            dict(
                reference=ref,
                rule=rule,
                observed=observed,
                expected=expected,
                severity=severity,
                unit=unit,
            )
        )

    for row in payments:
        ref, n = row["ref"], row["amount"]
        key = (row["schedule"], row["paid_at"], n)
        if key in seen:
            flag(ref, "Possible duplicate", n, "One matching receipt", "High", "INR")
        seen.add(key)
        if n <= 0 or n > row["due"]:
            flag(
                ref,
                "Amount outside installment",
                n,
                f"Above 0 through {row['due']:.2f}",
                "High",
                "INR",
            )
        for rule, low, high in fences:
            if n < low or n > high:
                flag(
                    ref,
                    rule,
                    n,
                    f"{max(low, 0):.2f} to {high:.2f}",
                    "High" if rule == "Z-score" else "Check",
                    "INR",
                )
    previous = None
    for month, n in history.items():
        if (
            previous is not None
            and previous >= 10
            and abs(n - previous) > 0.5 * previous
        ):
            flag(
                month,
                "Monthly funding shift",
                n,
                f"{previous * 0.5:g} to {previous * 1.5:g}",
                "Check",
                "loans",
            )
        previous = n
    return flags


def fixture_score():
    rows = [
        dict(ref=f"T{i}", amount=90 + i % 10, paid_at="2026-01-01", schedule=i, due=120)
        for i in range(40)
    ]
    rows.extend(
        [
            dict(rows[0], ref="copy"),
            dict(rows[1], ref="outlier", amount=9999),
            dict(rows[2], ref="zero", amount=0),
        ]
    )
    expected = {"copy", "outlier", "zero", "2026-02"}
    predicted = {r["reference"] for r in detect(rows, {"2026-01": 20, "2026-02": 60})}
    tp = len(predicted & expected)
    return dict(
        cases=len(rows) + 2,
        planted=len(expected),
        flagged=len(predicted),
        precision=tp / len(predicted) if predicted else None,
        recall=tp / len(expected),
    )
