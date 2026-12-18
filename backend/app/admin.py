"""Local role administration. No API exposes password hashes or session tokens."""

import csv
import io
import re
from typing import Literal
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pymongo.errors import DuplicateKeyError
from .workspace import client, require, actor, hasher, wrap, sha, limits, change_job
from .intake import now
from .risk import bundle, active
from .operations import health

router = APIRouter(prefix="/api/v1")
manage = require("manage")
audit = require("audit")
Role = Literal["admin", "analyst", "risk", "manager", "marketing", "auditor"]
USER_FIELDS = {
    "_id": 0,
    "email": 1,
    "active": 1,
    "role": 1,
    "created": 1,
    "last_login": 1,
}
JOB_FIELDS = {
    "_id": 1,
    "owner": 1,
    "created": 1,
    "status": 1,
    "attempts": 1,
    "finished": 1,
    "version": 1,
}
AUDIT_FIELDS = (
    "at",
    "actor",
    "action",
    "target",
    "before_role",
    "after_role",
    "before_active",
    "after_active",
    "job",
    "version",
    "status",
    "duration_ms",
    "sessions_revoked",
    "session_minutes",
    "upload_mb",
    "report_days",
)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class NewUser(Strict):
    email: str = Field(max_length=100)
    role: Role
    password: str = Field(min_length=12, max_length=256, repr=False)

    @field_validator("email")
    @classmethod
    def demo_address(cls, v):
        v = v.strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}@demo[.]invalid", v):
            raise ValueError("Use a local demo address")
        return v

    @field_validator("password")
    @classmethod
    def nonblank(cls, v):
        if len(v.strip()) < 12:
            raise ValueError("Use at least 12 characters")
        return v


class Access(Strict):
    role: Role
    active: bool
    previous_role: Role
    previous_active: bool


class Credentials(Strict):
    current: str = Field(min_length=1, max_length=256, repr=False)
    new: str = Field(min_length=12, max_length=256, repr=False)


class Settings(Strict):
    assistant_enabled: bool | None = None
    session_minutes: int = Field(ge=15, le=1440)
    upload_mb: int = Field(ge=1, le=50)
    report_days: int | None = Field(None, ge=1, le=90)


def listing(collection, criteria, projection, page, size, order):
    total = collection.count_documents(criteria)
    docs = list(
        collection.find(criteria, projection)
        .sort(order)
        .skip((page - 1) * size)
        .limit(size)
    )
    return wrap(dict(items=docs, total=total, page=page, size=size))


@router.get("/admin/users")
def users(
    q: str = Query("", max_length=100),
    page: int = Query(1, ge=1, le=10000),
    size: int = Query(12, ge=1, le=100),
    c=Depends(client),
    email=Depends(manage),
):
    criteria = {"email": {"$regex": re.escape(q.strip().lower())}} if q else {}
    return listing(
        c.finsight_app.users, criteria, USER_FIELDS, page, size, [("email", 1)]
    )


@router.post("/admin/users", status_code=201)
def create(body: NewUser, c=Depends(client), email=Depends(manage)):
    db = c.finsight_app
    document = dict(
        email=body.email,
        role=body.role,
        active=True,
        created=now(),
        password_hash=hasher.hash(body.password),
    )
    try:
        with c.start_session() as s, s.start_transaction():
            db.users.insert_one(document, session=s)
            db.audit.insert_one(
                dict(
                    action="user.create",
                    actor=email,
                    target=body.email,
                    after_role=body.role,
                    after_active=True,
                    at=now(),
                ),
                session=s,
            )
    except DuplicateKeyError as exc:
        raise HTTPException(409, "Address already registered.") from exc
    return wrap({"email": body.email, "role": body.role, "active": True})


@router.patch("/admin/users/{address}")
def update(address: str, body: Access, c=Depends(client), email=Depends(manage)):
    db = c.finsight_app
    if address == email:
        raise HTTPException(409, "You cannot change your own access.")
    if (body.previous_role, body.previous_active) == (body.role, body.active):
        raise HTTPException(409, "No access change requested.")

    def apply(s):
        # Serialize access edits, including simultaneous changes by two administrators.
        db.settings.update_one(
            {"_id": "access_lock"}, {"$inc": {"revision": 1}}, upsert=True, session=s
        )
        if not db.users.find_one(
            {"email": email, "role": "admin", "active": True}, session=s
        ):
            raise HTTPException(403, "Administrator access required.")
        previous = db.users.find_one_and_update(
            {
                "email": address,
                "active": body.previous_active,
                "role": body.previous_role,
            },
            {
                "$set": {"active": body.active, "role": body.role},
                "$inc": {"auth_version": 1},
            },
            session=s,
        )
        if not previous:
            raise HTTPException(
                409, "Account changed or unavailable. Refresh and try again."
            )
        removed = db.sessions.delete_many({"user_id": address}, session=s).deleted_count
        db.audit.insert_one(
            dict(
                actor=email,
                target=address,
                action="user.access",
                before_role=previous["role"],
                after_role=body.role,
                before_active=previous["active"],
                after_active=body.active,
                sessions_revoked=removed,
                at=now(),
            ),
            session=s,
        )
        return wrap(
            dict(
                email=address,
                role=body.role,
                active=body.active,
                sessions_revoked=removed,
            )
        )

    with c.start_session() as s:
        return s.with_transaction(apply)


@router.post("/auth/change-password")
def change_password(
    body: Credentials, request: Request, c=Depends(client), user=Depends(actor)
):
    db = c.finsight_app
    email = user["email"]
    token = sha(request.cookies["fin_session"])
    row = db.users.find_one({"email": email, "active": True})
    if not row:
        raise HTTPException(401, "Sign in again")
    if len(body.new.strip()) < 12 or body.current == body.new:
        raise HTTPException(
            422, "Choose a different password with at least 12 characters."
        )
    try:
        hasher.verify(row["password_hash"], body.current)
    except VerificationError as exc:
        db.audit.insert_one(dict(actor=email, action="password.denied", at=now()))
        raise HTTPException(403, "Incorrect current password.") from exc
    hashed = hasher.hash(body.new)
    with c.start_session() as s, s.start_transaction():
        changed = db.users.update_one(
            {"email": email, "password_hash": row["password_hash"], "active": True},
            {"$set": {"password_hash": hashed}, "$inc": {"auth_version": 1}},
            session=s,
        )
        if not changed.modified_count:
            raise HTTPException(409, "Sign in again before changing the password.")
        if not db.sessions.update_one(
            {"_id": token, "user_id": email},
            {"$set": {"auth_version": row.get("auth_version", 0) + 1}},
            session=s,
        ).matched_count:
            raise HTTPException(401, "Sign in again.")
        removed = db.sessions.delete_many(
            {"user_id": email, "_id": {"$ne": token}}, session=s
        ).deleted_count
        db.audit.insert_one(
            dict(
                actor=email,
                action="password.change",
                at=now(),
                sessions_revoked=removed,
            ),
            session=s,
        )
    return wrap({"sessions_revoked": removed})


@router.get("/admin/roles")
def roles(c=Depends(client), email=Depends(manage)):
    return wrap(
        list(
            c.finsight_app.roles.find({}, {"_id": 0, "code": 1, "permissions": 1}).sort(
                "code", 1
            )
        )
    )


@router.get("/admin/jobs")
def jobs(
    status: Literal["", "queued", "running", "failed", "cancelled", "done"] = "",
    page: int = Query(1, ge=1, le=10000),
    size: int = Query(12, ge=1, le=100),
    c=Depends(client),
    email=Depends(manage),
):
    return listing(
        c.finsight_app.jobs,
        {"status": status} if status else {},
        JOB_FIELDS,
        page,
        size,
        [("created", -1), ("_id", -1)],
    )


@router.post("/admin/jobs/{job_id}/{action}")
def job(
    job_id: str,
    action: Literal["cancel", "retry"],
    c=Depends(client),
    email=Depends(manage),
):
    return change_job(c, job_id, action, email, admin=True)


@router.get("/admin/settings")
def settings(c=Depends(client), email=Depends(manage)):
    return wrap(limits(c.finsight_app))


@router.patch("/admin/settings")
def configure(body: Settings, c=Depends(client), email=Depends(manage)):
    changes = body.model_dump(exclude_none=True)
    db = c.finsight_app
    with c.start_session() as s, s.start_transaction():
        db.settings.update_one(
            {"_id": "limits"}, {"$set": changes}, upsert=True, session=s
        )
        db.audit.insert_one(
            dict(actor=email, at=now(), action="settings.update", **changes),
            session=s,
        )
    return wrap(changes)


@router.get("/admin/summary")
def summary(request: Request, c=Depends(client), email=Depends(audit)):
    db = c.finsight_app
    portfolio = db.datasets.find_one({"_id": "portfolio"}) or {}
    try:
        card, _, checksum = bundle()
        model = dict(
            version=card["version"],
            selected=card["selected"],
            active=active(c, checksum),
            test=card["models"][card["selected"]]["test"]["roc_auc"],
        )
    except HTTPException:
        model = None
    return wrap(
        dict(
            services=health(request.app.state, c),
            reports_pending=db.reports.count_documents(
                {"status": {"$in": ["queued", "generating"]}}
            ),
            accounts=db.users.count_documents({"active": True}),
            queued=db.jobs.count_documents({"status": {"$in": ["queued", "running"]}}),
            failed=db.jobs.count_documents({"status": "failed"}),
            events=db.audit.count_documents({}),
            snapshot=portfolio.get("active"),
            as_of=portfolio.get("as_of"),
            counts=portfolio.get("counts", {}),
            model=model,
            versions=db.versions.count_documents({}),
            published=db.versions.count_documents({"state": "published"}),
        )
    )


def criteria(action):
    return (
        {"action": {"$regex": re.escape(action.strip().lower())}}
        if action.strip()
        else {}
    )


@router.get("/admin/audit")
def events(
    action: str = Query("", max_length=60),
    page: int = Query(1, ge=1, le=10000),
    size: int = Query(12, ge=1, le=100),
    c=Depends(client),
    email=Depends(audit),
):
    return listing(
        c.finsight_app.audit,
        criteria(action),
        {"_id": 0, **dict.fromkeys(AUDIT_FIELDS, 1)},
        page,
        size,
        [("at", -1), ("_id", -1)],
    )


@router.get("/admin/audit.csv")
def evidence(
    action: str = Query("", max_length=60), c=Depends(client), email=Depends(audit)
):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(AUDIT_FIELDS)
    rows = (
        c.finsight_app.audit.find(
            criteria(action), {"_id": 0, **dict.fromkeys(AUDIT_FIELDS, 1)}
        )
        .sort([("at", -1), ("_id", -1)])
        .limit(5000)
    )
    for row in rows:
        values = [str(row.get(k, "")) for k in AUDIT_FIELDS]
        writer.writerow(
            [
                "'" + v if v.lstrip().startswith(("=", "-", "+", "@")) else v
                for v in values
            ]
        )
    c.finsight_app.audit.insert_one(dict(actor=email, at=now(), action="audit.export"))
    return Response(
        stream.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": "attachment; filename=FinSight_audit.csv",
        },
    )
