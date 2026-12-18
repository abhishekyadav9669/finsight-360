"""Owner-scoped local report queue with IST schedules and fenced worker leases."""

import calendar
from datetime import date, datetime, time, timedelta, timezone
import hashlib
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from .report_content import Spec, TITLES, ROLES, check, validate, content, metadata
from .report_render import render, MIME
from .workspace import client, actor, wrap, sha, limits
from .intake import now, uid

IST = timezone(timedelta(hours=5, minutes=30))
router = APIRouter(prefix="/api/v1/reports")
LEASE = timedelta(minutes=2)


class RequestJob(Spec):
    request_id: str = Field(pattern="^[A-Za-z0-9_-]{12,80}$")


class Schedule(Spec):
    cadence: Literal["daily", "weekly", "monthly"]
    first: date
    clock: str = Field(pattern="^([01][0-9]|2[0-3]):[0-5][0-9]$")
    enabled: bool = True


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)
    enabled: bool
    cadence: Literal["daily", "weekly", "monthly"]
    first: date
    clock: str = Field(pattern="^([01][0-9]|2[0-3]):[0-5][0-9]$")


def permitted(user=Depends(actor)):
    if user["role"] not in ROLES:
        raise HTTPException(403, "Reports unavailable for this role.")
    return user


def audit(db, who, action, key, s):
    db.audit.insert_one(
        dict(actor=who, action="report." + action, target=key, at=now()), session=s
    )


def occurrence(rule, after):
    first = date.fromisoformat(rule["first"])
    clock = time.fromisoformat(rule["clock"])
    local = after.astimezone(IST)
    if not date(2020, 1, 1) <= first <= date(2099, 12, 31):
        raise HTTPException(422, "Choose a start date from 2020 to 2099.")

    def instant(day):
        return datetime.combine(day, clock, IST)

    day = first
    if instant(day) <= local:
        if rule["cadence"] == "monthly":
            for offset in (0, 1):
                y, m = divmod(local.year * 12 + local.month - 1 + offset, 12)
                day = date(y, m + 1, min(first.day, calendar.monthrange(y, m + 1)[1]))
                if instant(day) > local:
                    break
        else:
            step = 7 if rule["cadence"] == "weekly" else 1
            day = first + timedelta(days=step * ((local.date() - first).days // step))
            if instant(day) <= local:
                day += timedelta(days=step)
    return instant(day).astimezone(timezone.utc)


def owned(db, key, user):
    row = db.reports.find_one({"_id": key, "owner": user["email"]})
    if not row:
        raise HTTPException(404, "Report unavailable.")
    check(user["role"], row["spec"]["type"])
    if row["role"] != user["role"]:
        raise HTTPException(403, "Role changed. Generate a new report.")
    return row


def job(key, spec, user, at, schedule=None):
    return dict(
        _id=key,
        owner=user["email"],
        role=user["role"],
        spec=spec,
        status="queued",
        attempts=0,
        created=at,
        schedule=schedule,
    )


@router.get("/catalog")
def catalog(user=Depends(permitted), c=Depends(client)):
    types = []
    for k in ROLES[user["role"]]:
        try:
            v, at = metadata(c, k)
        except HTTPException:
            continue
        types.append(dict(type=k, title=TITLES[k], version=v, cutoff=at))
    return wrap(
        dict(
            types=types,
            today=str(now().astimezone(IST).date()),
            report_days=limits(c.finsight_app)["report_days"],
        )
    )


@router.post("", status_code=202)
def create(body: RequestJob, c=Depends(client), user=Depends(permitted)):
    validate(body, user["role"], c)
    db = c.finsight_app
    key = sha(user["email"] + "|" + body.request_id)
    spec = body.model_dump(mode="json", exclude={"request_id"})
    try:
        with c.start_session() as s, s.start_transaction():
            db.reports.insert_one(job(key, spec, user, now()), session=s)
            audit(db, user["email"], "queued", key, s)
    except DuplicateKeyError:
        if owned(db, key, user)["spec"] != spec:
            raise HTTPException(409, "Request already used for another report.")
    return wrap(dict(job_id=key))


def listing(table, user, page, extra):
    q = {
        "owner": user["email"],
        "role": user["role"],
        "spec.type": {"$in": ROLES[user["role"]]},
        **extra,
    }
    rows = list(
        table.find(q, {"owner": 0, "token": 0, "lease": 0})
        .sort("created", -1)
        .skip((page - 1) * 10)
        .limit(10)
    )
    at = now()
    for item in rows:
        if item.get("status") == "ready" and item["expires"] <= at:
            item["status"] = "expired"
    return wrap(dict(items=rows, total=table.count_documents(q)))


@router.get("")
def history(
    page: int = Query(1, ge=1, le=10000), c=Depends(client), user=Depends(permitted)
):
    return listing(c.finsight_app.reports, user, page, {})


@router.get("/schedules")
def schedules(
    page: int = Query(1, ge=1, le=10000), c=Depends(client), user=Depends(permitted)
):
    return listing(c.finsight_app.report_schedules, user, page, {"retired": False})


@router.post("/schedules", status_code=201)
def schedule(body: Schedule, c=Depends(client), user=Depends(permitted)):
    validate(body, user["role"], c)
    db = c.finsight_app
    at = now()
    rule = body.model_dump(
        mode="json", include={"clock", "first", "cadence", "enabled"}
    )
    record = dict(
        _id=uid(),
        owner=user["email"],
        role=user["role"],
        created=at,
        revision=1,
        retired=False,
        timezone="Asia/Kolkata",
        next_run_at=occurrence(rule, at),
        spec=body.model_dump(mode="json", include=set(Spec.model_fields)),
        **rule,
    )
    with c.start_session() as s, s.start_transaction():
        db.report_schedules.insert_one(record, session=s)
        audit(db, user["email"], "scheduled", record["_id"], s)
    return wrap(dict(id=record["_id"], next_run_at=record["next_run_at"]))


def change(c, key, user, revision, fields):
    db = c.finsight_app
    with c.start_session() as s, s.start_transaction():
        item = db.report_schedules.find_one(
            {
                "_id": key,
                "owner": user["email"],
                "role": user["role"],
                "retired": False,
            },
            session=s,
        )
        if not item:
            raise HTTPException(404, "Schedule unavailable.")
        check(user["role"], item["spec"]["type"])
        if item["revision"] != revision:
            raise HTTPException(409, "Schedule changed. Refresh first.")
        if fields:
            fields["next_run_at"] = occurrence(fields, now())
        else:
            fields = dict(retired=True, enabled=False)
        db.report_schedules.update_one(
            {"_id": key}, {"$set": fields, "$inc": {"revision": 1}}, session=s
        )
        audit(
            db, user["email"], "retired" if fields.get("retired") else "edited", key, s
        )
    return wrap(True)


@router.patch("/schedules/{key}")
def edit(key: str, body: Edit, c=Depends(client), user=Depends(permitted)):
    return change(
        c, key, user, body.revision, body.model_dump(mode="json", exclude={"revision"})
    )


@router.delete("/schedules/{key}")
def retire(
    key: str, revision: int = Query(ge=1), c=Depends(client), user=Depends(permitted)
):
    return change(c, key, user, revision, None)


@router.post("/{key}/{action}")
def mutate(
    key: str,
    action: Literal["retry", "cancel"],
    c=Depends(client),
    user=Depends(permitted),
):
    db = c.finsight_app
    row = owned(db, key, user)
    retry = action == "retry"
    if retry:
        validate(Spec.model_validate(row["spec"]), user["role"], c)
    state = {"$in": ["failed", "cancelled"] if retry else ["queued", "generating"]}
    with c.start_session() as s, s.start_transaction():
        result = db.reports.update_one(
            {"_id": key, "status": state},
            {
                "$set": {"status": "queued" if retry else "cancelled"},
                "$unset": {"token": "", "lease": "", "error": ""},
            },
            session=s,
        )
        if result.modified_count != 1:
            raise HTTPException(409, "Job state changed. Refresh the list.")
        audit(db, user["email"], action, key, s)
    return wrap(True)


@router.delete("/{key}/file")
def delete_file(key: str, c=Depends(client), user=Depends(permitted)):
    """Remove the private artifact while preserving job identity and audit history."""
    db = c.finsight_app
    with c.start_session() as session:

        def remove(s):
            identity = {"_id": key, "owner": user["email"], "role": user["role"]}
            item = db.reports.find_one(identity, session=s)
            if not item:
                raise HTTPException(404, "Report unavailable.")
            check(user["role"], item["spec"]["type"])
            if item["status"] == "deleted":
                return
            if item["status"] != "ready" or item["expires"] <= now():
                raise HTTPException(409, "Only an available file can be removed.")
            db.report_files.delete_one({"_id": key}, session=s)
            db.reports.update_one(
                identity,
                {
                    "$set": {"status": "deleted", "deleted_at": now()},
                    "$unset": {"sha256": "", "size": "", "expires": ""},
                },
                session=s,
            )
            audit(db, user["email"], "deleted", key, s)

        session.with_transaction(remove)
    return wrap(True)


@router.get("/{key}/download")
def download(key: str, c=Depends(client), user=Depends(permitted)):
    db = c.finsight_app
    row = owned(db, key, user)
    if row["status"] != "ready" or row["expires"] <= now():
        raise HTTPException(409, "Report not ready or expired.")
    artifact = db.report_files.find_one({"_id": key})
    if not artifact or hashlib.sha256(artifact["body"]).hexdigest() != row["sha256"]:
        raise HTTPException(409, "Stored report failed integrity check.")
    fmt = row["spec"]["format"]
    audit(db, user["email"], "download", key, None)
    body = artifact["body"]
    return StreamingResponse(
        (body[i : i + 65536] for i in range(0, len(body), 65536)),
        media_type=MIME[fmt],
        headers={
            "Content-Length": str(len(body)),
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'attachment; filename="FinSight_{row["spec"]["type"]}_{key[:8]}.{fmt}"',
        },
    )


def dispatch(c, at):
    db = c.finsight_app
    with c.start_session() as s:

        def fire(session):
            rule = db.report_schedules.find_one(
                {"enabled": True, "retired": False, "next_run_at": {"$lte": at}},
                sort=[("next_run_at", 1)],
                session=session,
            )
            if not rule:
                return False
            stamp = rule["next_run_at"].astimezone(IST).date().isoformat()
            key = sha("schedule:" + rule["_id"] + ":" + stamp)
            who = rule["owner"]
            user = db.users.find_one(
                {"email": who, "role": rule["role"], "active": True}, session=session
            )
            if user:
                result = db.reports.update_one(
                    {"_id": key},
                    {"$setOnInsert": job(key, rule["spec"], user, at, rule["_id"])},
                    upsert=True,
                    session=session,
                )
                if result.upserted_id:
                    audit(db, who, "dispatched", key, session)
                patch = dict(next_run_at=occurrence(rule, at), last_run_id=key)
            else:
                patch = dict(enabled=False)
                audit(db, who, "schedule_blocked", rule["_id"], session)
            db.report_schedules.update_one(
                {"_id": rule["_id"]},
                {"$set": patch, "$inc": {"revision": 1}},
                session=session,
            )
            return True

        return s.with_transaction(fire)


def claim(db, at):
    return db.reports.find_one_and_update(
        {
            "$or": [
                {"status": "queued"},
                {"status": "generating", "lease": {"$lte": at}},
            ]
        },
        {
            "$set": {"status": "generating", "lease": at + LEASE, "token": uid()},
            "$inc": {"attempts": 1},
        },
        sort=[("created", 1)],
        return_document=ReturnDocument.AFTER,
    )


def finish(c, row, payload, error=None):
    db = c.finsight_app
    key = row["_id"]
    at = now()
    patch = (
        dict(status="failed", error=error)
        if error
        else dict(
            status="ready",
            sha256=hashlib.sha256(payload).hexdigest(),
            expires=at + timedelta(days=limits(db)["report_days"]),
            size=len(payload),
        )
    )
    with c.start_session() as s, s.start_transaction():
        match = db.reports.update_one(
            {
                "_id": key,
                "status": "generating",
                "token": row["token"],
                "lease": {"$gt": at},
            },
            {"$set": dict(patch, finished=at), "$unset": {"token": "", "lease": ""}},
            session=s,
        )
        if not match.modified_count:
            return False
        if not error:
            db.report_files.insert_one(
                dict(_id=key, body=payload, expires=patch["expires"]), session=s
            )
        audit(db, row["owner"], patch["status"], key, s)
    return True


def tick(c):
    db = c.finsight_app
    at = now()
    db.reports.update_many(
        {"status": "ready", "expires": {"$lte": at}}, {"$set": {"status": "expired"}}
    )
    dispatch(c, at)
    item = claim(db, at)
    if not item:
        return False
    try:
        if not db.users.find_one(
            {"email": item["owner"], "active": True, "role": item["role"]}
        ):
            raise HTTPException(403, "Role changed or account unavailable.")
        spec = Spec.model_validate(item["spec"])
        data = content(c, item["role"], spec, at)
        payload = render(data, spec.format)
        if not payload or len(payload) > 12000000:
            raise ValueError("Report outside allowed size")
    except HTTPException as e:
        return finish(c, item, None, str(e.detail))
    except Exception:
        return finish(c, item, None, "Generation failed. Check the source and retry.")
    return finish(c, item, payload)
