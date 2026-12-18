"""Validate the schema and relationships of a FinSight portfolio export."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
import csv
import io
import json

SCHEMA = json.loads(
    (Path(__file__).resolve().parents[1] / "powerbi/schema.json").read_text()
)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def validate(z, book):
    files = [name + ".csv" for name in SCHEMA]
    check(
        sorted(z.namelist()) == sorted(files), "Expected 14 unique portfolio CSV files"
    )
    tables = {}
    for name, fields in SCHEMA.items():
        with z.open(name + ".csv") as stream:
            reader = csv.DictReader(
                io.TextIOWrapper(stream, encoding="utf-8-sig", newline="")
            )
            check(reader.fieldnames == fields, f"Unexpected columns in {name}")
            rows = list(reader)
            check(
                all(None not in row and None not in row.values() for row in rows),
                f"Invalid row in {name}",
            )
            tables[name] = rows
    check(len(tables["Metadata"]) == 1, "Expected a single snapshot")
    meta = tables["Metadata"][0]
    notes = dict(book["README"].values)
    for field, value in meta.items():
        actual = notes[field]
        if isinstance(actual, datetime):
            actual = actual.date()
        check(str(actual) == value, f"Workbook and CSV differ on {field}")
    start, end = (date.fromisoformat(meta[k]) for k in ("start_date", "end_date"))
    days = tables["Dates"]
    check(0 < len(days) == (end - start).days + 1, "Invalid date coverage")
    for i, row in enumerate(days):
        check(
            row["day"] == (start + timedelta(days=i)).isoformat()
            and row["month"] == row["day"][:7],
            "Date sequence mismatch",
        )
    for table, field, links in [
        (
            "Dates",
            "day",
            {
                "Applications": "submitted",
                "Installments": "due",
                "Aging": "as_of",
                "LoanFacts": "issued",
            },
        ),
        (
            "Products",
            "category",
            {k: "category" for k in ("Applications", "Installments", "LoanFacts")},
        ),
        (
            "Regions",
            "region",
            {k: "region" for k in ("Applications", "Installments", "LoanFacts")},
        ),
        ("Lenders", "lender", {k: "lender" for k in ("Installments", "LoanFacts")}),
    ]:
        keys = {r[field] for r in tables[table]}
        check(
            len(keys) == len(tables[table]) and all(k.strip() for k in keys),
            f"Invalid key in {table}",
        )
        for target, column in links.items():
            check(
                all(r[column] in keys for r in tables[target]),
                f"Unmatched {target}.{column}",
            )
    ids = [r["id"] for r in tables["KPIs"]]
    check(ids == [f"M{i:02}" for i in range(1, 12)], "Incomplete KPI set")
    check(
        all(
            0 <= int(r["approved"]) <= int(r["decided"]) <= int(r["applications"])
            for r in tables["Applications"]
        ),
        "Invalid application counts",
    )
    check(
        all(
            0 <= Decimal(r["collected_INR"]) <= Decimal(r["scheduled_INR"])
            for r in tables["Installments"]
        ),
        "Invalid collections",
    )
    check(
        all(
            r["rate_pct"] == "" or 0 <= Decimal(r["rate_pct"]) <= 100
            for r in tables["Vintage"]
        ),
        "Invalid vintage rate",
    )
    facts = tables["LoanFacts"]
    sheet = book["Loan Pivot Input"]
    check(sheet.max_row == len(facts) + 1, "Loan row count mismatch")
    for row, fact in zip(sheet.iter_rows(min_row=2, values_only=True), facts):
        check(
            row[0].date().isoformat() == fact["issued"]
            and list(row[1:4]) == [fact[k] for k in ("category", "region", "lender")]
            and Decimal(str(row[4])) == Decimal(fact["principal"])
            and row[5] == int(fact["tenure_months"]),
            "Loan input mismatch",
        )
    return tables
