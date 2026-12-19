"""Authenticated, local-only routes for demo finance and data review."""

import hashlib
from tempfile import TemporaryFile
import secrets
from datetime import timedelta
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from starlette.background import BackgroundTask
from fastapi.responses import FileResponse, StreamingResponse
from fastapi import (
    Form,
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from pydantic import BaseModel, ConfigDict, Field
from pymongo import ReturnDocument

from . import intake as etl, operations

router = APIRouter(prefix="/api/v1")
hasher = PasswordHasher()


def wrap(data):
    return {
        "data": data,
        "meta": {"request_id": operations.request_id.get() or etl.uid()},
    }


def client(request: Request):
    c = getattr(request.app.state, "mongo", None)
    if c is None:
        raise HTTPException(503, "Start the local demo server")
    return c


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


@lru_cache(maxsize=1)
def dummy():
    return hasher.hash(secrets.token_urlsafe(24))


def limits(db):
    configured = db.settings.find_one({"_id": "limits"}) or {}
    return {
        "assistant_enabled": configured.get("assistant_enabled", True),
        "session_minutes": configured.get("session_minutes", 240),
        "upload_mb": configured.get("upload_mb", 50),
        "report_days": configured.get("report_days", 30),
    }


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=160)
    password: str = Field(min_length=1, max_length=256)


@router.post("/auth/login")
def login(body: Login, request: Request, response: Response, c=Depends(client)):
    db = c.finsight_app
    identity = body.email.strip().lower()
    key = sha(
        request.client.host
        + ":"
        + identity
        + ":"
        + str(int(etl.now().timestamp()) // 60)
    )
    attempts = db.login_attempts.find_one_and_update(
        {"_id": key},
        {
            "$inc": {"n": 1},
            "$setOnInsert": {"expires": etl.now() + timedelta(minutes=2)},
        },
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    if attempts["n"] > 10:
        raise HTTPException(429, "Please wait before trying again")
    user = (
        db.users.find_one({"login_email": identity})
        if identity.endswith("@gmail.com")
        else None
    )
    if user is None:
        user = db.users.find_one({"email": identity, "login_email": {"$exists": False}})
    encoded = user["password_hash"] if user else dummy()
    try:
        hasher.verify(encoded, body.password)
        valid = bool(user and user["active"])
    except VerificationError:
        valid = False
    if not valid:
        db.audit.insert_one(
            dict(actor="anonymous", action="login.denied", at=etl.now())
        )
        raise HTTPException(401, "Invalid credentials")
    identity = user["email"]
    ttl = limits(db)["session_minutes"]
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    db.sessions.delete_one({"_id": sha(request.cookies.get("fin_session", ""))})
    db.sessions.insert_one(
        dict(
            _id=sha(token),
            user_id=identity,
            csrf=csrf,
            expires_at=etl.now() + timedelta(minutes=ttl),
            auth_version=user.get("auth_version", 0),
        )
    )
    db.users.update_one({"email": identity}, {"$set": {"last_login": etl.now()}})
    db.audit.insert_one(dict(actor=identity, action="login", at=etl.now()))
    response.set_cookie(
        "fin_session",
        token,
        max_age=ttl * 60,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    return wrap(
        dict(role=user["role"], email=user.get("login_email", identity), csrf=csrf)
    )


def actor(request: Request, c=Depends(client)):
    db = c.finsight_app
    session = db.sessions.find_one(
        {
            "_id": sha(request.cookies.get("fin_session", "")),
            "expires_at": {"$gt": etl.now()},
        }
    )
    user = session and db.users.find_one({"email": session["user_id"], "active": True})
    if not user or session.get("auth_version", 0) != user.get("auth_version", 0):
        raise HTTPException(401, "Sign in again")
    if request.method != "GET" and not secrets.compare_digest(
        session["csrf"], request.headers.get("x-csrf-token", "")
    ):
        raise HTTPException(403, "Invalid request token")
    role = db.roles.find_one({"code": user["role"]})
    if not role:
        raise HTTPException(403, "Unknown role")
    return dict(
        role=user["role"],
        permissions=role["permissions"],
        email=user["email"],
        csrf=session["csrf"],
    )


def require(permission):
    def check(user=Depends(actor), c=Depends(client)):
        if permission not in user["permissions"]:
            c.finsight_app.audit.insert_one(
                dict(actor=user["email"], action="denied", at=etl.now())
            )
            raise HTTPException(403, "Permission denied")
        return user["email"]

    return check


@router.get("/auth/me")
def me(user=Depends(actor), c=Depends(client)):
    row = (
        c.finsight_app.users.find_one({"email": user["email"]}, {"login_email": 1})
        or {}
    )
    return wrap(dict(user, email=row.get("login_email", user["email"])))


@router.post("/auth/logout")
def logout(request: Request, user=Depends(actor), c=Depends(client)):
    c.finsight_app.sessions.delete_one({"_id": sha(request.cookies["fin_session"])})
    c.finsight_app.audit.insert_one(
        dict(actor=user["email"], action="logout", at=etl.now())
    )
    response = Response(status_code=204)
    response.delete_cookie("fin_session")
    return response


@router.get("/analytics/overview")
def overview(c=Depends(client), email=Depends(require("portfolio"))):
    snapshot = c.finsight_app.datasets.find_one({"_id": "portfolio"})
    if not snapshot:
        raise HTTPException(503, "Portfolio not loaded")
    return wrap(overview_totals(c, snapshot["active"], snapshot["as_of"]))


@lru_cache(maxsize=4)
def overview_totals(c, version, cutoff):
    match = {"version": version}
    db = c.finsight_finance

    def totals(collection, field):
        return list(
            collection.aggregate(
                [
                    {"$match": match},
                    {
                        "$group": {
                            "_id": "$status" if field == "principal" else None,
                            "n": {"$sum": 1},
                            "amount": {"$sum": "$" + field},
                        }
                    },
                ]
            )
        )

    result = totals(db.loans, "principal")
    collected = totals(db.repayments, "amount")
    monthly = db.loans.aggregate(
        [
            {"$match": match},
            {
                "$group": {
                    "_id": {
                        "$dateToString": {"date": "$disbursed_date", "format": "%Y-%m"}
                    },
                    "amount": {"$sum": "$principal"},
                    "loans": {"$sum": 1},
                }
            },
            {"$sort": {"_id": 1}},
        ]
    )
    return dict(
        monthly=[
            dict(month=r["_id"], amount=str(r["amount"]), loans=r["loans"])
            for r in monthly
        ],
        as_of=cutoff,
        currency="INR",
        type="synthetic",
        loans=sum(x["n"] for x in result),
        active=sum(x["n"] for x in result if x["_id"] == "active"),
        disbursed=str(sum(x["amount"].to_decimal() for x in result)),
        received=str(sum(x["amount"].to_decimal() for x in collected)),
    )


analyst = require("import")


@router.post("/datasets/import", status_code=202)
def upload(
    file: UploadFile,
    request: Request,
    mapping: str = Form("", max_length=400),
    contract: str = Form("transaction-v1", max_length=32),
    c=Depends(client),
    email=Depends(analyst),
):
    limit = limits(c.finsight_app)["upload_mb"] * 1024 * 1024
    if file.size is not None and file.size > limit:
        raise HTTPException(413, "File exceeds the admin upload limit.")
    return wrap(
        etl.ingest(
            c,
            request.app.state.storage,
            email,
            file.filename or "",
            file.file,
            [n.strip() for n in mapping.split(",")] if mapping.strip() else None,
            limit=limit,
            contract=contract,
        )
    )


def owned(db, vid, email):
    version = db.versions.find_one({"_id": vid, "owner": email})
    if not version:
        raise HTTPException(404, "Version unavailable")
    return version


@router.get("/datasets")
def datasets(c=Depends(client), email=Depends(analyst)):
    db = c.finsight_app
    versions = list(
        db.versions.find({"owner": email}, {"sample": 0}).sort("created", -1).limit(25)
    )
    active_jobs = [v["job"] for v in versions if v["state"] == "queued"]
    if active_jobs:
        jobs = {
            j["_id"]: j
            for j in db.jobs.find(
                {"_id": {"$in": active_jobs}, "owner": email, "status": "running"},
                {"status": 1, "rows_checked": 1},
            )
        }
        for version in versions:
            if version["job"] in jobs:
                version["job_status"] = "running"
                version["rows_checked"] = jobs[version["job"]].get("rows_checked", 0)
    return wrap(versions)


@router.get("/jobs/{job_id}")
def status(job_id: str, c=Depends(client), email=Depends(analyst)):
    job = c.finsight_app.jobs.find_one({"_id": job_id, "owner": email}, {"lease": 0})
    if not job:
        raise HTTPException(404, "Job unavailable")
    return wrap(job)


@router.get("/versions/{vid}/profile")
def profile(vid: str, c=Depends(client), email=Depends(analyst)):
    return wrap(owned(c.finsight_app, vid, email))


@router.post("/versions/{vid}/recipes")
def plan(
    vid: str,
    request: Request,
    standardize: bool = True,
    day_first: bool = False,
    grouped: bool = False,
    c=Depends(client),
    email=Depends(analyst),
):
    return wrap(
        etl.preview(
            c,
            request.app.state.storage,
            owned(c.finsight_app, vid, email),
            standardize,
            day_first,
            grouped,
        )
    )


def resolve_recipe(db, tag, email):
    recipe = db.recipes.find_one({"_id": tag})
    if not recipe:
        raise HTTPException(404, "Recipe unavailable")
    return recipe, owned(db, recipe["version"], email)


@router.get("/recipes/{tag}/quarantine.csv")
def quarantine_report(
    tag: str, request: Request, c=Depends(client), email=Depends(analyst)
):
    recipe, version = resolve_recipe(c.finsight_app, tag, email)
    rules = recipe["rules"]
    report = TemporaryFile(mode="w+b")
    try:
        report.write(b"record,rule\r\n")

        class CriticalIssues:
            def writerow(self, issue):
                record, rule, severity = issue
                if severity == "critical":
                    report.write(f"{record},{rule}\r\n".encode("ascii"))

        profile, _ = etl.scan(
            c,
            request.app.state.storage,
            version,
            rules["standardize"],
            day_first=rules.get("day_first", False),
            grouped=rules.get("grouped", False),
            issue_writer=CriticalIssues(),
        )
        if profile != recipe["profile"]:
            raise HTTPException(409, "Dataset changed. Create a new preview.")
        report.seek(0)
        c.finsight_app.audit.insert_one(
            dict(actor=email, action="export.quarantine", recipe=tag, at=etl.now())
        )
    except BaseException:
        report.close()
        raise

    return StreamingResponse(
        iter(lambda: report.read(65536), b""),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="quarantine.csv"',
            "Cache-Control": "no-store",
        },
        background=BackgroundTask(report.close),
    )


@router.post("/recipes/{tag}/approve")
def approve(tag: str, c=Depends(client), email=Depends(analyst)):
    db = c.finsight_app
    recipe, version = resolve_recipe(db, tag, email)
    if version["state"] != "review" or recipe["profile"]["accepted"] == 0:
        raise HTTPException(409, "Cannot approve")
    db.recipes.update_one({"_id": tag}, {"$set": {"approved": True, "reviewer": email}})
    db.audit.insert_one(dict(actor=email, action="approve", at=etl.now(), recipe=tag))
    return wrap({"approved": True})


@router.post("/recipes/{tag}/publish")
def release(tag: str, request: Request, c=Depends(client), email=Depends(analyst)):
    recipe, version = resolve_recipe(c.finsight_app, tag, email)
    return wrap(etl.publish(c, request.app.state.storage, version, recipe))


@router.get("/health/live")
def live():
    return wrap({"live": True})


@router.get("/health/ready")
def ready(request: Request, c=Depends(client)):
    if not operations.health(request.app.state, c)["ready"]:
        raise HTTPException(503, "Service is not ready. Please retry.")
    return wrap({"ready": True})


@router.get("/versions/{vid}/issues.csv")
def export_issues(
    vid: str, request: Request, c=Depends(client), email=Depends(analyst)
):
    version = owned(c.finsight_app, vid, email)
    if not version.get("issue_file"):
        raise HTTPException(404, "No issue file available")
    path = request.app.state.storage / (version["issue_file"] + ".csv")
    if not path.is_file():
        raise HTTPException(404, "Issue report unavailable")
    return FileResponse(path, media_type="text/csv", filename="review-issues.csv")


@router.post("/jobs/{job_id}/{action}")
def job_action(job_id: str, action: str, c=Depends(client), email=Depends(analyst)):
    return change_job(c, job_id, action, email)


def change_job(c, job_id, action, email, admin=False):
    if action not in ("retry", "cancel"):
        raise HTTPException(404, "Unsupported action")
    db = c.finsight_app
    retry = action == "retry"
    target = "queued" if retry else "cancelled"
    allowed = ["failed", "cancelled"] if retry else ["queued", "running"]
    with c.start_session() as s, s.start_transaction():
        job = db.jobs.find_one_and_update(
            {
                "_id": job_id,
                **({} if admin else {"owner": email}),
                "status": {"$in": allowed},
            },
            {
                "$set": {"status": target},
                "$unset": {"lease": "", "lease_until": "", "rows_checked": ""},
            },
            session=s,
        )
        if not job:
            raise HTTPException(409, "Cannot change this job")
        db.versions.update_one(
            {"_id": job["version"]}, {"$set": {"state": target}}, session=s
        )
        db.audit.insert_one(
            dict(
                actor=email,
                action="job." + action,
                at=etl.now(),
                job=job_id,
                target=job["owner"],
                status=target,
            ),
            session=s,
        )
    return wrap({"status": target})
