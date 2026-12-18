from collections import Counter
from datetime import date
from math import log
from fastapi import APIRouter, Depends, HTTPException
from scripts.complaints import grouped, PRODUCTS
from .marketing import client, access, download, matrix, wrap

router = APIRouter(prefix="/api/v1/marketing")


def aggregate(
    start: date = date(2025, 12, 2),
    end: date = date(2026, 12, 1),
    product: str = "all",
    c=Depends(client),
    user=Depends(access),
):
    if start > end or end > date(2026, 12, 1) or product not in [*PRODUCTS, "all"]:
        raise HTTPException(422, "Check product and dates, ending by 2026-12-01")
    db = c.finsight_research
    version = db.datasets.find_one({"_id": "complaints"})["active"]
    q = {"version": version, "day": {"$gte": str(start), "$lte": str(end)}}
    if product != "all":
        q["product"] = product
    rows = list(db.complaints.find(q))
    terms = Counter(term for r in rows for term in r["terms"])
    rankings = [
        dict(
            term=t,
            documents=n,
            score=round(n / len(rows) * (1 + log((1 + len(rows)) / (1 + n))), 4),
        )
        for t, n in terms.most_common()
    ]
    counts = {
        key: dict(Counter(r[key] for r in rows).most_common())
        for key in ["issue", "response", "product"]
    }
    table = grouped(rows)
    return dict(
        version=version,
        start=str(start),
        end=str(end),
        filter=product,
        sample=len(rows),
        terms=rankings,
        timeline=[dict(zip(table[0], row)) for row in table[1:]],
        **counts,
    )


@router.get("/complaints")
def complaints(data=Depends(aggregate)):
    return wrap(data)


@router.get("/complaints/export")
def complaints_export(data=Depends(aggregate), c=Depends(client), user=Depends(access)):
    return download(
        c,
        user,
        "complaints",
        {
            "summary": [
                ["Synthetic sample", "Not representative of customer experience"],
                *[
                    [k, data[k]]
                    for k in ("version", "start", "end", "filter", "sample")
                ],
            ],
            "counts": matrix(data["timeline"]),
            "terms": matrix(data["terms"]),
        },
    )
