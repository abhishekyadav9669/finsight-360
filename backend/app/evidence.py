"""Manually sourced comparisons and human-reviewed marketing findings."""

from datetime import date
import os
from typing import Literal, Annotated
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator
from .intake import now, uid
from .marketing import access, client, actor, wrap, report, Filters, download, matrix

router = APIRouter(prefix="/api/v1/marketing")
Text = Annotated[str, Field(min_length=1, max_length=600)]
STALE_DAYS = int(os.getenv("FIN_RESEARCH_DAYS", "90"))


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    company: Text
    product: Text
    country: Text
    metric: Literal["Interest", "Fee", "Tenure", "Onboarding", "Category"]
    value: Text | None = None
    unit: Literal[
        "Annual APR",
        "Annual nominal",
        "Monthly nominal",
        "INR",
        "Months",
        "Years",
        "Text",
    ]
    basis: Literal["Fixed", "Variable", "Unknown", "Not applicable"]
    source: HttpUrl
    accessed: date
    effective: date
    notes: Text
    evidence: Text
    fictional: bool

    @model_validator(mode="after")
    def valid(self):
        choices = {
            "Interest": ["Annual APR", "Annual nominal", "Monthly nominal"],
            "Fee": ["INR"],
            "Tenure": ["Months", "Years"],
        }
        if self.unit not in choices.get(self.metric, ["Text"]) or (
            self.metric == "Interest"
        ) == (self.basis == "Not applicable"):
            raise ValueError("Incompatible unit or basis")
        if (
            self.accessed > now().date()
            or (not self.fictional and str(self.source.host).endswith(".invalid"))
            or self.source.username
            or self.source.password
            or self.source.scheme != "https"
        ):
            raise ValueError("Use public HTTPS links and a valid access date")
        return self


def writer(user=Depends(access)):
    if not {"manage", "marketing"}.intersection(user["permissions"]):
        raise HTTPException(403, "Marketing editor required")
    return user


def audit(c, s, user, action, key):
    c.finsight_app.audit.insert_one(
        dict(actor=user["email"], action=action, at=now(), target=key), session=s
    )


def record(c, user, body, previous=None):
    db = c.finsight_app
    with c.start_session() as s, s.start_transaction():
        doc = dict(_id=uid(), revision=1, history=[], retired=False)
        if previous:
            key, revision = previous
            doc = db.observations.find_one(
                {"_id": key, "revision": revision, "retired": False}, session=s
            )
            if not doc:
                raise HTTPException(409, "Record changed or retired. Refresh first.")
            doc["history"].append({k: v for k, v in doc.items() if k != "history"})
            doc["revision"] += 1
        if body:
            doc.update(body.model_dump(mode="json"))
        doc.update(at=now(), retired=body is None)
        db.observations.replace_one({"_id": doc["_id"]}, doc, upsert=True, session=s)
        audit(
            c,
            s,
            user,
            "observation.retire" if not body else "observation.save",
            doc["_id"],
        )
    return wrap(doc)


@router.post("/evidence")
def create(body: Evidence, c=Depends(client), user=Depends(writer)):
    return record(c, user, body)


@router.put("/evidence/{key}/{revision}")
def update(
    key: str, revision: int, body: Evidence, c=Depends(client), user=Depends(writer)
):
    return record(c, user, body, (key, revision))


@router.delete("/evidence/{key}/{revision}")
def retire(key: str, revision: int, c=Depends(client), user=Depends(writer)):
    return record(c, user, None, (key, revision))


def observations(c):
    rows = list(c.finsight_app.observations.find().sort("at", -1))
    for row in rows:
        row["stale"] = (
            now().date() - date.fromisoformat(row["accessed"])
        ).days > STALE_DAYS
    return rows


@router.get("/evidence")
def evidence(c=Depends(client), user=Depends(access)):
    return wrap(dict(days=STALE_DAYS, items=observations(c)))


@router.get("/evidence/export")
def export(c=Depends(client), user=Depends(access)):
    records = [
        {k: r[k] for k in (*Evidence.model_fields, "revision", "retired", "stale")}
        for r in observations(c)
    ]
    return download(c, user, "research", {"sources": matrix(records)})


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    filters: Filters
    version: str
    observed: Text
    limitation: Text
    hypothesis: Text
    recommendation: Text
    verification: Text


@router.post("/findings")
def submit(body: Finding, c=Depends(client), user=Depends(access)):
    data = report(c, body.filters)
    if data["version"] != body.version:
        raise HTTPException(409, "Snapshot changed. Reload.")
    if not data["stats"]["visitors"]:
        raise HTTPException(422, "Empty cohort")
    doc = dict(
        _id=uid(),
        owner=user["email"],
        approved=False,
        metric="DEMO-WEB.funded_pct.v1",
        reference="marketing/overview",
        as_of=data["as_of"],
        result=data["stats"]["overall"],
        chart=data["stages"],
        at=now(),
        **body.model_dump(mode="json"),
    )
    with c.start_session() as s, s.start_transaction():
        c.finsight_app.findings.insert_one(doc, session=s)
        audit(c, s, user, "finding.submit", doc["_id"])
    return wrap(doc["_id"])


@router.get("/findings")
def findings(c=Depends(client), user=Depends(actor)):
    if "manage" in user["permissions"]:
        q = {}
    elif user["role"] == "manager":
        q = {"approved": True}
    else:
        access(user, c)
        q = {"owner": user["email"]}
    return wrap(list(c.finsight_app.findings.find(q, {"owner": 0}).sort("at", -1)))


@router.post("/findings/{key}/approve")
def approve(key: str, c=Depends(client), user=Depends(actor)):
    if "manage" not in user["permissions"]:
        raise HTTPException(403, "Admin review required")
    with c.start_session() as s, s.start_transaction():
        match = c.finsight_app.findings.update_one(
            {"_id": key, "approved": False, "owner": {"$ne": user["email"]}},
            {"$set": {"approved": True, "reviewed_at": now()}},
            session=s,
        )
        if not match.modified_count:
            raise HTTPException(409, "Requires an unapproved finding by another author")
        audit(c, s, user, "finding.approve", key)
    return wrap(True)
