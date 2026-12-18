"""Aggregate synthetic funded cohorts. No raw IDs or individual finances in responses."""

from collections import defaultdict
from decimal import Decimal as D

from .emi import cash

MIN_GROUP = 10


def bands(income, debt):
    if income is None or income <= 0:
        return "Unknown", "Unknown"
    income_label = (
        "Under 25,000"
        if income < 25000
        else "25,000 to under 50,000"
        if income < 50000
        else "50,000 to under 1,00,000"
        if income < 100000
        else "1,00,000 and above"
    )
    if debt is None or debt < 0:
        return income_label, "Unknown"
    ratio = debt * 100 / income
    return income_label, (
        "Under 20%"
        if ratio < 20
        else "20% to under 40%"
        if ratio < 40
        else "40% to under 60%"
        if ratio < 60
        else "60% and above"
    )


def funded(rows, end):
    seen = set()
    for row in rows:
        loan, app = row["loan"], row["app"]
        if (
            not loan
            or loan["disbursed_date"] > end
            or app["status"] != "approved"
            or not app["decision_date"]
            or app["decision_date"] > end
            or loan["status"] in ("cancelled", "reversed")
            or loan["_id"] in seen
        ):
            continue
        seen.add(loan["_id"])
        yield row


def people(rows):
    return {r["app"]["customer_id"] for r in rows}


def safe_split(positive, total, restricted):
    return not restricted or all(
        n == 0 or n >= MIN_GROUP for n in (positive, total - positive)
    )


def groups(rows, key, restricted):
    buckets = defaultdict(list)
    for row in rows:
        buckets[key(row)].append(row)
    # Withhold an extra cell when a single missing value could be recovered by subtraction.
    if restricted:
        sizes = {name: len(people(items)) for name, items in buckets.items()}
        hidden = {name for name, n in sizes.items() if n < MIN_GROUP}
        if len(hidden) == 1 and len(buckets) > 1:
            hidden.add(min(sizes.keys() - hidden, key=lambda name: (sizes[name], name)))
        for name in hidden:
            del buckets[name]
        return buckets, bool(hidden)
    return buckets, False


def summary(rows, restricted):
    due, ontime = 0, 0
    observed = set()
    for row in rows:
        if row["due"]:
            observed.add(row["app"]["customer_id"])
            due += row["due"]
            ontime += row["on_time"]
    n = len(people(rows))
    total = sum((r["loan"]["principal"] for r in rows), D(0))
    comparable = len(observed) >= MIN_GROUP
    return dict(
        borrowers=n,
        loans=len(rows),
        amount=str(cash(total)),
        average=str(cash(total / len(rows))) if rows else None,
        due=due if comparable or not restricted else None,
        on_time=ontime if comparable or not restricted else None,
        rate=round(100 * ontime / due, 2) if comparable else None,
    )


def describe(rows, end):
    for row in rows:
        due = on_time = 0
        for day, amount, receipts in row["dues"]:
            if day <= end:
                due += 1
                on_time += int(
                    sum(paid for at, paid, _ in receipts if at <= day) >= amount
                )
        yield dict(row, due=due, on_time=on_time)


def analyze(kind, rows, history, start, end, restricted):
    cohort = list(
        describe(
            (r for r in funded(rows, end) if r["loan"]["disbursed_date"] >= start), end
        )
    )
    if restricted and cohort and len(people(cohort)) < MIN_GROUP:
        return dict(hidden=True)
    overall = summary(cohort, restricted)
    result = dict(hidden=False, overall=overall)
    if not cohort:
        return result
    if kind == "customers":
        counts = defaultdict(int)
        for r in funded(history, end):
            counts[r["app"]["customer_id"]] += 1
        repeats = {key for key, n in counts.items() if n > 1}

        def segment(items):
            n = len(people(items) & repeats)
            return n if safe_split(n, len(people(items)), restricted) else None

        overall["repeat"] = segment(cohort)
        result["segments"] = {}
        for field in ("income_band", "debt_band", "category"):
            buckets, hidden = groups(cohort, lambda r: r[field], restricted)
            result["segments"][field] = dict(
                hidden=hidden,
                rows=[
                    dict(
                        name=label, repeat=segment(items), **summary(items, restricted)
                    )
                    for label, items in buckets.items()
                ],
            )
        return result

    total = D(overall["amount"])
    lenders, hidden = groups(cohort, lambda r: r["lender"] or "Unknown", restricted)
    rankings = []
    for label, items in lenders.items():
        stats = summary(items, restricted)
        share = D(stats["amount"]) / total if total else None
        rankings.append(
            dict(
                name=label,
                share=round(float(share * 100), 4) if share is not None else None,
                **stats,
            )
        )
    result["lenders"] = sorted(rankings, key=lambda r: (-D(r["amount"]), r["name"]))
    result["masked"] = hidden
    result["hhi"] = (
        round(float(sum((D(x["amount"]) / total) ** 2 for x in rankings)), 6)
        if total and not hidden
        else None
    )
    # Suppress entire sparse matrix or trend slices for managers. Do not expose residual totals.
    for field, key in (
        ("matrix", lambda r: r["category"]),
        ("trend", lambda r: str(r["loan"]["disbursed_date"])[:7]),
    ):
        parts, masked = groups(cohort, key, restricted)
        cells = []
        for label, items in sorted(parts.items()):
            if field == "trend":
                cells.append(dict(name=label, **summary(items, restricted)))
            else:
                cell_groups, cell_masked = groups(
                    items, lambda r: r["lender"] or "Unknown", restricted
                )
                if cell_masked or hidden:
                    masked = True
                    continue
                cells.append(
                    dict(
                        name=label,
                        amounts={
                            k: str(cash(sum(r["loan"]["principal"] for r in v)))
                            for k, v in cell_groups.items()
                        },
                    )
                )
        result[field] = dict(
            rows=[] if field == "matrix" and masked else cells, hidden=masked
        )
    return result
