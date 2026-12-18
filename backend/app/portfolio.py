"""Read-only snapshot projections. Each loan appears once regardless of installments."""

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal as D
from functools import lru_cache
from threading import Lock
from typing import Literal

from bson import Decimal128
from fastapi import APIRouter, Depends, HTTPException, Query, Request
import pandas as pd
from .emi import cash, table_file
from . import cohorts
from .workspace import actor, client, require, wrap
from .intake import now

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require("portfolio"))])
BANDS = ["Current", "1–30", "31–60", "61–89", "90+"]
REGISTRY = [
    ("M01", "Disbursed", "INR", "Principal issued during the selected period"),
    ("M02", "Applications", "count", "Applications submitted during the period"),
    ("M03", "Approval rate", "%", "Approved / decided applications from this cohort"),
    ("M04", "Average loan", "INR", "Disbursed principal / issued loans"),
    (
        "M05",
        "Outstanding principal",
        "INR",
        "Issued principal minus successful principal allocations through cutoff",
    ),
    ("M06", "On-time rate", "%", "Paid in full on time / installments due in period"),
    (
        "M07",
        "Collection rate",
        "%",
        "Capped payments on dues / scheduled amount in period",
    ),
    (
        "M08",
        "Overdue balance",
        "INR",
        "Unpaid scheduled dues strictly before cutoff, including interest",
    ),
    (
        "M09",
        "90+ day proxy",
        "%",
        "Loans currently 90+ days late / loans with first due at least 90 days ago",
    ),
    (
        "M10",
        "Disbursal growth",
        "%",
        "Change relative to the preceding period of equal length",
    ),
    ("M11", "Active loans", "count", "Loans with principal remaining at cutoff"),
]


def normalized(x):
    if isinstance(x, Decimal128):
        return x.to_decimal()
    if isinstance(x, datetime):
        return x.date()
    return x


def indexed_loans(rows):
    loans = {}
    for loan in rows:
        if loan["status"] in ("cancelled", "reversed"):
            continue
        if loan.get("currency") != "INR":
            raise ValueError("Portfolio requires INR amounts")
        key = loan["application_id"]
        if key in loans:
            raise ValueError("Multiple funded loans for one application")
        loans[key] = loan
    return loans


def eligible_loan(app, loan):
    if (
        loan
        and app["status"] == "approved"
        and app["decision_date"]
        and app["application_date"] <= app["decision_date"] <= loan["disbursed_date"]
    ):
        return loan
    return None


def successful_payments(rows):
    payments = defaultdict(list)
    unique = set()
    for r in rows:
        if r["external_id"] in unique:
            raise ValueError("Duplicate allocation")
        unique.add(r["external_id"])
        if r["payment_status"] == "success":
            payments[r["schedule_id"]].append(
                (r["paid_at"], D(r["amount"]), D(r["principal_paid"]))
            )
    return payments


@lru_cache(maxsize=2)
def load(c, version):
    db = c.finsight_finance

    def table(name, fields=None):
        with (
            db[name]
            .find({"version": version}, fields or {"version": 0})
            .batch_size(3000) as cursor
        ):
            for row in cursor:
                yield {k: normalized(v) for k, v in row.items()}

    customers = {
        r["_id"]: (
            r["region"],
            *cohorts.bands(r.get("income_monthly"), r.get("existing_monthly_debt")),
        )
        for r in table(
            "customers", {"region": 1, "income_monthly": 1, "existing_monthly_debt": 1}
        )
    }
    products = {r["_id"]: r["category"] for r in table("loan_products")}
    lenders = {r["_id"]: r["display_label"] for r in table("lenders")}
    loans = indexed_loans(table("loans"))
    # Preserve decimal precision using the exact decimal string. Avoid materializing
    # unused interest fields, schedule references and metadata for each installment.
    receipts = {
        "_id": 0,
        "schedule_id": 1,
        "external_id": 1,
        "payment_status": 1,
        "paid_at": 1,
        "amount": {"$toString": "$amount"},
        "principal_paid": {"$toString": "$principal_paid"},
    }
    payments = successful_payments(table("repayments", receipts))
    dues = defaultdict(list)
    fields = {"loan_id": 1, "due_date": 1, "total_due": {"$toString": "$total_due"}}
    for r in table("repayment_schedules", fields):
        dues[r["loan_id"]].append(
            (r["due_date"], D(r["total_due"]), sorted(payments.pop(r["_id"], ())))
        )
    rows = []
    for a in table("loan_applications"):
        if a["decision_date"] and a["decision_date"] < a["application_date"]:
            a["decision_date"] = None
        loan = eligible_loan(a, loans.get(a["_id"]))
        rows.append(
            dict(
                app=a,
                loan=loan,
                region=customers[a["customer_id"]][0],
                income_band=customers[a["customer_id"]][1],
                debt_band=customers[a["customer_id"]][2],
                category=products[a["product_id"]],
                lender=(lenders.get(loan.get("lender_id")) or "Unknown")
                if loan
                else None,
                dues=sorted(dues[loan["_id"]]) if loan else [],
            )
        )
    return rows


def allocation(due, total, receipts, cutoff):
    amount = principal = D(0)
    completed = None
    for day, paid, part in receipts:
        if day > cutoff:
            continue
        amount += paid
        principal += part
        if completed is None and amount >= total:
            completed = day
    remaining = max(D(0), total - amount)
    dpd = max(0, (cutoff - due).days) if remaining else 0
    return min(amount, total), principal, remaining, dpd, completed


def band(days):
    return BANDS[
        0
        if days == 0
        else 1
        if days <= 30
        else 2
        if days <= 60
        else 3
        if days < 90
        else 4
    ]


def pct(n, d):
    return round(float(n) * 100 / float(d), 2) if d else None


def decision_as_of(application, end):
    decision = application["decision_date"]
    if decision and application["application_date"] <= decision <= end:
        return application["status"]
    return "pending"


def compute(rows, start, end):
    status = Counter()
    aging = Counter(dict.fromkeys(BANDS, 0))
    amounts = Counter()
    mix = Counter()
    shares = Counter()
    borrowers = Counter()
    month = defaultdict(Counter)
    latency = []
    totals = Counter()
    for r in rows:
        a = r["app"]
        loan = eligible_loan(a, r["loan"])
        if start <= a["application_date"] <= end:
            decision = a["decision_date"]
            state = decision_as_of(a, end)
            status[state] += 1
            totals["requested"] += a["requested_amount"]
            if state in ("approved", "rejected"):
                latency.append((decision - a["application_date"]).days)
            if state == "approved":
                totals["approved_requested"] += a["requested_amount"]
            if loan and loan["disbursed_date"] <= end:
                totals["converted"] += 1
            month[a["application_date"].isoformat()[:7]]["applications"] += 1
        if not loan or loan["disbursed_date"] > end:
            continue
        issued = loan["disbursed_date"]
        principal = loan["principal"]
        borrowers[a["customer_id"]] += 1
        if issued >= start:
            mix[r["category"]] += principal
            shares[r["lender"]] += principal
            month[issued.isoformat()[:7]]["disbursed"] += principal
            totals["loans"] += 1
            totals["issued"] += principal
        dpd = 0
        unpaid = D(0)
        outstanding = principal
        for due, full, receipts in r["dues"]:
            paid, principal_paid, remaining, days, completed = allocation(
                due, full, receipts, end
            )
            outstanding -= principal_paid
            totals["remaining"] += remaining
            if due > end:
                continue
            if due >= start:
                m = month[due.isoformat()[:7]]
                m["scheduled"] += full
                m["collected"] += paid
                totals["due_count"] += 1
                totals["scheduled"] += full
                totals["collected"] += paid
                if completed and completed <= due:
                    totals["on_time"] += 1
                elif completed:
                    totals["late"] += 1
            if days:
                unpaid += remaining
                dpd = max(dpd, days)
        if r["dues"] and (end - r["dues"][0][0]).days >= 90:
            totals["matured"] += 1
            totals["proxy"] += int(dpd >= 90)
        totals["active"] += int(outstanding > 0)
        totals["outstanding"] += outstanding
        totals["overdue"] += unpaid
        aging[band(dpd)] += 1
        amounts[band(dpd)] += unpaid
    t = totals
    apps = sum(status.values())
    decided = status["approved"] + status["rejected"]
    nums = [
        (t["issued"], None),
        (apps, None),
        (status["approved"], decided),
        (t["issued"], t["loans"]),
        (t["outstanding"], None),
        (t["on_time"], t["due_count"]),
        (t["collected"], t["scheduled"]),
        (t["overdue"], None),
        (t["proxy"], t["matured"]),
        (None, None),
        (t["active"], None),
    ]
    metrics = {}
    for (key, label, unit, definition), (n, d) in zip(REGISTRY, nums):
        if key == "M10":
            continue
        val = pct(n, d) if unit == "%" else n
        if key == "M04":
            val = cash(D(n) / d) if d else None
        metrics[key] = dict(
            value=str(val) if val is not None else None,
            n=str(n),
            d=str(d) if d is not None else None,
        )
    monthly = []
    cur = start.replace(day=1)
    while cur <= end:
        k = cur.isoformat()[:7]
        m = month[k]
        monthly.append(
            dict(
                month=k,
                applications=m["applications"],
                disbursed=str(cash(m["disbursed"])),
                scheduled=str(cash(m["scheduled"])),
                collected=str(cash(m["collected"])),
            )
        )
        cur = (cur + timedelta(days=32)).replace(day=1)
    return dict(
        metrics=metrics,
        monthly=monthly,
        status=dict(status),
        aging=[
            dict(band=k, accounts=aging[k], overdue=str(cash(amounts[k])))
            for k in BANDS
        ],
        mix={k: str(cash(v)) for k, v in mix.items()},
        requested=str(cash(t["requested"])),
        approved_requested=str(cash(t["approved_requested"])),
        conversion=pct(t["converted"], apps),
        latency=[float(pd.Series(latency).quantile(q)) for q in (0.5, 0.9)]
        if latency
        else [],
        lenders=[
            dict(name=k, amount=str(cash(v)), share=pct(v, t["issued"]))
            for k, v in shares.most_common()
        ],
        hhi=round(sum(float(x / t["issued"]) ** 2 for x in shares.values()), 6)
        if t["issued"]
        else None,
        distinct=len(borrowers),
        repeat=sum(n > 1 for n in borrowers.values()),
        scheduled_remaining=str(cash(t["remaining"])),
        paid_late=t["late"],
    )


def context(
    start: date | None = None,
    end: date | None = None,
    category: str = "",
    region: str = "",
    lender: str = "",
    c=Depends(client),
    user=Depends(actor),
):
    snap = c.finsight_app.datasets.find_one({"_id": "portfolio"})
    if not snap:
        raise HTTPException(503, "No portfolio")
    return select_rows(
        c,
        snap["active"],
        snap["as_of"],
        user["role"],
        start,
        end,
        category,
        region,
        lender,
    )


def select_rows(c, version, as_of, role, start, end, category, region, lender):
    rows = load(c, version)
    cutoff = date.fromisoformat(as_of)
    end = end or cutoff
    start = start or (end - timedelta(days=364))
    if not date(2000, 1, 1) <= start <= end <= cutoff or (end - start).days > 1095:
        raise HTTPException(
            422, "Choose a valid range of up to three years ending by " + str(cutoff)
        )
    options = {
        k: sorted({r[k] for r in rows if r[k]})
        for k in ("category", "region", "lender")
    }
    selected = dict(category=category, region=region, lender=lender)
    for k, v in selected.items():
        if v and v not in options[k]:
            raise HTTPException(422, "Unknown " + k)
    filtered = [r for r in rows if all(not v or r[k] == v for k, v in selected.items())]
    if (
        role == "manager"
        and (
            any(selected.values())
            or end != cutoff
            or start != end - timedelta(days=364)
        )
        and len(
            {
                r["app"]["customer_id"]
                for r in filtered
                if start <= r["app"]["application_date"] <= end
            }
        )
        < 10
    ):
        raise HTTPException(403, "Choose a larger cohort of at least ten customers")
    publication = c.finsight_app.audit.find_one(
        {"action": "portfolio.publish", "version": version}
    )
    return (
        filtered,
        start,
        end,
        dict(
            snapshot=version,
            as_of=str(cutoff),
            start=str(start),
            end=str(end),
            options=options,
            filters=selected,
            refreshed=publication["at"].isoformat() if publication else None,
        ),
    )


def movements(rows, start, end):
    """Compare the last two completed month ends and measure 30+ DPD at fixed ages."""

    def end_of_month(d, offset=0):
        year, index = divmod(d.year * 12 + d.month + offset, 12)
        return date(year, index + 1, 1) - timedelta(days=1)

    def oldest(dues, at):
        for due, full, receipts in dues:
            if due >= at:
                break
            if allocation(due, full, receipts, at)[2]:
                return (at - due).days
        return 0

    current = end if end == end_of_month(end) else end_of_month(end, -1)
    previous = end_of_month(current, -1)
    moves = defaultdict(Counter)
    ages = (1, 3, 6, 9, 12)
    cohorts = defaultdict(Counter)
    for r in rows:
        if not r["loan"]:
            continue
        issued = r["loan"]["disbursed_date"]
        dues = r["dues"]
        if issued <= previous and current >= start:
            before = band(oldest(dues, previous))
            after = band(oldest(dues, current))
            moves[before][after] += 1
        if start <= issued <= end:
            cohort = cohorts[str(issued)[:7]]
            cohort["size"] += 1
            for age in ages:
                cutoff = end_of_month(issued, age)
                if cutoff <= end:
                    cohort[age] += int(oldest(dues, cutoff) >= 30)
    return dict(
        previous=str(previous),
        current=str(current),
        transitions=[
            dict(
                band=b,
                total=sum(moves[b].values()),
                counts=[moves[b][dest] for dest in BANDS],
            )
            for b in BANDS
        ],
        ages=ages,
        vintage=[
            dict(
                month=m,
                size=g["size"],
                rates=[pct(g[a], g["size"]) if a in g else None for a in ages],
            )
            for m, g in sorted(cohorts.items())
        ],
    )


def collection_review(recent, previous):
    current = recent["metrics"]["M07"]
    prior = previous["metrics"]["M07"]
    if current["value"] is None:
        return dict(
            delta=None,
            advice="No payments were scheduled in this period. Choose a wider date range.",
        )
    if prior["value"] is None:
        return dict(
            delta=None,
            advice="No comparable prior dues. Review the scheduled and collected totals before drawing a trend.",
        )
    delta = D(current["value"]) - D(prior["value"])
    if delta < 0:
        note = "Review the monthly collection gaps. Check whether recent installments have had less time to be paid before changing reminders."
    elif delta > 0:
        note = "Compare months with similar repayment windows before attributing the higher rate to an operational change."
    else:
        note = "The reported rate is unchanged. Compare the amount due across months to check whether volume has shifted."
    return dict(delta=str(delta.quantize(D("0.01"))), advice=note)


def disbursal_growth(recent, previous):
    principal = D(recent["metrics"]["M01"]["value"])
    last = D(previous["metrics"]["M01"]["value"])
    growth = pct(principal - last, last)
    return dict(
        value=str(growth) if growth is not None else None,
        n=str(principal - last),
        d=str(last),
    )


def report(ctx):
    rows, start, end, meta = ctx
    recent = compute(rows, start, end)
    previous = compute(
        rows, start - (end - start) - timedelta(days=1), start - timedelta(days=1)
    )
    recent["metrics"]["M10"] = disbursal_growth(recent, previous)
    return {
        **meta,
        **recent,
        "review": collection_review(recent, previous),
        "movement": movements(rows, start, end),
        "prior": previous["metrics"],
        "registry": REGISTRY,
    }


@router.get("/metrics/registry")
def registry():
    return wrap(REGISTRY)


# Reuse only immutable aggregate results. FastAPI still verifies the current
# session and permissions on every request, before consulting this cache.
_dashboard_build = Lock()


@lru_cache(maxsize=64)
def _aggregate(c, version, as_of, role, start, end, category, region, lender):
    ctx = select_rows(c, version, as_of, role, start, end, category, region, lender)
    data = report(ctx)
    if role == "manager":
        rows, first, last, _ = ctx
        issued = [
            r
            for r in cohorts.funded(rows, last)
            if r["loan"]["disbursed_date"] >= first
        ]
        allowed, masked = cohorts.groups(issued, lambda r: r["lender"], True)
        if masked:
            data["lenders"] = [r for r in data["lenders"] if r["name"] in allowed]
            data["hhi"] = None
            data["lender_masked"] = True
        if data["distinct"] < cohorts.MIN_GROUP:
            data["distinct"] = data["repeat"] = None
        elif not cohorts.safe_split(data["repeat"], data["distinct"], True):
            data["repeat"] = None
    return data


@router.get("/analytics/loans")
@router.get("/analytics/repayments")
def dashboard(
    start: date | None = None,
    end: date | None = None,
    category: str = "",
    region: str = "",
    lender: str = "",
    c=Depends(client),
    user=Depends(actor),
):
    snap = c.finsight_app.datasets.find_one({"_id": "portfolio"})
    if not snap:
        raise HTTPException(503, "No portfolio")
    with _dashboard_build:
        data = _aggregate(
            c,
            snap["active"],
            snap["as_of"],
            user["role"],
            start,
            end,
            category,
            region,
            lender,
        )
    return wrap(data)


@router.get("/analytics/export/{kind}")
def export(kind: Literal["csv", "xlsx"], ctx=Depends(context)):
    data = report(ctx)
    return table_file(
        [
            dict(
                month=r["month"],
                applications=r["applications"],
                **{
                    k + "_INR": D(r[k]) for k in ("disbursed", "scheduled", "collected")
                },
                start=data["start"],
                end=data["end"],
                **data["filters"],
                snapshot=data["snapshot"],
            )
            for r in data["monthly"]
        ],
        "Monthly_INR",
        kind,
    )


@router.get("/analytics/brief/{kind}")
def brief(
    kind: Literal["csv", "xlsx"],
    snapshot: str = Query(pattern="^[0-9a-f]{64}$"),
    ctx=Depends(context),
    user=Depends(actor),
    c=Depends(client),
):
    if snapshot != ctx[3]["snapshot"]:
        raise HTTPException(409, "Snapshot changed. Refresh the dashboard.")
    data = report(ctx)
    rows = []
    for key, label, unit, note in REGISTRY:
        current = data["metrics"][key]
        prior = data["prior"].get(key, {}).get("value")
        rows.append(
            dict(
                metric=key,
                measure=label,
                unit=unit,
                value=D(current["value"]) if current["value"] is not None else None,
                prior=D(prior) if prior is not None else None,
                numerator=D(current["n"]),
                denominator=D(current["d"]) if current["d"] is not None else None,
                start=data["start"],
                end=data["end"],
                **data["filters"],
                snapshot=snapshot,
                basis=note,
                review=data["review"]["advice"] if key == "M07" else "",
                source="Synthetic INR",
            )
        )
    payload = table_file(rows, "FinSight_summary", kind)
    c.finsight_app.audit.insert_one(
        dict(
            actor=user["email"],
            action="export.summary." + kind,
            version=snapshot,
            at=now(),
        )
    )
    return payload


@router.get("/analytics/customers")
@router.get("/analytics/lenders")
def cohort_view(
    request: Request,
    snapshot: str | None = Query(None, pattern="^[0-9a-f]{64}$"),
    ctx=Depends(context),
    user=Depends(actor),
    c=Depends(client),
):
    if user["role"] not in ("admin", "analyst", "manager", "risk"):
        raise HTTPException(403, "Portfolio analysis unavailable")
    rows, start, end, meta = ctx
    if snapshot and snapshot != meta["snapshot"]:
        raise HTTPException(409, "Snapshot changed. Refresh the dashboard.")
    kind = request.url.path.rsplit("/", 1)[-1]
    data = cohorts.analyze(
        kind, rows, load(c, meta["snapshot"]), start, end, user["role"] == "manager"
    )
    return wrap({**meta, **data})
