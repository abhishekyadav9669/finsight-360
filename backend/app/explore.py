"""Aggregate EDA endpoints with fixed, non-identifying projections."""

from typing import Literal
import numpy as np
import pandas as pd
from fastapi import Depends, HTTPException, Query
from .portfolio import router, context, actor, wrap, client
from .emi import table_file
from .intake import now

SOURCES = {
    "loans": ["principal", "rate_pct", "term_months"],
    "applications": ["requested", "term_months", "decision_days"],
    "reviewed": ["amount"],
}


def summary(s):
    values = s.dropna()
    result = dict(
        count=len(values), missing=int(s.isna().sum()), unique=int(values.nunique())
    )
    if len(values) == 0:
        return result
    q = values.quantile([0.25, 0.5, 0.75])
    modes = values.mode()
    return {
        **result,
        "min": float(values.min()),
        "max": float(values.max()),
        "mean": float(values.mean()),
        "median": float(q[0.5]),
        "mode": float(modes.iloc[0]) if len(modes) < len(values) else None,
        "q1": float(q[0.25]),
        "q3": float(q[0.75]),
        "iqr": float(q[0.75] - q[0.25]),
        "variance": float(values.var()) if len(values) > 1 else None,
        "stddev": float(values.std()) if len(values) > 1 else None,
    }


def explore(frame, columns, column, bins, method):
    series = frame[column]
    sample = series.dropna()
    counts, edges = np.histogram(sample, bins=bins)
    numeric = frame[columns]
    if method == "spearman":
        corr = numeric.corr(method="spearman")
    else:
        corr = numeric.corr()
    complete = numeric.dropna()
    points = complete.sample(n=min(5000, len(complete)), random_state=57)
    frequency = frame["category"].value_counts()
    top = frequency.head(20)
    return dict(
        rows=len(frame),
        sampled=len(points),
        fields=columns,
        stats=summary(series),
        counts=counts.tolist(),
        edges=edges.tolist(),
        categories=top.to_dict(),
        category_total=len(frequency),
        ranked_categories=[
            dict(label=str(label), count=int(n)) for label, n in top.items()
        ],
        trend=frame.groupby("month")[column].mean().dropna().to_dict(),
        corr=corr.astype(object).where(corr.notna(), None).values.tolist(),
        sample=points.to_dict("list"),
    )


@router.get("/analytics/eda")
def eda(
    dataset: Literal["loans", "applications", "reviewed"] = "loans",
    column: str = "",
    bins: int = Query(12, ge=3, le=50),
    method: Literal["pearson", "spearman"] = "pearson",
    ctx=Depends(context),
    user=Depends(actor),
    c=Depends(client),
):
    if user["role"] not in ("admin", "analyst", "risk") or (
        dataset == "reviewed" and "import" not in user["permissions"]
    ):
        raise HTTPException(403, "EDA unavailable for this role")
    columns = SOURCES[dataset]
    column = column or columns[0]
    if column not in columns:
        raise HTTPException(422, "Choose a numeric field for this dataset")
    rows, start, end, meta = ctx
    values = []
    if dataset == "reviewed":
        if any(meta["filters"].values()):
            raise HTTPException(422, "Clear portfolio filters for uploaded records")
        selected = c.finsight_app.datasets.find_one({"_id": "import-" + user["email"]})
        if selected:
            for row in c.finsight_analytics.records.find(
                {
                    "version": selected["active"],
                    "date": {"$gte": str(start), "$lte": str(end)},
                }
            ):
                values.append(
                    dict(
                        month=row["date"][:7],
                        amount=float(row["amount"].to_decimal()),
                        category=row["source"],
                    )
                )
    for r in rows:
        a = r["app"]
        loan = r["loan"]
        if dataset == "loans" and loan and start <= loan["disbursed_date"] <= end:
            values.append(
                dict(
                    month=str(loan["disbursed_date"])[:7],
                    category=r["category"],
                    principal=float(loan["principal"]),
                    rate_pct=float(loan["annual_rate"] * 100),
                    term_months=loan["tenure_months"],
                )
            )
        if dataset == "applications" and start <= a["application_date"] <= end:
            decided = a["decision_date"]
            days = (
                (decided - a["application_date"]).days
                if decided
                and decided <= end
                and a["status"] in ("approved", "rejected")
                else None
            )
            values.append(
                dict(
                    month=str(a["application_date"])[:7],
                    category=r["category"],
                    requested=float(a["requested_amount"]),
                    decision_days=days,
                    term_months=a["requested_tenure_months"],
                )
            )
    if not values:
        return wrap({"rows": 0})
    df = pd.DataFrame(values)
    df[columns] = df[columns].astype(float)
    result = explore(df, columns, column, bins, method)
    if dataset == "reviewed":
        result.update(import_version=selected["active"], start=str(start), end=str(end))
    return wrap(result)


@router.get("/analytics/reviewed/{kind}")
def reviewed_report(
    kind: Literal["csv", "xlsx"],
    version: str = Query(pattern="^[0-9a-f]{64}$"),
    ctx=Depends(context),
    user=Depends(actor),
    c=Depends(client),
):
    if user["role"] not in ("analyst", "admin") or "import" not in user["permissions"]:
        raise HTTPException(403, "Import access required")
    _, start, end, meta = ctx
    if any(meta["filters"].values()):
        raise HTTPException(422, "Clear portfolio filters for uploaded records")
    db = c.finsight_app
    active = {"_id": "import-" + user["email"], "active": version}
    if not db.datasets.find_one(active):
        raise HTTPException(409, "Refresh your published import")
    groups = c.finsight_analytics.records.aggregate(
        [
            {
                "$match": {
                    "version": version,
                    "date": {"$gte": str(start), "$lte": str(end)},
                }
            },
            {
                "$group": {
                    "_id": {"$substrBytes": ["$date", 0, 7]},
                    "rows": {"$sum": 1},
                    "total": {"$sum": "$amount"},
                    "minimum": {"$min": "$amount"},
                    "maximum": {"$max": "$amount"},
                }
            },
            {"$sort": {"_id": 1}},
        ]
    )
    rows = [
        dict(
            month=r["_id"],
            transactions=r["rows"],
            total=r["total"].to_decimal(),
            minimum=r["minimum"].to_decimal(),
            maximum=r["maximum"].to_decimal(),
            start=str(start),
            end=str(end),
            version=version,
        )
        for r in groups
    ]
    if not rows:
        raise HTTPException(404, "No transactions in the selected period")
    if not db.datasets.find_one(active):
        raise HTTPException(409, "Refresh your published import")
    result = table_file(rows, "Reviewed_transactions", kind)
    db.audit.insert_one(
        dict(
            actor=user["email"],
            action="export.reviewed." + kind,
            version=version,
            at=now(),
        )
    )
    return result
