"""Controlled synthetic complaints. Import only approved metadata and vocabulary."""

import csv
import hashlib
import random
import re
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from collections import Counter

SOURCE = Path(__file__).resolve().parents[1] / "data/fixtures/complaints.csv"
PRODUCTS = ["Personal", "Education", "Vehicle", "Business"]
ISSUES = {
    "Statement": [
        "statement missing",
        "statement balance incorrect",
        "statement delayed",
    ],
    "Service": [
        "support delayed",
        "support response unclear",
        "application update missing",
    ],
    "Fees": ["charge unclear", "duplicate fee", "unexpected charge"],
    "Repayment": ["payment pending", "payment missing", "duplicate debit"],
}
RESPONSES = ["Explanation", "Correction", "Pending", "Refund"]
VOCAB = set(" ".join(phrase for group in ISSUES.values() for phrase in group).split())


def terms(text):
    safe = re.sub(r"\S+@\S+|https?://\S+|\S*\d\S*", " ", text.lower())
    return sorted(set(re.findall(r"\b[a-z]+\b", safe)) & VOCAB)


def generate():
    rng = random.Random(57)
    SOURCE.parent.mkdir(exist_ok=True)
    with SOURCE.open("w", newline="", encoding="utf8") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["day", "product", "issue", "response", "synthetic_phrase"])
        for _ in range(360):
            day = date(2025, 12, 2) + timedelta(days=rng.randrange(365))
            issue = rng.choice(list(ISSUES))
            writer.writerow(
                [
                    day,
                    rng.choice(PRODUCTS),
                    issue,
                    rng.choice(RESPONSES),
                    rng.choice(ISSUES[issue]),
                ]
            )


def publish(c):
    version = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    db = c.finsight_research
    if db.datasets.find_one({"_id": "complaints", "active": version}):
        return
    rows = []
    with SOURCE.open(encoding="utf8") as src:
        for item in csv.DictReader(src):
            if (
                item["product"] not in PRODUCTS
                or item["issue"] not in ISSUES
                or item["response"] not in RESPONSES
            ):
                raise ValueError("Unexpected complaint category")
            rows.append(
                dict(
                    version=version,
                    day=date.fromisoformat(item["day"]).isoformat(),
                    product=item["product"],
                    issue=item["issue"],
                    response=item["response"],
                    terms=terms(item["synthetic_phrase"]),
                )
            )
    db.complaints.create_index([("version", 1), ("day", 1)])
    db.datasets.create_index("active")
    with c.start_session() as s, s.start_transaction():
        if not db.complaints.find_one({"version": version}, session=s):
            db.complaints.insert_many(rows, session=s)
        db.datasets.replace_one(
            {"_id": "complaints"},
            {"_id": "complaints", "active": version, "rows": len(rows)},
            upsert=True,
            session=s,
        )
        c.finsight_app.audit.insert_one(
            dict(
                actor="seed",
                action="complaints.publish",
                at=datetime.now(timezone.utc),
                version=version,
            ),
            session=s,
        )


def grouped(rows):
    counts = Counter(
        (row["day"][:7], row["product"], row["issue"], row["response"]) for row in rows
    )
    return [
        ["period_month", "product", "issue", "response", "complaints"],
        *[[*key, n] for key, n in sorted(counts.items())],
    ]


if __name__ == "__main__":
    generate()
