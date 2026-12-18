"""Compare application cohorts and loan issues with the portfolio's filters."""

from collections import defaultdict
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from .cohorts import MIN_GROUP, people
from .emi import cash, table_file
from .intake import now
from .portfolio import context, decision_as_of, eligible_loan, pct
from .reporting import clean
from .workspace import actor, client, require, wrap

router = APIRouter(
    prefix="/api/v1/analytics", dependencies=[Depends(require("portfolio"))]
)
Dimension = Literal["month", "category", "lender", "region", "source", "tenure", "rate"]
NUMERIC_AMOUNT_FIELDS = ("requested_INR", "approved_requested_INR", "disbursed_INR")


TERM_GROUPS = ("Up to 12 months", "13-24 months", "25-36 months", "Over 36 months")
RATE_GROUPS = ("Below 10%", "10% to under 15%", "15% to under 20%", "20% and above")


def contract_group(loan, dimension):
    if dimension == "tenure":
        months = loan.get("tenure_months")
        if months is None:
            return "Unknown"
        return TERM_GROUPS[sum(months > upper for upper in (12, 24, 36))]
    rate = loan.get("annual_rate")
    if rate is None:
        return "Unknown"
    return RATE_GROUPS[
        sum(rate >= lower for lower in (Decimal(".10"), Decimal(".15"), Decimal(".20")))
    ]


def breakdown(rows, start, end, dimension: Dimension, restricted):
    groups = defaultdict(lambda: ([], []))
    for row in rows:
        app = row["app"]
        loan = eligible_loan(app, row["loan"])
        issued = (
            loan["disbursed_date"] if loan and loan["disbursed_date"] <= end else None
        )
        if dimension == "lender":
            label = row["lender"] if issued else "Unassigned"
        elif dimension in ("tenure", "rate"):
            label = (
                contract_group(loan, dimension) if issued else "Not issued by cutoff"
            )
        elif dimension == "source":
            label = app.get("source") or "Unknown"
        elif dimension != "month":
            label = row[dimension] or "Unknown"

        submitted = app["application_date"]
        if start <= submitted <= end:
            group = submitted.isoformat()[:7] if dimension == "month" else label
            groups[group][0].append((row, decision_as_of(app, end), bool(issued)))
        if issued and issued >= start:
            group = issued.isoformat()[:7] if dimension == "month" else label
            groups[group][1].append(row)

    output = []
    sizes = {}
    hidden = set()
    for label, (applications, issues) in groups.items():
        cohort = [r for r, _, _ in applications]
        decided = [
            r for r, status, _ in applications if status in ("approved", "rejected")
        ]
        approved = [r for r, status, _ in applications if status == "approved"]
        funded = [r for r, _, converted in applications if converted]
        sizes[label] = len(people(cohort + issues))
        if restricted:
            distinct = [
                len(people(items))
                for items in (
                    cohort,
                    issues,
                    decided,
                    approved,
                    funded,
                    [r for r, status, _ in applications if status == "rejected"],
                    [
                        r
                        for r, status, _ in applications
                        if status not in ("approved", "rejected")
                    ],
                    [r for r, _, converted in applications if not converted],
                )
            ]
            if any(0 < n < MIN_GROUP for n in distinct):
                hidden.add(label)
                continue

        output.append(
            dict(
                group=label,
                applications=len(cohort),
                decided=len(decided),
                approved=len(approved),
                approval_rate_pct=pct(len(approved), len(decided)),
                funded_applications=len(funded),
                application_conversion_pct=pct(len(funded), len(cohort)),
                requested_INR=str(
                    cash(sum(r["app"]["requested_amount"] for r in cohort))
                ),
                approved_requested_INR=str(
                    cash(sum(r["app"]["requested_amount"] for r in approved))
                ),
                issued_loans=len(issues),
                disbursed_INR=str(cash(sum(r["loan"]["principal"] for r in issues))),
            )
        )
    if len(hidden) == 1 and output:
        complement = min(output, key=lambda row: (sizes[row["group"]], row["group"]))
        output.remove(complement)
    if dimension in ("tenure", "rate"):
        bands = TERM_GROUPS if dimension == "tenure" else RATE_GROUPS
        order = (*bands, "Unknown", "Not issued by cutoff")
        output.sort(key=lambda row: order.index(row["group"]))
    else:
        output.sort(key=lambda row: row["group"])
    return output, bool(hidden)


def view(
    dimension: Dimension = "month",
    snapshot: str | None = Query(None, pattern="^[0-9a-f]{64}$"),
    ctx=Depends(context),
    user=Depends(actor),
):
    rows, start, end, meta = ctx
    if snapshot and snapshot != meta["snapshot"]:
        raise HTTPException(409, "Snapshot changed. Refresh the dashboard.")
    values, hidden = breakdown(rows, start, end, dimension, user["role"] == "manager")
    return {**meta, "dimension": dimension, "rows": values, "hidden": hidden}


@router.get("/loan-breakdown")
def loan_breakdown(data=Depends(view)):
    return wrap(data)


@router.get("/loan-breakdown/export/{kind}")
def export_breakdown(
    kind: Literal["csv", "xlsx"],
    snapshot: str = Query(pattern="^[0-9a-f]{64}$"),
    data=Depends(view),
    user=Depends(actor),
    c=Depends(client),
):
    if not data["rows"]:
        raise HTTPException(404, "No eligible breakdown rows to export.")
    rows = [
        {
            **row,
            "group": clean(row["group"]),
            **{key: Decimal(row[key]) for key in NUMERIC_AMOUNT_FIELDS},
            "dimension": data["dimension"],
            "start": data["start"],
            "end": data["end"],
            **{key: clean(value) for key, value in data["filters"].items()},
            "snapshot": snapshot,
        }
        for row in data["rows"]
    ]
    response = table_file(rows, "Loan_breakdown", kind)
    c.finsight_app.audit.insert_one(
        dict(
            actor=user["email"],
            action="export.loan_breakdown." + kind,
            version=snapshot,
            at=now(),
        )
    )
    return response
