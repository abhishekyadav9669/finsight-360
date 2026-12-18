"""Analyst-only research SQL over approved, immutable synthetic tables."""

import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import time
from collections import Counter
from datetime import date
from functools import lru_cache
from pathlib import Path
from threading import BoundedSemaphore, Lock, Timer
import duckdb
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from scripts.query_worker import RELATIONS
from scripts.complaints import grouped as complaint_table
from .reporting import extract, clean
from .portfolio import context
from .intake import now
from .workspace import require, client, wrap, sha

ROOT = Path(__file__).resolve().parents[2]
router = APIRouter(prefix="/api/v1/sql")
access = require("import")
lock = Lock()
slots = BoundedSemaphore(2)
LIMIT = 5
TITLES = {
    "01": "Monthly funding",
    "02": "Approval by month",
    "03": "Collections",
    "04": "Overdue bands",
    "05": "Lender shares",
    "06": "Repeat borrowers",
    "07": "Channel conversion",
    "08": "Session funnel",
    "09": "Data quality",
    "10": "Outstanding principal",
    "11": "Complaint trends",
    "12": "Monthly growth",
}


def extra_tables(rows, c, version):
    counts = Counter((r["region"], r["app"]["customer_id"]) for r in rows if r["loan"])
    grouped = Counter((region, n) for (region, _), n in counts.items())
    visits = Counter()
    db = c.finsight_marketing
    # The generated fixture guarantees an ordered prefix of stages per session.
    funded = set(
        db.website_events.distinct(
            "session_id", {"version": version, "event_name": "disbursed"}
        )
    )
    for session in db.website_sessions.find({"version": version}, {"source": 1}):
        visits[session["source"], session["_id"] in funded] += 1
    research = c.finsight_research
    revision = research.datasets.find_one({"_id": "complaints"})["active"]
    return {
        "Complaints": complaint_table(research.complaints.find({"version": revision})),
        "Borrowers": [
            ["region", "issued_loans", "borrowers"],
            *[[r, n, v] for (r, n), v in sorted(grouped.items())],
        ],
        "Campaigns": [
            ["channel", "visits", "funded"],
            *[
                [k, visits[k, False] + visits[k, True], visits[k, True]]
                for k in sorted({k for k, _ in visits})
            ],
        ],
    }


@lru_cache(maxsize=2)
def build(c, version):
    ctx = context(start=date(2024, 12, 1), c=c, user={"role": "analyst"})
    if ctx[3]["snapshot"] != version:
        raise HTTPException(409, "Snapshot changed. Refresh the catalog.")
    tables = extract(ctx, c)
    tables.update(extra_tables(ctx[0], c, version))
    folder = tempfile.TemporaryDirectory(prefix="finsight-sql-")
    path = Path(folder.name) / "portfolio.duckdb"
    schema = {}
    with duckdb.connect(
        str(path), config={"threads": 1, "enable_external_access": False}
    ) as db:
        for name in sorted(RELATIONS):
            header, *records = tables[name]
            frame = pd.DataFrame(records, columns=header)
            db.register("input_data", frame)
            db.execute('CREATE TABLE "' + name + '" AS SELECT * FROM input_data')
            db.unregister("input_data")
            schema[name] = {"rows": len(records), "columns": header}
    return (
        folder,
        path,
        dict(
            schema=schema, version=version, as_of=ctx[3]["as_of"], start=ctx[3]["start"]
        ),
    )


def snapshot(c):
    snap = c.finsight_app.datasets.find_one({"_id": "portfolio"})
    if not snap:
        raise HTTPException(503, "Synthetic data unavailable")
    with lock:
        return build(c, snap["active"])


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    sql: str = Field(min_length=1, max_length=4000)
    version: str = Field(pattern="^[0-9a-f]{64}$")


class Save(Query):
    name: str = Field(min_length=1, max_length=60)


def run_child(path, sql, timeout=LIMIT):
    env = {k: v for k, v in os.environ.items() if k.upper() in {"SYSTEMROOT", "WINDIR"}}
    env.update(TEMP=str(path.parent), TMP=str(path.parent), OPENBLAS_NUM_THREADS="1")
    try:
        with subprocess.Popen(
            [sys.executable, "-I", str(ROOT / "scripts/query_worker.py"), str(path)],
            cwd=path.parent,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as job:
            # Cold Python and DuckDB startup can take seconds on Windows.
            # The worker cannot read SQL until after the ready handshake.
            startup = Timer(15, job.kill)
            startup.start()
            try:
                if job.stdout.readline(16).strip() != b"READY":
                    job.kill()
                    raise ValueError
            finally:
                startup.cancel()
            try:
                payload, _ = job.communicate(
                    input=json.dumps({"sql": sql}).encode("ascii"), timeout=timeout
                )
            except subprocess.TimeoutExpired:
                job.kill()
                job.communicate()
                raise
            if job.returncode != 0 or len(payload) > 1048576:
                raise ValueError
            result = json.loads(payload)
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(408, "Query exceeded five seconds.") from exc
    except (ValueError, OSError) as exc:
        raise HTTPException(503, "Query worker unavailable.") from exc
    if "error" in result:
        raise HTTPException(422, result["error"])
    return result


def process(c, email, body, action):
    handle, path, info = snapshot(c)
    if info["version"] != body.version:
        raise HTTPException(409, "Reload for the active snapshot.")
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "Query workers busy. Try again shortly.")
    start = time.perf_counter()
    status = "rejected"
    try:
        result = run_child(path, body.sql)
        status = "ok"
    finally:
        slots.release()
        elapsed = round((time.perf_counter() - start) * 1000)
        c.finsight_app.audit.insert_one(
            dict(
                actor=email,
                action="sql." + action,
                status=status,
                at=now(),
                duration_ms=elapsed,
                version=body.version,
                query_hash=sha(body.sql),
            )
        )
    return dict(**result, duration_ms=elapsed, version=body.version)


@router.get("/catalog")
def catalog(email=Depends(access), c=Depends(client)):
    info = snapshot(c)[2]
    queries = [
        dict(
            name="Q" + k + " " + v,
            sql=(ROOT / "sql" / ("Q" + k + ".sql")).read_text(encoding="utf8").strip(),
        )
        for k, v in TITLES.items()
    ]
    return wrap(dict(**info, examples=queries))


@router.post("/execute")
def execute(body: Query, email=Depends(access), c=Depends(client)):
    return wrap(process(c, email, body, "execute"))


@router.post("/export")
def download(body: Query, email=Depends(access), c=Depends(client)):
    data = process(c, email, body, "export")
    output = io.StringIO(newline="")
    csv.writer(output).writerows(
        [[clean(v) for v in row] for row in [data["columns"], *data["rows"]]]
    )
    return Response(
        output.getvalue().encode("utf-8-sig"),
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=FinSight_query.csv",
            "Cache-Control": "no-store",
        },
    )


@router.get("/saved")
def saved(email=Depends(access), c=Depends(client)):
    return wrap(
        list(
            c.finsight_app.sql_saved.find({"owner": email}, {"owner": 0})
            .sort("at", -1)
            .limit(50)
        )
    )


@router.post("/saved")
def save(body: Save, email=Depends(access), c=Depends(client)):
    process(c, email, body, "save")
    key = sha(email + "|" + body.name.casefold())
    table = c.finsight_app.sql_saved
    if table.count_documents({"owner": email}) >= 50 and not table.find_one(
        {"_id": key, "owner": email}
    ):
        raise HTTPException(409, "Remove a saved query first.")
    table.replace_one(
        {"_id": key, "owner": email},
        dict(
            _id=key,
            owner=email,
            name=body.name,
            sql=body.sql,
            version=body.version,
            at=now(),
        ),
        upsert=True,
    )
    return wrap({"name": body.name})


@router.delete("/saved/{key}")
def remove(key: str, email=Depends(access), c=Depends(client)):
    if not c.finsight_app.sql_saved.delete_one(
        {"_id": key, "owner": email}
    ).deleted_count:
        raise HTTPException(404, "Saved query unavailable")
    c.finsight_app.audit.insert_one(dict(actor=email, at=now(), action="sql.delete"))
    return wrap({"deleted": True})
