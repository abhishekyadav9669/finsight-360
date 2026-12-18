"""Read-only analytics snapshots and audited human review."""

from datetime import date, timedelta
from functools import lru_cache
import hashlib
import json
from pathlib import Path
from threading import Lock
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from .advanced_metrics import detect, fixture_score, forecast, profiles, segment, series
from .intake import now
from .marketing import download, matrix
from .portfolio import load
from .workspace import wrap, client, require, sha

router = APIRouter(prefix="/api/v1")
allowed = require("import")
Kind = Literal["segments", "forecast", "anomalies", "bank"]
ROOT = Path(__file__).resolve().parents[2]
METHOD = "demo-fin-ml-v1.1"
lock = Lock()


def bank_card():
    directory = ROOT / "models/bank"
    try:
        card = json.loads((directory / "card.json").read_bytes())
        manifest = json.loads((ROOT / "data/manifests/UCI-BM.json").read_bytes())
        if (
            card["dataset"] != "UCI-BM"
            or card["target"] != "y"
            or card["schema"] != 1
            or card["features"]
            != [
                "balance",
                "pdays",
                "previous",
                "default",
                "housing",
                "loan",
                "poutcome",
            ]
            or card["table_sha256"] != manifest["table_sha256"]
            or card["sha256"]
            != hashlib.sha256((directory / "model.json.gz").read_bytes()).hexdigest()
            or card["trainer_sha256"]
            != hashlib.sha256(
                (ROOT / "scripts/train_bank.py").read_bytes().replace(b"\r\n", b"\n")
            ).hexdigest()
        ):
            raise ValueError("Bank study mismatch")
        return dict(version=card["sha256"], **card)
    except (KeyError, ValueError, OSError, TypeError) as e:
        raise HTTPException(
            503, "Bank research unavailable. Check the study files."
        ) from e


def receipts(c, version, cutoff):
    db = c.finsight_finance
    dues = {
        s["_id"]: float(str(s["total_due"]))
        for s in db.repayment_schedules.find({"version": version}, {"total_due": 1})
    }
    rows = [
        dict(
            ref=r["external_id"],
            schedule=r["schedule_id"],
            paid_at=r["paid_at"],
            amount=float(str(r["amount"])),
            due=dues[r["schedule_id"]],
        )
        for r in db.repayments.find({"version": version, "payment_status": "success"})
        if r["paid_at"].date() <= cutoff
    ]
    return sorted(rows, key=lambda r: (r["paid_at"], r["ref"]))


@lru_cache(maxsize=6)
def compute(c, version, cutoff, kind):
    rows = load(c, version)
    report = dict(
        version=sha(METHOD + version + str(cutoff) + kind),
        snapshot=version,
        as_of=str(cutoff),
        method=METHOD,
        kind=kind,
    )
    if kind == "segments":
        report.update(segment(profiles(rows, cutoff)))
    else:
        history = series(rows, cutoff, cutoff - timedelta(days=729))
        if kind == "forecast":
            report.update(forecast(history))
        else:
            payments = receipts(c, version, cutoff)
            flags = detect(payments, history)
            for row in flags:
                row["id"] = sha(
                    report["version"] + row["reference"] + "|" + row["rule"]
                )
            report.update(flags=flags, payments=len(payments), fixture=fixture_score())
    # Preserve the exact computed results and the input version independently of review state.
    c.finsight_analytics.advanced.update_one(
        {"_id": report["version"]}, {"$setOnInsert": report}, upsert=True
    )
    return report


def current(c, kind):
    if kind == "bank":
        return bank_card()
    snap = c.finsight_app.datasets.find_one({"_id": "portfolio"})
    if not snap:
        raise HTTPException(503, "Portfolio not published")
    with lock:
        return compute(c, snap["active"], date.fromisoformat(snap["as_of"]), kind)


def reviewed(c, data):
    notes = {
        row["_id"]: row
        for row in c.finsight_app.anomaly_reviews.find({"version": data["version"]})
    }
    results = []
    for row in data["flags"]:
        note = notes.get(row["id"], {})
        results.append(
            dict(
                **row,
                status=note.get("status", "Open"),
                reason=note.get("reason", ""),
                revision=note.get("revision", 0),
            )
        )
    return results


@router.get("/advanced/{kind}")
def get_report(
    kind: Kind,
    page: int = Query(1, ge=1),
    status: Literal["All", "Open", "Reviewed", "False positive"] = "All",
    user=Depends(allowed),
    c=Depends(client),
):
    report = current(c, kind)
    if kind != "anomalies":
        return wrap(report)
    rows = reviewed(c, report)
    filtered = [r for r in rows if status == "All" or r["status"] == status]
    return wrap(
        dict(
            report,
            flags=filtered[10 * (page - 1) : 10 * page],
            total=len(rows),
            open=sum(r["status"] == "Open" for r in rows),
            matching=len(filtered),
            page=page,
        )
    )


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: str = Field(min_length=3, max_length=350)
    status: Literal["Reviewed", "False positive"]
    revision: int = Field(ge=0)


@router.post("/anomalies/{key}/review")
def review(key: str, body: Review, user=Depends(allowed), c=Depends(client)):
    data = current(c, "anomalies")
    if not any(r["id"] == key for r in data["flags"]):
        raise HTTPException(404, "Unknown alert in current snapshot")
    db = c.finsight_app
    with c.start_session() as s, s.start_transaction():
        latest = db.anomaly_reviews.find_one({"_id": key}, session=s)
        if (latest or {}).get("revision", 0) != body.revision:
            raise HTTPException(409, "Review changed. Refresh before saving.")
        doc = dict(
            status=body.status,
            reason=body.reason,
            revision=body.revision + 1,
            at=now(),
            actor=user,
            version=data["version"],
        )
        db.anomaly_reviews.replace_one({"_id": key}, doc, upsert=True, session=s)
        db.anomaly_history.insert_one(dict(target=key, **doc), session=s)
        db.audit.insert_one(
            dict(
                actor=user,
                action="anomaly.review",
                target=key,
                at=doc["at"],
                status=body.status,
            ),
            session=s,
        )
    return wrap(dict(revision=doc["revision"]))


@router.get("/advanced/{kind}/export")
def export(kind: Kind, version: str, c=Depends(client), user=Depends(allowed)):
    data = current(c, kind)
    if version != data["version"]:
        raise HTTPException(409, "Refresh the analysis before exporting")
    tables = {
        "source": [
            ["field", "value"],
            *[[k, v] for k, v in data.items() if isinstance(v, (int, str, float))],
        ]
    }
    if kind == "segments":
        tables.update(
            groups=matrix(data["groups"]), comparison=matrix(data["comparison"])
        )
    elif kind == "forecast":
        tables.update(
            history=[["month", "loans"], *data["history"].items()],
            future=matrix(data["future"]),
            comparison=matrix(data["comparison"]),
            backtest=matrix(data["backtest"]),
        )
    elif kind == "bank":
        tables["models"] = matrix(
            [
                dict(
                    model=k,
                    **{
                        x: y
                        for x, y in v["test"].items()
                        if isinstance(y, (float, int))
                    },
                )
                for k, v in data["models"].items()
            ]
        )
        tables["split"] = matrix(
            [dict(period=k, **v) for k, v in data["split"].items()]
        )
    else:
        tables["alerts"] = matrix(reviewed(c, data))
    return download(c, dict(email=user), "advanced-" + kind, tables)
