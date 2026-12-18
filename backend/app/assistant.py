"""A closed vocabulary local question planner. No raw text execution or persistence."""

import re
from datetime import date, timedelta
from time import monotonic
from typing import Literal
from decimal import Decimal
import pymongo
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from . import portfolio, marketing
from .workspace import actor, client, wrap, sha, limits
from .intake import now

router = APIRouter(prefix="/api/v1/assistant")
FINANCE = {"admin", "analyst", "manager"}
WEB = {"admin", "analyst", "marketing"}
METRICS = {k: (label, unit, note) for k, label, unit, note in portfolio.REGISTRY}
METRICS["W01"] = (
    "Visit to funded",
    "%",
    "Unique visitors reaching disbursement in order within 30 days / eligible visitors",
)
METRICS["L01"] = (
    "Loans issued",
    "count",
    "Loan contracts disbursed during the selected period, including repeat borrowers.",
)
SAMPLES = {
    "L01": "Total loans kitne hain?",
    "M01": "How much was disbursed last month?",
    "M02": "How many applications were submitted?",
    "M03": "What was the approval rate?",
    "M04": "Average loan amount",
    "M05": "Outstanding principal",
    "M06": "On-time rate",
    "M07": "Collection rate",
    "M08": "What was last month's overdue balance?",
    "M09": "90 day proxy",
    "M10": "Disbursal growth",
    "M11": "Active loans",
    "W01": "Why is conversion lower?",
}
PHRASES = {
    "M01": [
        "disbursed",
        "total disbursed",
        "loan disbursement",
        "funding",
        "kitna loan disburse hua",
        "kitna loan diya",
        "kitna disburse hua",
        "kitna loan diya gaya",
        "total funding",
        "how much was disbursed",
    ],
    "M02": [
        "applications",
        "total applications",
        "how many applications were submitted",
        "kitni applications aayi",
        "applications kitni hai",
    ],
    "M03": ["approval rate", "loan approval rate", "approval rate kya hai"],
    "M04": ["average loan", "average loan amount"],
    "M05": ["outstanding principal", "outstanding balance"],
    "M06": ["on time rate", "on time payment rate"],
    "M07": ["collection rate", "collection rate kya hai"],
    "M08": [
        "overdue balance",
        "overdue amount",
        "overdue",
        "overdue kitna hai",
        "overdue kitna tha",
        "kitna overdue hai",
        "kitna overdue tha",
    ],
    "M09": ["90 day proxy", "90 day overdue rate"],
    "M10": [
        "disbursal growth",
        "disbursement growth",
        "funding growth",
        "loan funding kitna badha",
    ],
    "M11": [
        "active loans",
        "how many active loans",
        "kitne loan active hai",
        "active loans kitne hai",
    ],
    "W01": [
        "conversion",
        "conversion rate",
        "website conversion",
        "visit to funded",
        "why is conversion lower",
        "conversion kam kyu hai",
    ],
}
EXTRA = {
    "L01": [
        "total loans",
        "total loan",
        "loans issued",
        "how many loans were issued",
        "total kitne loans hai",
        "kitne loans diye gaye",
        "kitne loan diye",
        "kitne loans hai",
        "loans kitne",
    ],
    "M01": [
        "total disbursement",
        "disbursement",
        "kitna paisa diya",
        "kitna paisa disburse hua",
        "kitna loan disbursed hua",
    ],
    "M02": ["loan applications", "kitni applications", "kitni loan applications aayi"],
    "M03": ["approval percentage", "approval kitna", "kitne percent approve hue"],
    "M04": ["average loan kitna", "average loan size"],
    "M05": ["outstanding", "outstanding kitna", "kitna paisa baki"],
    "M06": ["time par payment rate"],
    "M07": ["collection percentage", "collection rate kitna"],
    "M08": ["overdue kitna", "kitna overdue"],
    "M11": [
        "active loan",
        "kitne active loans",
        "kitne loans active",
        "kitne loan active",
        "total active loans",
        "active loans kitne",
    ],
    "W01": ["conversion kitna", "conversion rate kitna", "kitna conversion hua"],
}
for code, phrases in EXTRA.items():
    PHRASES.setdefault(code, []).extend(phrases)
LOOKUP = {word: key for key, words in PHRASES.items() for word in words}


MetricId = Literal[
    "L01",
    "M01",
    "M02",
    "M03",
    "M04",
    "M05",
    "M06",
    "M07",
    "M08",
    "M09",
    "M10",
    "M11",
    "W01",
]
Period = Literal["year", "last month", "full", "custom"]


class Previous(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metric_id: MetricId
    snapshot: str = Field(pattern="^[a-f0-9]{64}$")


class Scope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    period: Period = "year"
    start: date | None = None
    end: date | None = None
    previous: Previous | None = None
    category: Literal["", "vehicle", "education", "personal"] = ""


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=2000)
    context: Scope = Field(default_factory=Scope)


class Plan(BaseModel):
    metric_id: MetricId
    period: Period
    dimension: Literal["category", "period"]
    start: date
    end: date
    snapshot: str = Field(pattern="^[a-f0-9]{64}$")
    category: str


def permissions(user):
    finance = user["role"] in FINANCE and "portfolio" in user["permissions"]
    web = user["role"] in WEB and bool(
        {"marketing", "import"} & set(user["permissions"])
    )
    if not (finance or web):
        raise HTTPException(403, "Assistant access denied.")
    return [k for k in SAMPLES if (web if k == "W01" else finance)]


def parse(body, snap, scope):
    text = " ".join(body.question.lower().strip("?.! ").split())
    dates = re.search(
        r"(?<!\S)(?:from |between )?(\d{4}-\d{2}-\d{2}) (?:to|and|se) (\d{4}-\d{2}-\d{2})(?: tak)?(?!\S)",
        text,
    )
    if dates:
        text = text[: dates.start()] + " " + text[dates.end() :]
    text = " ".join(text.replace("-", " ").split())
    text = re.sub(r"^(what was |what is |show me |show |tell me |please )", "", text)
    text = text.removeprefix("the ")
    text = re.sub(r"^(aur |or |and |what about |how about )", "", text)
    text = re.sub(r"\b(ha|he|hain|hai)\b", "hai", text)
    text = re.sub(
        r"\b(kitana|kitane|kitani)\b",
        lambda m: {"kitana": "kitna", "kitane": "kitne", "kitani": "kitni"}[m[0]],
        text,
    )
    text = re.sub(r"\bpichh?l[eay] (?:mahine|mahina|month)\b", "last month", text)
    period = body.context.period
    category = body.context.category
    # Consume only whole supported qualifiers. Reject ambiguous or extra words.
    found_period, found_category = bool(dates), False
    if dates:
        period = "custom"
    for phrase, value in [
        ("last month's", "last month"),
        ("last month", "last month"),
        ("full history", "full"),
        ("poore period", "full"),
        ("last 365 days", "year"),
    ]:
        pattern = r"(?<!\S)" + re.escape(phrase) + r"(?: (?:ka|ke|ki|mein|me))?(?!\S)"
        if re.search(pattern, text):
            if found_period:
                raise HTTPException(422, "Choose one date range.")
            period = value
            text = re.sub(pattern, "", text, count=1).strip()
            found_period = True
    match = re.search(
        r"(?<!\S)(?:for )?(vehicle|personal|education|all categories|sabhi categories)(?: (?:ka|ki|ke|mein|me))?(?!\S)",
        text,
    )
    if match:
        category = match[1] if match[1] in ("vehicle", "personal", "education") else ""
        text = text[: match.start()] + " " + text[match.end() :]
        found_category = True
    text = " ".join(text.split()).removeprefix("the ")
    compare = text in (
        "compare loan categories",
        "compare categories",
        "loan categories compare karo",
    )
    if compare:
        text = "disbursed"
    for suffix in ("by category", "category wise", "category ke hisab se"):
        if text == suffix or text.endswith(" " + suffix):
            compare = True
            text = text.removesuffix(suffix).strip()
            break
    key = LOOKUP.get(text)
    if not key:
        short = re.sub(
            r" (?:kya hai|kitna hai|kitne hai|kitni hai|kitna tha|kitne the|hai|tha|batao|batayo|dikhao)$",
            "",
            text,
        )
        key = LOOKUP.get(short)
    if not text and (found_period or found_category or compare):
        prev = body.context.previous
        if not prev:
            raise HTTPException(
                422, "Ask about a metric first, then change the period or category."
            )
        if prev.snapshot != snap["active"]:
            raise HTTPException(409, "Data changed. Ask the original question again.")
        key = prev.metric_id
    if not key:
        raise HTTPException(
            422,
            "Choose one supported metric. Try a suggested question or add 'last month'.",
        )
    if key not in scope:
        raise HTTPException(403, "This metric is outside your role.")
    if compare and key != "W01" and not found_category:
        category = ""
    if (compare and category) or (key == "W01" and (compare or category)):
        raise HTTPException(422, "Clear the category filter for this question.")
    cutoff = date.fromisoformat(snap["as_of"])
    end = cutoff
    start = cutoff - timedelta(days=729 if period == "full" else 364)
    if period == "last month":
        end = cutoff.replace(day=1) - timedelta(days=1)
        start = end.replace(day=1)
    elif period == "custom":
        start, end = body.context.start, body.context.end
        if dates:
            try:
                start, end = (date.fromisoformat(value) for value in dates.groups())
            except ValueError as e:
                raise HTTPException(422, "Enter valid calendar dates.") from e
        if not (
            start and end and cutoff - timedelta(days=729) <= start <= end <= cutoff
        ):
            raise HTTPException(
                422, "Choose a start and end date within the published snapshot."
            )
    return Plan(
        metric_id=key,
        dimension="category" if compare else "period",
        start=start,
        end=end,
        snapshot=snap["active"],
        category=category,
        period=period,
    )


def allowed_population(rows, key, start, end):
    # Count independent borrowers for the specific metric, not all rows in a portfolio.
    seen = set()
    for r in rows:
        a, loan = r["app"], r["loan"]
        if key in ("M02", "M03"):
            valid = start <= a["application_date"] <= end
            if key == "M03":
                valid = (
                    valid
                    and a["decision_date"] is not None
                    and a["decision_date"] <= end
                    and a["status"] in ("approved", "rejected")
                )
        elif not loan or loan["disbursed_date"] > end:
            continue
        elif key in ("M01", "M04", "M10", "L01"):
            valid = start <= loan["disbursed_date"]
        elif key in ("M06", "M07"):
            valid = any(start <= due <= end for due, _, _ in r["dues"])
        elif key == "M09":
            valid = bool(r["dues"]) and (end - r["dues"][0][0]).days >= 90
        elif key == "M08":
            valid = any(
                due < end and portfolio.allocation(due, n, records, end)[2] > 0
                for due, n, records in r["dues"]
            )
        else:
            valid = loan["principal"] > sum(
                v
                for _, _, receipts in r["dues"]
                for day, _, v in receipts
                if day <= end
            )
        if valid:
            seen.add(a["customer_id"])
        if len(seen) >= 10:
            return True
    return False


def evidence(c, user, plan, cutoff):
    code = plan.metric_id
    label, unit, note = METRICS[code]
    rows = []
    dimension = plan.dimension
    limitation = "Synthetic portfolio. Subgroups with fewer than 10 eligible borrowers are omitted."
    if code == "W01":
        limitation = "Synthetic visits with full 30-day follow-up only. A change does not establish a cause. Check channel mix and stage drop-offs."

    def add(start, end, category, title):
        if start < cutoff - timedelta(days=729):
            return
        if code == "W01":
            result = marketing.report(
                c, marketing.Filters(start=start, end=end, mature=True)
            )
            if result["version"] != plan.snapshot:
                raise HTTPException(409, "Snapshot changed.")
            if result["stats"]["visitors"] < 10:
                return
            n = result["stages"][-1]["visitors"]
            d = result["stats"]["visitors"]
            metric = dict(value=str(result["stats"]["overall"]), n=str(n), d=str(d))
        else:
            try:
                items, _, _, meta = portfolio.context(
                    start, end, category, c=c, user=user
                )
            except HTTPException as e:
                if e.status_code == 403:
                    return
                raise
            if meta["snapshot"] != plan.snapshot:
                raise HTTPException(409, "Snapshot changed.")
            if not allowed_population(items, code, start, end):
                return
            if code == "L01":
                issued = sum(
                    1
                    for row in items
                    if row["loan"] and start <= row["loan"]["disbursed_date"] <= end
                )
                metric = dict(value=str(issued), n=str(issued), d=None)
            elif code == "M10":
                prior_start = start - (end - start) - timedelta(days=1)
                prior_end = start - timedelta(days=1)
                if prior_start < cutoff - timedelta(days=729) or not allowed_population(
                    items, code, prior_start, prior_end
                ):
                    return
                metric = portfolio.disbursal_growth(
                    portfolio.compute(items, start, end),
                    portfolio.compute(items, prior_start, prior_end),
                )
            else:
                metric = portfolio.compute(items, start, end)["metrics"][code]
        if metric["value"] is not None:
            rows.append(dict(group=title, start=str(start), end=str(end), **metric))

    if dimension == "category":
        for category in ("education", "personal", "vehicle"):
            add(plan.start, plan.end, category, category.title())
    else:
        add(plan.start, plan.end, plan.category, "Selected")
        if rows:
            end = plan.start - timedelta(days=1)
            start = (
                end.replace(day=1)
                if plan.period != "custom"
                and plan.start.day == 1
                and (plan.end + timedelta(days=1)).day == 1
                else end - (plan.end - plan.start)
            )
            add(start, end, plan.category, "Prior")
    if not rows:
        answer = "No eligible data for this selection. Try a wider period."
    else:

        def display(r):
            n = Decimal(r["value"])
            return (
                f"INR {n:,.2f}"
                if unit == "INR"
                else f"{n:,.2f}%"
                if unit == "%"
                else f"{n:,.0f}"
            )

        answer = label + " · " + " · ".join(r["group"] + " " + display(r) for r in rows)
        if dimension == "period" and len(rows) == 2:
            delta = Decimal(rows[0]["value"]) - Decimal(rows[1]["value"])
            change = (
                f"{delta:+.2f} percentage points"
                if unit == "%"
                else f"INR {delta:+,.2f}"
                if unit == "INR"
                else f"{delta:+,.0f}"
            )
            answer += f". Change {change}."
    return dict(
        answer=answer,
        rows=rows,
        context=plan.model_dump(mode="json"),
        title=label,
        unit=unit,
        calculation=note,
        limitations=limitation,
        source="DEMO-WEB" if code == "W01" else "DEMO-FIN",
        as_of=str(cutoff),
    )


@router.get("/options")
def options(c=Depends(client), user=Depends(actor)):
    keys = permissions(user)
    examples = [SAMPLES[k] for k in keys]
    if "M01" in keys:
        examples.insert(1, "Compare loan categories")
    return wrap(
        dict(
            enabled=limits(c.finsight_app)["assistant_enabled"],
            questions=examples,
            finance="M01" in keys,
        )
    )


@router.post("/ask")
def ask(body: Ask, c=Depends(client), user=Depends(actor)):
    db = c.finsight_app
    t = monotonic()
    status = 500
    key = None
    try:
        scope = permissions(user)
        if not limits(db)["assistant_enabled"]:
            raise HTTPException(503, "The administrator has paused local answers.")
        instant = now()
        token = sha(user["email"] + str(int(instant.timestamp() // 60)))
        calls = db.assistant_limits.find_one_and_update(
            {"_id": token},
            {
                "$inc": {"count": 1},
                "$setOnInsert": {"expires": instant + timedelta(minutes=2)},
            },
            upsert=True,
            return_document=pymongo.ReturnDocument.AFTER,
        )
        if calls["count"] > 20:
            raise HTTPException(429, "Please wait until the next minute.")
        with pymongo.timeout(8):
            snap = db.datasets.find_one({"_id": "portfolio"})
            if not snap:
                raise HTTPException(503, "No published snapshot.")
            plan = parse(body, snap, scope)
            key = plan.metric_id
            result = evidence(c, user, plan, date.fromisoformat(snap["as_of"]))
        if monotonic() - t > 8:
            raise HTTPException(504, "Analysis timed out. Try again.")
        status = 200
        return wrap(result)
    except HTTPException as e:
        status = e.status_code
        raise
    except pymongo.errors.PyMongoError as e:
        status = 503
        raise HTTPException(503, "Metric service unavailable.") from e
    finally:
        db.audit.insert_one(
            dict(
                actor=user["email"],
                action="assistant.ask",
                provider="local-v1",
                metric=key,
                status=str(status),
                duration_ms=int((monotonic() - t) * 1000),
                at=now(),
            )
        )
