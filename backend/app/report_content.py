"""Scoped aggregate report specifications and data. No writes or file paths."""

from datetime import date
from typing import Literal
import json
from pydantic import BaseModel, ConfigDict, Field
from fastapi import HTTPException
from . import portfolio, risk, marketing, evidence
from .assistant import allowed_population, METRICS
from .workspace import sha

TITLES = dict(
    executive="Executive overview",
    portfolio="Loan portfolio",
    repayment="Repayment performance",
    credit="Credit model evaluation",
    customers="Customers and lenders",
    marketing="Marketing funnel",
    competitor="Competitor research",
    quality="Portfolio data quality",
)
FIN = ["executive", "portfolio", "repayment", "customers"]
ROLES = {
    "admin": list(TITLES),
    "analyst": list(TITLES),
    "manager": FIN,
    "marketing": ["marketing", "competitor"],
    "risk": ["credit"],
}


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: date | None = None
    end: date | None = None
    category: Literal["", "personal", "education", "vehicle"] = ""
    source: Literal["all", "email", "social", "search"] = "all"


class Spec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal[
        "executive",
        "portfolio",
        "repayment",
        "credit",
        "customers",
        "marketing",
        "competitor",
        "quality",
    ]
    format: Literal["csv", "xlsx", "pdf"]
    version: str = Field(pattern="^[a-f0-9]{64}$")
    filters: Filters = Field(default_factory=Filters)


def check(role, kind):
    if kind not in ROLES.get(role, []):
        raise HTTPException(403, "Report access denied.")


def sources(c):
    items = evidence.observations(c)
    items.sort(key=lambda r: r["_id"])
    version = sha(json.dumps([(r["_id"], r["revision"], r["stale"]) for r in items]))
    return version, items


def metadata(c, kind):
    if kind == "credit":
        return risk.bundle()[2], "2005-09-30"
    if kind == "competitor":
        return sources(c)[0], "Register as saved"
    snap = c.finsight_app.datasets.find_one({"_id": "portfolio"})
    if not snap:
        raise HTTPException(503, "No published version.")
    return snap["active"], snap["as_of"]


def validate(spec, role, c):
    check(role, spec.type)
    version, cutoff = metadata(c, spec.type)
    if version != spec.version:
        raise HTTPException(409, "Snapshot changed. Select the current source.")
    f = spec.filters
    if spec.type not in FIN and f.category:
        raise HTTPException(422, "Clear the loan category.")
    if spec.type != "marketing" and f.source != "all":
        raise HTTPException(422, "Clear the channel.")
    if spec.type in ("competitor", "credit"):
        if f.start or f.end:
            raise HTTPException(422, "Use the full study.")
    elif (
        not f.start
        or not f.end
        or not date(2024, 12, 2) <= f.start <= f.end <= date.fromisoformat(cutoff)
    ):
        raise HTTPException(422, "Use dates within the published snapshot.")
    return cutoff


def quality_checks(cohort, end):
    amounts = dates = funding = principal = 0
    for row in cohort:
        app, loan = row["app"], row["loan"]
        submitted = app["application_date"]
        decision = app["decision_date"]
        amounts += app["requested_amount"] <= 0
        dates += bool(decision and decision <= end and decision < submitted)
        if loan and loan["disbursed_date"] <= end:
            funding += not (
                app["status"] == "approved"
                and decision
                and decision <= loan["disbursed_date"]
            )
            principal += loan["principal"] <= 0
    return [
        ("Invalid request", amounts, "Requested amount is zero or negative"),
        ("Early decision", dates, "Decision predates submission"),
        ("Unapproved funding", funding, "No approval on or before disbursement"),
        ("Invalid principal", principal, "Issued principal is zero or negative"),
    ]


def content(c, role, spec, at):
    cutoff = validate(spec, role, c)
    kind = spec.type
    f = spec.filters
    data = dict(
        title=TITLES[kind],
        generated=at.isoformat(timespec="seconds"),
        version=spec.version,
        dataset="DEMO-FIN / FinSight synthetic data",
        license="Project-generated demo data",
        cutoff=cutoff,
        filters=f"{f.start} to {f.end} / {f.category or 'all categories'}"
        if f.start
        else "Complete study",
        method="Only published records are counted. Balances include earlier loans through the end date.",
        limits="Illustrative synthetic data. No real lender results. Missing or small groups may be withheld.",
        finding="",
        source="FinSight 360 / local published snapshot",
        rows=[],
        chart=[],
        axis="",
    )

    def metric(label, value, unit, basis):
        data["rows"].append(
            [label, value if value is not None else "Unavailable", unit, basis]
        )

    def chart(title, pairs):
        data["axis"] = title
        data["chart"] = [[k, float(v)] for k, v in pairs if v is not None]

    if kind == "credit":
        card, _, key = risk.bundle()
        if key != spec.version:
            raise HTTPException(409, "Study changed.")
        chosen = card["selected"]
        result = card["models"][chosen]["test"]
        data.update(
            dataset="UCI Credit Card / Taiwan / I. Yeh (2009)",
            license="CC BY 4.0",
            source="https://doi.org/10.24432/C55S3H",
            method="Selected on validation average precision. Results use held-out examples from the historical credit study.",
            limits="Historical data. Outcomes do not transfer directly to today's borrowers. Educational use only.",
            finding=f"The selected {chosen} model missed {result['matrix'][1][0]} positive cases. Inspect errors before further research.",
        )
        for key in (
            "support",
            "positive",
            "precision",
            "recall",
            "f1",
            "roc_auc",
            "average_precision",
            "brier",
        ):
            metric(
                key.replace("_", " ").title(),
                round(result[key], 5),
                "records" if key in ("positive", "support") else "score",
                f"{chosen} on the test split at threshold {result['threshold']:.2f}",
            )
        chart(
            "Held-out average precision",
            [(k, v["test"]["average_precision"]) for k, v in card["models"].items()],
        )
    elif kind == "competitor":
        key, items = sources(c)
        if key != spec.version:
            raise HTTPException(409, "Source register changed.")
        active = [x for x in items if not x["retired"]]
        stale = sum(r["stale"] for r in active)
        data.update(
            dataset="Manual research register",
            license="Source terms apply. Demo examples are fictional.",
            method="Current observations only. Original units and rate bases are retained.",
            limits="Sources are entered manually. Eligibility, terms and access dates differ. No rankings or borrowing advice.",
            source="Individual citations below. Fictional sources are placeholders.",
            finding=f"{stale} of {len(active)} observations exceed the freshness limit. Review the dates and verify terms before comparing.",
        )
        for r in active:
            metric(
                ("Fictional / " if r["fictional"] else "")
                + r["company"]
                + " / "
                + r["product"]
                + " / "
                + r["metric"],
                r["value"] or "Unknown",
                r["unit"] + " / " + r["basis"],
                f"{r['country']} / {r['accessed']} / {'Stale' if r['stale'] else 'Recent'} / "
                + r["source"],
            )
        chart(
            "Observation count by freshness",
            [("Older", stale), ("Recent", len(active) - stale)],
        )
    elif kind == "marketing":
        d = marketing.report(
            c, marketing.Filters(start=f.start, end=f.end, source=f.source)
        )
        if d["version"] != spec.version:
            raise HTTPException(409, "Snapshot changed.")
        s = d["stats"]
        data.update(
            dataset="DEMO-WEB / simulated visits",
            filters=f"{f.start} to {f.end} / source {f.source}",
            method="First visit in range, first source and ordered progression within 30 days of entry. Spend is prorated by eligible days.",
            limits=f"Synthetic activity with {s['incomplete']} partially observed visitors. Estimated acquisition costs.",
            finding="No visitors for the selection. Check the dates and source.",
        )
        if s["visitors"]:
            for r in d["stages"]:
                metric(
                    r["stage"].replace("_", " ").title(),
                    r["visitors"],
                    "visitors",
                    "Distinct visitors reaching this stage in order",
                )
            metric(
                "Conversion",
                s["overall"],
                "%",
                "Disbursed visitors / all eligible visitors",
            )
            metric(
                "Acquisition cost",
                s["cac"],
                "INR",
                "Estimated spend / newly registered visitors",
            )
            chart(
                "Visitors by stage",
                [(r["stage"].replace("_", " "), r["visitors"]) for r in d["stages"]],
            )
            top = max(d["stages"][1:], key=lambda r: r["lost"])
            data["finding"] = (
                f"Largest drop before {top['stage'].replace('_', ' ')} involved {top['lost']} visitors. Compare mature cohorts before attributing a cause."
            )
    else:
        rows, start, end, meta = portfolio.context(
            start=f.start, end=f.end, category=f.category, c=c, user={"role": role}
        )
        if meta["snapshot"] != spec.version:
            raise HTTPException(409, "Snapshot changed.")
        d = portfolio.compute(rows, start, end)
        selected = {
            "executive": ["M01", "M02", "M03", "M05", "M07", "M08", "M11"],
            "portfolio": ["M01", "M02", "M03", "M04", "M05", "M11"],
            "repayment": ["M06", "M07", "M08", "M09", "M05"],
            "customers": ["M01", "M04"],
        }.get(kind, [])

        def permitted(k):
            return role != "manager" or allowed_population(rows, k, start, end)

        for k in selected:
            label, unit, definition = METRICS[k]
            measure = d["metrics"][k]
            n = measure["value"]
            value = float(n) if n is not None and permitted(k) else None
            metric(k + " / " + label, value, unit, definition)
        if kind == "quality":
            cohort = [r for r in rows if start <= r["app"]["application_date"] <= end]
            issues = quality_checks(cohort, end)
            data.update(
                method="Each check counts applications in the selected period. Only events through the period end are evaluated.",
                limits="An application can fail multiple checks. Pending applications alone are not errors. This report excludes unpublished imports.",
            )
            metric(
                "Applications checked",
                len(cohort),
                "records",
                "Submitted within the selected window",
            )
            for label, count, rule in issues:
                metric(label, count, "records", rule)
            chart(
                "Applications flagged by check",
                [(label, count) for label, count, _ in issues],
            )
            total = sum(count for _, count, _ in issues)
            data["finding"] = (
                f"{total:,} rule violations across {len(cohort):,} applications. Review flagged records before using these aggregates."
                if total
                else f"No violations found in {len(cohort):,} applications across {len(issues)} checks."
                if cohort
                else "No applications to check. Widen the selected period."
            )
        elif kind == "customers":
            metric(
                "Distinct borrowers",
                d["distinct"] if d["distinct"] >= 10 else None,
                "people",
                "At least one funded loan through the end date",
            )
            metric(
                "Repeat borrowers",
                d["repeat"] if d["repeat"] >= 10 or role != "manager" else None,
                "people",
                "More than one funded loan through the end date",
            )
            for item in d["lenders"]:
                if role == "manager" and not allowed_population(
                    [r for r in rows if r["lender"] == item["name"]], "M01", start, end
                ):
                    continue
                metric(
                    item["name"],
                    float(item["amount"]),
                    "INR",
                    "Funded principal in period",
                )
            chart("Funding by lender / INR", [(r[0], r[1]) for r in data["rows"][4:]])
            data["finding"] = (
                "Review funding concentration across eligible lenders. Small groups may be absent."
            )
        else:
            if role != "manager":
                field = "collected" if kind == "repayment" else "disbursed"
                chart(
                    "Monthly " + field + " / INR",
                    [(r["month"], r[field]) for r in d["monthly"]],
                )
            else:
                chart(
                    "Available indicators / percent",
                    [
                        (r[0], r[1])
                        for r in data["rows"]
                        if r[2] == "%" and isinstance(r[1], float)
                    ],
                )
            first = next((r for r in data["rows"] if r[1] != "Unavailable"), None)
            data["finding"] = (
                f"{first[0]} was {first[1]:,.2f} {first[2]}. Compare the same measure for a prior period before changing the plan."
                if first
                else "No eligible measures. Check cohort size or widen the date range."
            )
    if not data["rows"]:
        metric("No data", None, "", "No eligible observations for this selection")
    return data
