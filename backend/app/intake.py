"""Bounded local intake for the FinSight transaction CSV/JSON/XLSX contract."""

import csv
import hashlib
import io
import json
import re
import zipfile
from collections import Counter
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import sqlite3
from contextlib import closing, ExitStack
from bson import Decimal128
from fastapi import HTTPException
from openpyxl import load_workbook
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

FIELDS = "external_id customer_id date amount source event_key".split()
RECEIPT_FIELDS = "receipt_id customer_id payment_date amount channel".split()
CONTRACTS = {"transaction-v1": FIELDS, "receipt-v1": RECEIPT_FIELDS}
MAXIMUM = 50 * 1024 * 1024
PROGRESS_ROWS = 10_000


class LeaseLost(Exception):
    """The running job was cancelled or assigned to another worker."""


def now():
    return datetime.now(timezone.utc)


def uid():
    return uuid4().hex


def _json_rows(stream):
    """Read one flat JSON object at a time, including across input chunks."""

    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("Duplicate property")
        return dict(pairs)

    decoder = json.JSONDecoder(object_pairs_hook=unique, parse_float=str)
    buffer = ""

    def refill():
        nonlocal buffer
        block = stream.read(32768)
        buffer += block
        return bool(block)

    def peek():
        nonlocal buffer
        while True:
            buffer = buffer.lstrip(" \t\r\n")
            if buffer or not refill():
                return buffer[:1]

    if peek() != "[":
        raise ValueError("Expected array")
    buffer = buffer[1:]
    while True:
        if peek() != "{":
            raise ValueError("Expected object")
        while True:
            try:
                item, end = decoder.raw_decode(buffer)
                break
            except json.JSONDecodeError:
                if len(buffer) > 65536 or not refill():
                    raise
        if end > 65536:
            raise ValueError("Oversized object")
        yield item
        buffer = buffer[end:]
        sep = peek()
        buffer = buffer[1:]
        if sep == "]":
            if peek():
                raise ValueError("Trailing JSON")
            return
        if sep != ",":
            raise ValueError("Expected comma")


def parse(raw, ext, mapping=None):
    """Convenience for small byte fixtures. The upload and worker use iter_rows."""
    if not raw or len(raw) > MAXIMUM:
        raise ValueError("Invalid size")
    return list(iter_rows(io.BytesIO(raw), ext, mapping))


def iter_rows(stream, ext, mapping=None, contract="transaction-v1"):
    fields = CONTRACTS[contract]
    names = fields if mapping is None else mapping
    if (
        not isinstance(names, list)
        or len(names) != len(fields)
        or any(
            not isinstance(x, str)
            or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_ .-]{0,63}", x)
            for x in names
        )
        or len(set(names)) != len(fields)
    ):
        raise ValueError("Expected unique source names for the selected contract")

    with ExitStack() as stack:
        if ext in (".csv", ".json"):
            text = io.TextIOWrapper(stream, encoding="utf-8-sig", newline="")
            stack.callback(text.detach)
            if ext == ".csv":
                rows = csv.reader(text, strict=True)
                header = next(rows, [])
            else:

                def objects():
                    for item in _json_rows(text):
                        if set(item) != set(names):
                            raise ValueError("Unexpected fields")
                        yield [item[k] for k in names]

                rows = objects()
                header = names
        elif ext == ".xlsx":
            with zipfile.ZipFile(stream) as archive:
                if sum(x.file_size for x in archive.infolist()) > MAXIMUM or any(
                    "vbaproject" in n.lower() or "externallinks" in n.lower()
                    for n in archive.namelist()
                ):
                    raise ValueError("Unsupported workbook")
            book = load_workbook(stream, read_only=True, keep_links=False)
            stack.callback(book.close)
            if len(book.sheetnames) != 1 or len(book.worksheets) != 1:
                raise ValueError("Invalid worksheet layout")
            sheet = book.worksheets[0]
            if sheet.max_column not in (None, len(fields)):
                raise ValueError("Invalid worksheet width")
            sheet.reset_dimensions()

            def cells():
                for row in sheet.iter_rows():
                    if any(c.data_type in ("f", "e") for c in row):
                        raise ValueError("Formula or error in spreadsheet")
                    yield [c.value for c in row]

            rows = cells()
            header = next(rows, [])
        else:
            raise ValueError("Unsupported type")
        if len(header) != len(names) or set(header) != set(names):
            raise ValueError("Source header mismatch")
        order = [header.index(k) for k in names]
        count = 0
        for count, record in enumerate(rows, 1):
            if len(record) != len(fields) or count > 1_000_000:
                raise ValueError("Invalid record count or width")
            if any(isinstance(v, (list, dict, bool)) for v in record):
                raise ValueError("Unexpected value")
            values = [
                v.date().isoformat()
                if isinstance(v, datetime)
                else ""
                if v is None
                else str(v)
                for v in record
            ]
            for v in values:
                if (
                    len(v) > 128
                    or v.lstrip().startswith(("=", "+", "@"))
                    or "\x00" in v
                ):
                    raise ValueError("Unsafe cell")
                v.encode("utf8")
            record = dict(zip(FIELDS, [values[i] for i in order]))
            if contract == "receipt-v1":
                record["event_key"] = record["external_id"]
            yield record
        if not count:
            raise ValueError("No data")


def analyze(
    rows,
    customers,
    standardize=False,
    *,
    day_first=False,
    grouped=False,
    issue_writer=None,
    publish_rows=None,
    progress=None,
):
    """Bounded profile with private, temporary disk indexes, removed on close."""
    with closing(sqlite3.connect("")) as scratch:
        scratch.execute("PRAGMA temp_store=FILE")
        scratch.execute("PRAGMA cache_size=-8192")
        scratch.execute("CREATE TABLE ids (id TEXT PRIMARY KEY) WITHOUT ROWID")
        scratch.execute("CREATE TABLE events (id TEXT PRIMARY KEY) WITHOUT ROWID")
        scratch.execute(
            "CREATE TABLE data (external_id,customer_id,date,amount,source,event_key,cents INTEGER,accepted INTEGER)"
        )
        checks, counts, changes = Counter(), Counter(), Counter()
        sample = []

        def flag(i, rule, critical=True):
            severity = "critical" if critical else "warning"
            counts[rule] += 1
            if len(sample) < 100:
                sample.append(dict(row=i, rule=rule, severity=severity))
            if issue_writer is not None:
                issue_writer.writerow([i + 1, rule, severity])

        n = 0
        for n, record in enumerate(rows, 1):
            i = n - 1
            r = {k: v.strip() for k, v in record.items()}
            if r != record:
                changes["trimmed"] += 1
            errors = []
            if not all(r[k] for k in FIELDS if k != "source"):
                errors.append("missing_required")
            if (
                r["external_id"]
                and not scratch.execute(
                    "INSERT OR IGNORE INTO ids VALUES (?)", (r["external_id"],)
                ).rowcount
            ):
                errors.append("duplicate_id")
            if (
                r["event_key"]
                and not scratch.execute(
                    "INSERT OR IGNORE INTO events VALUES (?)", (r["event_key"],)
                ).rowcount
            ):
                errors.append("replayed_event")
            if r["customer_id"] not in customers:
                errors.append("broken_ref")
            else:
                checks["references"] += 1
            if not r["source"]:
                flag(i, "missing_optional", False)
            try:
                if day_first and re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", r["date"]):
                    d, m, y = map(int, r["date"].split("/"))
                    r["date"] = date(y, m, d).isoformat()
                    changes["dates_converted"] += 1
                elif date.fromisoformat(r["date"]).isoformat() != r["date"]:
                    raise ValueError
                checks["valid"] += 1
            except ValueError:
                errors.append("invalid_date")
            if grouped and re.fullmatch(
                r"-?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})(?:\.[0-9]{1,2})?",
                r["amount"],
            ):
                candidate = r["amount"].replace(",", "")
                if len(candidate.lstrip("-").split(".")[0]) <= 12:
                    r["amount"] = candidate
                    changes["amounts_converted"] += 1
            cents = None
            if not re.fullmatch(r"-?[0-9]{1,12}(?:\.[0-9]{1,2})?", r["amount"]):
                errors.append("invalid_amount")
            elif Decimal(r["amount"]) < 0:
                errors.append("negative")
            else:
                cents = int(Decimal(r["amount"]) * 100)
                checks["valid"] += 1
                checks["amounts"] += 1
            for rule in errors:
                flag(i, rule)
            if not errors:
                checks["accepted"] += 1
                if standardize:
                    normalized = r["source"].lower() or "unknown"
                    if normalized != r["source"]:
                        changes["sources_standardized"] += 1
                    r["source"] = normalized
            scratch.execute(
                "INSERT INTO data VALUES (?,?,?,?,?,?,?,?)",
                (*[r[k] for k in FIELDS], cents, int(not errors)),
            )
            if progress and n % PROGRESS_ROWS == 0:
                progress(n)
        if not n:
            raise ValueError("No data")
        fields = {}
        for name in FIELDS:
            missing, distinct = scratch.execute(
                f"SELECT sum({name}=''), count(distinct nullif({name},'')) FROM data"
            ).fetchone()
            fields[name] = dict(
                nulls=missing,
                null_pct=100 * missing / n,
                distinct=distinct,
                kind={"date": "date", "amount": "decimal"}.get(name, "text"),
            )
        q = {}
        if checks["amounts"]:
            scratch.execute(
                "CREATE INDEX amounts ON data(cents) WHERE cents IS NOT NULL"
            )
            for key in (0, 0.25, 0.5, 0.75, 1):
                pos = (checks["amounts"] - 1) * key
                pair = scratch.execute(
                    "SELECT cents FROM data WHERE cents IS NOT NULL ORDER BY cents LIMIT 2 OFFSET ?",
                    (int(pos),),
                ).fetchall()
                q[str(key)] = (
                    pair[0][0] + (pair[-1][0] - pair[0][0]) * (pos - int(pos))
                ) / 100
            low, high = q["0.25"], q["0.75"]
            spread = 1.5 * (high - low)
            for (idx,) in scratch.execute(
                "SELECT rowid-1 FROM data WHERE cents < ? OR cents > ? ORDER BY rowid",
                ((low - spread) * 100, (high + spread) * 100),
            ):
                flag(idx, "outlier", False)

        def fraction(a, b):
            return dict(numerator=a, denominator=b, value=a / b if b else None)

        scores = dict(
            completeness=fraction(
                5 * n - sum(v["nulls"] for k, v in fields.items() if k != "source"),
                5 * n,
            ),
            uniqueness=fraction(
                fields["external_id"]["distinct"], n - fields["external_id"]["nulls"]
            ),
            validity=fraction(checks["valid"], 2 * n),
            consistency=fraction(checks["references"], n),
        )
        result = dict(
            rows=n,
            columns=fields,
            quantiles=q,
            scores=scores,
            accepted=checks["accepted"],
            quarantined=n - checks["accepted"],
            issues=dict(counts),
            changes=dict(changes),
        )

        def accepted_rows():
            for row in scratch.execute(
                "SELECT external_id,customer_id,date,amount,source,event_key FROM data WHERE accepted=1 ORDER BY rowid"
            ):
                item = dict(zip(FIELDS, row))
                item["amount"] = Decimal128(Decimal(item["amount"]))
                yield item

        if publish_rows:
            publish_rows(result, accepted_rows())
        return result, sample


def ingest(
    client,
    storage,
    owner,
    filename,
    raw,
    mapping=None,
    *,
    limit=MAXIMUM,
    contract="transaction-v1",
):
    if contract not in CONTRACTS:
        raise HTTPException(422, "Unknown dataset type")
    if (
        not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_ .-]{0,110}", filename)
        or ".." in filename
    ):
        raise HTTPException(400, "Unsafe file name")
    ext = Path(filename).suffix.lower()
    if ext not in (".csv", ".json", ".xlsx"):
        raise HTTPException(422, "Unsupported file format")
    storage.mkdir(parents=True, exist_ok=True)
    source = io.BytesIO(raw) if isinstance(raw, bytes) else raw
    temporary = storage / (uid() + ".part")
    try:
        checksum = hashlib.sha256()
        size = 0
        with temporary.open("xb") as out:
            while chunk := source.read(256 * 1024):
                size += len(chunk)
                if size > min(limit, MAXIMUM):
                    raise HTTPException(413, "File exceeds the admin upload limit.")
                checksum.update(chunk)
                out.write(chunk)
        try:
            with temporary.open("rb") as fp:
                for _ in iter_rows(fp, ext, mapping, contract):
                    pass
        except Exception as e:
            raise HTTPException(
                422,
                "Expected CSV, JSON or XLSX using the selected dataset fields. Check headers, row widths and unsafe cells.",
            ) from e
        digest = checksum.hexdigest()
        path = storage / (digest + ext)
        if path.exists():
            with path.open("rb") as fp:
                if hashlib.file_digest(fp, "sha256").hexdigest() != digest:
                    raise HTTPException(409, "Stored content mismatch")
        else:
            temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    db = client.finsight_app
    schema = contract
    if mapping and mapping != CONTRACTS[contract]:
        schema += ":" + hashlib.sha256(json.dumps(mapping).encode()).hexdigest()
    filter_ = {"owner": owner, "schema": schema, "sha256": digest}
    version, job = uid(), uid()
    try:
        with client.start_session() as session, session.start_transaction():
            db.versions.insert_one(
                dict(
                    _id=version,
                    **filter_,
                    ext=ext,
                    mapping=mapping or CONTRACTS[contract],
                    contract=contract,
                    state="queued",
                    created=now(),
                    job=job,
                ),
                session=session,
            )
            db.jobs.insert_one(
                dict(
                    _id=job,
                    owner=owner,
                    status="queued",
                    version=version,
                    created=now(),
                ),
                session=session,
            )
            db.audit.insert_one(
                dict(actor=owner, action="import", at=now(), version=version),
                session=session,
            )
    except DuplicateKeyError:
        original = db.versions.find_one(filter_)
        return {"version": original["_id"], "job": original["job"], "duplicate": True}
    return {"version": version, "job": job, "duplicate": False}


def scan(
    client,
    storage,
    version,
    standardize=False,
    *,
    day_first=False,
    grouped=False,
    issue_writer=None,
    publish_rows=None,
    progress=None,
):
    path = storage / (version["sha256"] + version["ext"])
    with path.open("rb") as fp:
        if hashlib.file_digest(fp, "sha256").hexdigest() != version["sha256"]:
            raise ValueError("Checksum mismatch")
        fp.seek(0)
        snapshot = client.finsight_app.datasets.find_one({"_id": "portfolio"})["active"]
        customers = set(
            client.finsight_finance.customers.distinct(
                "external_id", {"version": snapshot}
            )
        )

        def publish_checked(result, records):
            result["portfolio"] = snapshot
            publish_rows(result, records)

        with closing(
            iter_rows(
                fp,
                version["ext"],
                version.get("mapping"),
                version.get("contract", "transaction-v1"),
            )
        ) as rows:
            result, sample = analyze(
                rows,
                customers,
                standardize,
                day_first=day_first,
                grouped=grouped,
                issue_writer=issue_writer,
                publish_rows=publish_checked if publish_rows else None,
                progress=progress,
            )
        result["portfolio"] = snapshot
        return result, sample


def work_once(client, storage, heartbeat=None):
    """A stale worker can neither finish nor replace a newer attempt."""
    db = client.finsight_app
    lease = uid()
    job = db.jobs.find_one_and_update(
        {
            "$or": [
                {"status": "queued"},
                {"status": "running", "lease_until": {"$lte": now()}},
                {"status": "running", "lease_until": {"$exists": False}},
            ]
        },
        {
            "$set": {
                "status": "running",
                "lease": lease,
                "lease_until": now() + timedelta(minutes=10),
                "rows_checked": 0,
            },
            "$inc": {"attempts": 1},
        },
        sort=[("created", 1)],
        return_document=ReturnDocument.AFTER,
    )
    if not job:
        return False
    token = {"_id": job["_id"], "lease": lease, "status": "running"}
    identifier = {"_id": job["version"]}

    def checked(rows):
        instant = now()
        updated = db.jobs.update_one(
            {**token, "lease_until": {"$gt": instant}},
            {
                "$set": {
                    "rows_checked": rows,
                    "lease_until": instant + timedelta(minutes=10),
                }
            },
        )
        if not updated.matched_count:
            raise LeaseLost
        if heartbeat:
            heartbeat()

    try:
        issue_path = storage / (lease + ".csv")
        try:
            with issue_path.open("x", newline="", encoding="utf8") as stream:
                out = csv.writer(stream)
                out.writerow(["record", "rule", "severity"])
                result, issues = scan(
                    client,
                    storage,
                    db.versions.find_one(identifier),
                    issue_writer=out,
                    progress=checked,
                )
        except Exception:
            issue_path.unlink(missing_ok=True)
            raise
        with client.start_session() as s, s.start_transaction():
            changed = db.jobs.update_one(
                {**token, "lease_until": {"$gt": now()}},
                {
                    "$set": {
                        "status": "done",
                        "finished": now(),
                        "rows_checked": result["rows"],
                    },
                    "$unset": {"lease": "", "lease_until": ""},
                },
                session=s,
            )
            if not changed.modified_count:
                # Only this worker owns this unreferenced temporary file.
                (storage / (lease + ".csv")).unlink(missing_ok=True)
                return True
            db.audit.insert_one(
                dict(
                    actor="worker",
                    action="job.done",
                    target=job["owner"],
                    job=job["_id"],
                    version=job["version"],
                    at=now(),
                ),
                session=s,
            )
            db.versions.update_one(
                identifier,
                {
                    "$set": {
                        "profile": result,
                        "sample": issues[:100],
                        "issue_file": lease,
                        "state": "review",
                    }
                },
                session=s,
            )
    except LeaseLost:
        return True
    except Exception:
        with client.start_session() as s, s.start_transaction():
            if db.jobs.update_one(
                {**token, "lease_until": {"$gt": now()}},
                {
                    "$set": {"status": "failed"},
                    "$unset": {"lease": "", "lease_until": ""},
                },
                session=s,
            ).modified_count:
                db.audit.insert_one(
                    dict(
                        actor="worker",
                        action="job.failed",
                        target=job["owner"],
                        job=job["_id"],
                        version=job["version"],
                        at=now(),
                    ),
                    session=s,
                )
                db.versions.update_one(
                    identifier, {"$set": {"state": "failed"}}, session=s
                )
        raise
    return True


def preview(client, storage, version, standardize, day_first=False, grouped=False):
    result, issues = scan(
        client, storage, version, standardize, day_first=day_first, grouped=grouped
    )
    rules = dict(
        trim=True,
        quarantine=True,
        standardize=standardize,
        day_first=day_first,
        grouped=grouped,
    )
    fingerprint = hashlib.sha256(
        json.dumps([version["_id"], rules, result], sort_keys=True).encode()
    ).hexdigest()
    client.finsight_app.recipes.update_one(
        {"_id": fingerprint},
        {
            "$setOnInsert": dict(
                version=version["_id"],
                hash=fingerprint,
                rules=rules,
                profile=result,
                approved=False,
            )
        },
        upsert=True,
    )
    return dict(recipe=fingerprint, profile=result, rules=rules, issues=issues[:100])


def publish(client, storage, version, recipe):
    if not recipe["approved"] or recipe["version"] != version["_id"]:
        raise HTTPException(409, "Approval required")
    db = client.finsight_app
    tag = recipe["hash"]
    if db.versions.find_one({"_id": version["_id"], "published": tag}):
        return recipe["profile"]
    records = client.finsight_analytics.records

    def write_batches(result, accepted):
        if result != recipe["profile"] or not result["accepted"]:
            raise HTTPException(409, "Review required")
        from pymongo import ReplaceOne

        bulk = []
        for record in accepted:
            criteria = {"version": tag, "external_id": record["external_id"]}
            bulk.append(ReplaceOne(criteria, dict(record, version=tag), upsert=True))
            if len(bulk) == 1000:
                records.bulk_write(bulk)
                bulk = []
        if bulk:
            records.bulk_write(bulk)

    rules = recipe["rules"]
    result, _ = scan(
        client,
        storage,
        version,
        rules["standardize"],
        day_first=rules.get("day_first", False),
        grouped=rules.get("grouped", False),
        publish_rows=write_batches,
    )
    if records.count_documents({"version": tag}) != result["accepted"]:
        raise ValueError("Count mismatch")

    def commit(s):
        changed = db.versions.update_one(
            {"_id": version["_id"], "state": "review"},
            {"$set": {"state": "published", "published": tag}},
            session=s,
        )
        if not changed.modified_count:
            raise HTTPException(409, "Already published")
        db.datasets.update_one(
            {"_id": "import-" + version["owner"]},
            {
                "$set": {
                    "name": "Reviewed transactions",
                    "active": tag,
                    "parent": version["_id"],
                    "counts": result,
                }
            },
            upsert=True,
            session=s,
        )
        db.audit.insert_one(
            dict(actor=version["owner"], action="publish", at=now(), recipe=tag),
            session=s,
        )

    with client.start_session() as session:
        session.with_transaction(commit)
    return result
