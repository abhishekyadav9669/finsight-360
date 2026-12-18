"""Validate generated CSVs, seed demo users once and atomically activate one portfolio."""

import csv
import hashlib
import json
import secrets
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

from argon2 import PasswordHasher
from bson import Decimal128
from pymongo import InsertOne, ReplaceOne

from scripts.generate_data import generate
from scripts.local_db import ROOT, STATE, replica

ROLES = {
    "admin": ["manage", "audit", "portfolio", "import"],
    "analyst": ["portfolio", "import"],
    "risk": ["portfolio", "risk"],
    "manager": ["portfolio"],
    "marketing": ["marketing"],
    "auditor": ["audit"],
}
TABLES = "customers lenders loan_products loan_applications loans repayment_schedules repayments transactions campaigns website_sessions website_events".split()
REFS = dict(
    customer_id="customers",
    product_id="loan_products",
    application_id="loan_applications",
    lender_id="lenders",
    loan_id="loans",
    schedule_id="repayment_schedules",
    repayment_id="repayments",
    campaign_id="campaigns",
    session_id="website_sessions",
)
MONEY = set(
    "income_monthly existing_monthly_debt rate_min rate_max requested_amount principal annual_rate principal_due interest_due total_due amount principal_paid interest_paid spend".split()
)
NUMBERS = set(
    "min_tenure_months max_tenure_months requested_tenure_months tenure_months installment_no sequence_no".split()
)


def configure(db, name, required, properties):
    rule = {
        "$jsonSchema": {
            "bsonType": "object",
            "required": required,
            "properties": properties,
        }
    }
    if name in db.list_collection_names():
        db.command(
            "collMod",
            name,
            validator=rule,
            validationLevel="strict",
            validationAction="error",
        )
    else:
        db.create_collection(name, validator=rule)
    return db[name]


def migration(client):
    db = client.finsight_app
    for name, fields in {
        "users": "email password_hash active role",
        "roles": "code permissions",
        "sessions": "user_id expires_at",
        "datasets": "name",
        "sql_saved": "owner name sql version at",
        "active_models": "version card_sha256 at actor",
        "versions": "owner sha256 state",
        "jobs": "version status",
        "audit": "actor action at",
        "recipes": "version hash rules",
    }.items():
        fields = fields.split()
        configure(
            db,
            name,
            fields,
            {
                k: {
                    "bsonType": {
                        "active": "bool",
                        "permissions": "array",
                        "expires_at": "date",
                        "at": "date",
                        "rules": "object",
                    }.get(k, "string")
                }
                for k in fields
            },
        )
    db.settings.update_one(
        {"_id": "limits"},
        {"$setOnInsert": {"session_minutes": 240, "upload_mb": 50}},
        upsert=True,
    )
    db.settings.update_one(
        {"_id": "access_lock"}, {"$setOnInsert": {"revision": 0}}, upsert=True
    )
    db.audit.create_index([("action", 1), ("at", -1)])
    db.sessions.create_index("user_id")
    db.users.create_index("email", unique=True)
    db.roles.create_index("code", unique=True)
    db.sessions.create_index("expires_at", expireAfterSeconds=0)
    db.versions.create_index([("owner", 1), ("sha256", 1), ("schema", 1)], unique=True)
    db.jobs.create_index([("status", 1), ("created", 1)])
    db.audit.create_index("at")
    db.assistant_limits.create_index("expires", expireAfterSeconds=0)
    db.reports.create_index([("owner", 1), ("created", -1)])
    db.reports.create_index([("status", 1), ("lease", 1)])
    db.report_schedules.create_index([("enabled", 1), ("next_run_at", 1)])
    db.report_schedules.create_index([("owner", 1), ("created", -1)])
    db.report_files.create_index("expires", expireAfterSeconds=0)
    db.anomaly_reviews.create_index("version")
    db.anomaly_history.create_index([("target", 1), ("revision", 1)], unique=True)
    db.observations.create_index("at")
    db.findings.create_index("at")
    db.login_attempts.create_index("expires", expireAfterSeconds=0)
    client.finsight_analytics.records.create_index(
        [("version", 1), ("external_id", 1)], unique=True
    )
    db.migrations.update_one(
        {"_id": "001"},
        {"$setOnInsert": {"applied": datetime.now(timezone.utc)}},
        upsert=True,
    )


def configure_local_logins(db, folder):
    """Keep report ownership on the original account while changing its sign-in."""
    path = folder / "demo-logins.json"
    original = json.loads(path.read_text(encoding="utf8"))
    credentials = {}
    for role in ROLES:
        identity = role + "@demo.invalid"
        alias = role + "@gmail.com"
        password = original.get(alias) or original[identity]
        credentials[alias] = password
        if db.users.find_one({"email": identity, "login_email": alias}, {"_id": 1}):
            continue
        # Only rotate the account once, so password changes survive restarts.
        db.users.update_one(
            {"email": identity, "login_email": {"$exists": False}},
            {
                "$set": {
                    "login_email": alias,
                    "password_hash": PasswordHasher().hash(password),
                },
                "$inc": {"auth_version": 1},
            },
        )
    if credentials == original:
        return
    temp = path.with_suffix(".tmp-" + secrets.token_hex(8))
    try:
        with temp.open("x", encoding="utf8") as handle:
            temp.chmod(0o600)
            json.dump(credentials, handle, indent=2)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def seed_roles(db, folder):
    password_path = folder / "demo-logins.json"
    if not password_path.exists():
        with password_path.open("x") as f:
            json.dump(
                {role + "@demo.invalid": secrets.token_urlsafe(16) for role in ROLES},
                f,
                indent=2,
            )
        password_path.chmod(0o600)
    credentials = json.loads(password_path.read_text())
    for role, permissions in ROLES.items():
        db.roles.update_one(
            {"code": role}, {"$setOnInsert": {"permissions": permissions}}, upsert=True
        )
        email = role + "@demo.invalid"
        if db.users.find_one({"email": email}) is None:
            db.users.update_one(
                {"email": email},
                {
                    "$setOnInsert": {
                        "active": True,
                        "role": role,
                        "password_hash": PasswordHasher().hash(
                            credentials.get(email) or secrets.token_urlsafe(20)
                        ),
                    }
                },
                upsert=True,
            )


def datatype(field):
    if field in REFS:
        return "binData"
    if field in MONEY:
        return "decimal"
    if field in NUMBERS:
        return "int"
    if field.endswith(("_date", "_at")):
        return "date"
    return "bool" if field == "active" else "string"


def value(field, raw, links):
    if not raw and field in {"decision_date", "repayment_id", "customer_id"}:
        return None
    if field in REFS:
        return links[REFS[field]][raw]
    if field in MONEY:
        num = Decimal(raw)
        if not num.is_finite() or num < 0:
            raise ValueError("invalid amount")
        return Decimal128(num)
    if field in NUMBERS:
        return int(raw)
    if datatype(field) == "date":
        d = datetime.fromisoformat(raw)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    if field == "active":
        return raw == "True"
    return raw


def examples(client):
    db = client.finsight_app
    if db.observations.find_one({"_id": "fictional-A"}):
        return
    with client.start_session() as session, session.start_transaction():
        for name, value, unit in [
            ("A", "12-14%", "Annual APR"),
            ("B", "1%", "Monthly nominal"),
            ("C", "11-15%", "Annual APR"),
        ]:
            key = "fictional-" + name
            db.observations.insert_one(
                dict(
                    _id=key,
                    company="Example " + name,
                    country="India",
                    product="Demo personal loan",
                    metric="Interest",
                    value=value,
                    unit=unit,
                    basis="Fixed",
                    source="https://example.invalid/" + name,
                    accessed="2025-01-01",
                    effective="2025-01-01",
                    notes="Invented for unit comparison only.",
                    evidence="Synthetic advertised terms. No real offer.",
                    fictional=True,
                    revision=1,
                    history=[],
                    retired=False,
                    at=datetime.now(timezone.utc),
                ),
                session=session,
            )
            db.audit.insert_one(
                dict(
                    action="observation.seed",
                    actor="seed",
                    target=key,
                    at=datetime.now(timezone.utc),
                ),
                session=session,
            )


def seed(client, folder=STATE, *, profile="demo"):
    if profile not in {"demo", "full"} or (
        profile == "full" and folder.resolve() == STATE.resolve()
    ):
        raise ValueError("Full profile requires an isolated test folder.")
    if profile == "full" and client.finsight_app.datasets.find_one(
        {"_id": "portfolio"}
    ):
        raise ValueError("Full benchmark must start with an empty test database.")
    migration(client)
    app = client.finsight_app
    seed_roles(app, folder)
    from scripts.complaints import publish

    publish(client)
    examples(client)
    if profile == "full":
        source = folder / "full"
        manifest = generate(source, 57, "full", date(2026, 12, 1))
    else:
        manifest = json.loads((ROOT / "data/manifests/demo.json").read_text())
        source = ROOT / "data/synthetic/demo-57-2026-12-01"
        if not source.exists():
            generate(source, 57, "demo", date(2026, 12, 1))
    version = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    active = app.datasets.find_one({"_id": "portfolio", "active": version})
    if active:
        return active["counts"]
    links = {}
    counts = {}
    for table in TABLES:
        db = (
            client.finsight_marketing
            if table in TABLES[-3:]
            else client.finsight_finance
        )
        path = source / (table + ".csv")
        info = manifest["tables"][table]
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != info["sha256"]:
                raise ValueError("Modified demo data in " + table)
        with path.open(newline="", encoding="utf8") as f:
            reader = csv.DictReader(f)
            fields = reader.fieldnames
            props = {"version": {"bsonType": "string"}, "_id": {"bsonType": "binData"}}
            for key in fields:
                typ = datatype(key)
                nullable = key in {"decision_date", "repayment_id"} or (
                    key == "customer_id" and table == "website_sessions"
                )
                props[key] = {"bsonType": [typ, "null"] if nullable else typ}
                if typ in ("int", "decimal"):
                    props[key]["minimum"] = (
                        1 if typ == "int" or key in {"principal", "amount"} else 0
                    )
            col = configure(db, table, ["version"] + fields, props)
            col.create_index([("version", 1), (fields[0], 1)], unique=True)
            if table == "loans":
                col.create_index([("version", 1), ("application_id", 1)], unique=True)
            if table == "repayment_schedules":
                col.create_index([("loan_id", 1), ("installment_no", 1)], unique=True)
            if table == "repayments":
                col.create_index([("schedule_id", 1), ("paid_at", 1)])
            links[table] = {}
            batch = []
            for row in reader:
                external = row[fields[0]]
                uid = uuid5(NAMESPACE_URL, version + "/" + table + "/" + external)
                if table in REFS.values():
                    links[table][external] = uid
                document = {k: value(k, v, links) for k, v in row.items()}
                document.update(_id=uid, version=version)
                batch.append(
                    InsertOne(document)
                    if profile == "full"
                    else ReplaceOne({"_id": uid}, document, upsert=True)
                )
                if len(batch) == 1500:
                    col.bulk_write(batch, ordered=False)
                    batch = []
            if batch:
                col.bulk_write(batch, ordered=False)
            if profile == "full":
                print("Loaded", table, info["rows"], flush=True)
            counts[table] = col.count_documents({"version": version})
            if counts[table] != info["rows"]:
                raise ValueError("Incorrect count for " + table)
    with client.start_session() as session, session.start_transaction():
        app.datasets.replace_one(
            {"_id": "portfolio"},
            {
                "_id": "portfolio",
                "name": "Synthetic INR",
                "active": version,
                "as_of": manifest["as_of"],
                "counts": counts,
            },
            upsert=True,
            session=session,
        )
        app.audit.insert_one(
            {
                "actor": "seed",
                "action": "portfolio.publish",
                "at": datetime.now(timezone.utc),
                "version": version,
            },
            session=session,
        )
    return counts


if __name__ == "__main__":
    with replica() as (owner, runtime):
        print(seed(owner), flush=True)
