"""Visitor-level acquisition and in-period engagement on DEMO-WEB only."""

from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from statistics import mean, median
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from .workspace import actor, client, wrap
from .reporting import csv_zip
from .intake import now

router = APIRouter(prefix="/api/v1/marketing")
STAGES = "visit register profile_complete application_start application_submit approved disbursed".split()
WINDOW = timedelta(days=30)


class Filters(BaseModel):
    start: date = date(2024, 12, 2)
    end: date = date(2026, 12, 1)
    source: Literal["all", "search", "social", "email"] = "all"
    mature: bool = False


def access(user=Depends(actor), c=Depends(client)):
    if not {"manage", "marketing", "import"}.intersection(user["permissions"]):
        c.finsight_app.audit.insert_one(
            dict(actor=user["email"], action="denied", at=now())
        )
        raise HTTPException(403, "Marketing access required")
    return user


def rate(a, b):
    return round(100 * a / b, 2) if b else None


def stages(counts):
    return [
        dict(
            stage=stage,
            visitors=n,
            conversion=rate(n, counts[i - 1]) if i else None,
            lost=counts[i - 1] - n if i else None,
        )
        for i, (stage, n) in enumerate(zip(STAGES, counts))
    ]


def duration(s, times, cutoff):
    a, b = s["started_at"], s.get("ended_at")
    if b and a <= b and b.date() <= cutoff:
        return (b - a).total_seconds()
    if len(times) > 1:
        return (max(times) - min(times)).total_seconds()


def prepare(sessions, events, cutoff):
    index = {s["_id"]: s for s in sessions if s["started_at"].date() <= cutoff}
    history = defaultdict(list)
    times = defaultdict(list)
    seen = set()
    for ev in events:
        sid = ev["session_id"]
        s = index.get(sid)
        t = ev["occurred_at"]
        if not s or t.date() > cutoff or t < s["started_at"] or ev["event_key"] in seen:
            continue
        seen.add(ev["event_key"])
        times[sid].append(t)
        history[s["visitor_key"]].append(
            (t, int(ev["sequence_no"]), ev["event_key"], ev["event_name"], sid)
        )
    for rows in history.values():
        rows.sort()
    return (
        index,
        history,
        {sid: duration(s, times[sid], cutoff) for sid, s in index.items()},
    )


@lru_cache(maxsize=2)
def snapshot(c, version, cutoff):
    db = c.finsight_marketing
    q = {"version": version}
    return prepare(
        db.website_sessions.find(q), db.website_events.find(q), cutoff
    ), list(db.campaigns.find(q))


def allocation(campaign, start, end):
    a, b = campaign["start_date"].date(), campaign["end_date"].date()
    days = (min(b, end) - max(a, start)).days + 1
    if days <= 0 or b < a or campaign["currency"] != "INR":
        return None
    return Decimal(str(campaign["spend"])) * days / ((b - a).days + 1)


def summarize(prepared, campaigns, f, cutoff):
    index, history, durations = prepared
    monthly, daily = defaultdict(set), defaultdict(set)
    devices = Counter()
    acquisitions = Counter()
    sent = Counter()
    groups = defaultdict(Counter)
    by_campaign = defaultdict(Counter)
    total = Counter()
    sessions = set()
    incomplete = invalid = new = views = registrations = 0
    eligible_end = min(f.end, cutoff - WINDOW) if f.mature else f.end
    for visitor, events in history.items():
        first = next((t for t, _, _, e, _ in events if e == "visit"), None)
        entry = next(
            (
                (t, sid)
                for t, _, _, e, sid in events
                if e == "visit" and f.start <= t.date() <= f.end
            ),
            None,
        )
        if not entry:
            continue
        start, sid = entry
        touch = index[sid]
        channel = touch["source"]
        if f.source != "all" and f.source != channel:
            continue
        partial = start.date() + WINDOW > cutoff
        incomplete += int(partial)
        if partial and f.mature:
            continue
        cid = touch["campaign_id"]
        group = groups[start.strftime("%Y-%m"), channel]
        group["partial"] += int(partial)
        acquired = by_campaign[cid]
        new += int(first == start)
        acquisitions[channel] += 1
        first_reg = next((t for t, _, _, e, _ in events if e == "register"), None)
        progress = 0
        bad = False
        registered = False
        for t, _, _, name, event_sid in events:
            if t < start:
                continue
            if t.date() <= f.end:
                sessions.add(event_sid)
                monthly[t.strftime("%Y-%m")].add(visitor)
                daily[t.date().isoformat()].add(visitor)
                views += int(name == "page_view")
                registered |= name == "register"
            if t > start + WINDOW or name not in STAGES:
                continue
            step = STAGES.index(name)
            if step > progress:
                bad = True
            elif step == progress:
                total[step] += 1
                group[step] += 1
                acquired[step] += 1
                if step == 1 and first == start and t == first_reg:
                    sent[cid] += 1
                progress += 1
        registrations += int(registered)
        invalid += int(bad)
    for sid in sessions:
        devices[index[sid]["device_type"]] += 1
    valid = [durations[sid] for sid in sessions if durations[sid] is not None]
    channels = []
    spend = Decimal(0)
    for row in sorted(campaigns, key=lambda r: r["campaign_name"]):
        if f.source != "all" and row["channel"] != f.source:
            continue
        cid = row["_id"]
        a = by_campaign[cid]
        cost = allocation(row, f.start, eligible_end)
        if cost is not None:
            spend += cost
        channels.append(
            dict(
                campaign=row["campaign_name"],
                source=row["channel"],
                visitors=a[0],
                registered=a[1],
                funded=a[6],
                conversion=rate(a[6], a[0]),
                acquired=sent[cid],
                spend=round(float(cost), 2) if cost is not None else None,
                cac=round(float(cost / sent[cid]), 2)
                if sent[cid] and cost is not None
                else None,
            )
        )
    complete = (
        bool(channels)
        and all(row["spend"] is not None for row in channels)
        and set(by_campaign) <= set(r["_id"] for r in campaigns)
    )
    cohort = [
        dict(
            month=m,
            source=s,
            visitors=x[0],
            registered=x[1],
            funded=x[6],
            conversion=rate(x[6], x[0]),
            incomplete=x["partial"],
        )
        for (m, s), x in sorted(groups.items(), reverse=True)
    ]
    stats = dict(
        visitors=total[0],
        sessions=len(sessions),
        page_views=views,
        new=new,
        returning=total[0] - new,
        registered_in_period=registrations,
        average_seconds=round(mean(valid), 1) if valid else None,
        median_seconds=median(valid) if valid else None,
        missing_duration=len(sessions) - len(valid),
        incomplete=incomplete,
        invalid_order=invalid,
        overall=rate(total[6], total[0]),
        acquired=sum(sent.values()),
        spend=round(float(spend), 2) if complete else None,
        cac=round(float(spend / sum(sent.values())), 2)
        if complete and sum(sent.values())
        else None,
    )
    return dict(
        stats=stats,
        filters=f.model_dump(mode="json"),
        as_of=cutoff.isoformat(),
        stages=stages([total[i] for i in range(7)]),
        cohorts=cohort,
        campaigns=channels,
        daily={k: len(v) for k, v in sorted(daily.items())},
        monthly={k: len(v) for k, v in sorted(monthly.items())},
        devices=dict(devices),
        sources=dict(acquisitions),
    )


def report(c, f):
    active = c.finsight_app.datasets.find_one({"_id": "portfolio"})
    if not active:
        raise HTTPException(503, "No published demo")
    cutoff = date.fromisoformat(active["as_of"])
    if f.start > f.end or f.end > cutoff:
        raise HTTPException(
            422, "Choose an ordered range ending on or before " + str(cutoff)
        )
    return dict(
        version=active["active"],
        **summarize(*snapshot(c, active["active"], cutoff), f, cutoff),
    )


@router.get("/overview")
def overview(f: Filters = Depends(), c=Depends(client), user=Depends(access)):
    return wrap(report(c, f))


def download(c, user, label, tables):
    body = csv_zip(tables)
    c.finsight_app.audit.insert_one(
        dict(actor=user["email"], action=label + ".export", at=now())
    )
    return Response(
        body,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="FinSight-{label}.zip"'},
    )


def matrix(records):
    return (
        [list(records[0]), *[list(row.values()) for row in records]]
        if records
        else [["No data"]]
    )


@router.get("/export")
def export(f: Filters = Depends(), c=Depends(client), user=Depends(access)):
    data = report(c, f)
    tables = {key: matrix(data[key]) for key in ("stages", "cohorts", "campaigns")}
    for key in ("daily", "monthly", "devices", "sources"):
        tables[key] = [
            [key, "sessions" if key == "devices" else "visitors"],
            *data[key].items(),
        ]
    tables["summary"] = [
        ["DEMO-WEB", "Synthetic only"],
        ["version", data["version"]],
        ["as_of", data["as_of"]],
        *data["filters"].items(),
        *data["stats"].items(),
        ["window", "First visit in range + 30 days at most, UTC"],
        [
            "CAC",
            "Estimated INR spend per first registration from new visitors. Budgets prorated by eligible days.",
        ],
    ]
    return download(c, user, "marketing", tables)
