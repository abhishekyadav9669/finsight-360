"""Offline development checks. Run from the repository root."""

import csv
import io
import json
import tempfile
import unittest
import zipfile
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

import pandas as pd
from scripts.audit import describe, member
from scripts.generate_data import ROOT, generate, schedule, STAGES


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.dest = Path(cls.temp.name) / "test"
        cls.manifest = generate(cls.dest, 57, "demo", date(2026, 12, 1))

    def rows(self, name):
        with (self.dest / (name + ".csv")).open(newline="") as f:
            yield from csv.DictReader(f)

    def test_reproduce(self):
        self.assertEqual(
            json.loads((ROOT / "data/manifests/demo.json").read_text()), self.manifest
        )
        with self.assertRaises(FileExistsError):
            generate(self.dest, 57, "demo", date(2026, 12, 1))

    def test_origin(self):
        customers = {x["external_id"]: x["signup_date"] for x in self.rows("customers")}
        apps = {x["external_id"]: x for x in self.rows("loan_applications")}
        lenders = {x["external_id"] for x in self.rows("lenders")}
        products = {x["product_code"] for x in self.rows("loan_products")}
        self.assertEqual((len(customers), len(apps), len(lenders)), (1000, 2000, 10))
        for a in apps.values():
            self.assertLess(customers[a["customer_id"]], a["application_date"])
            self.assertIn(a["product_id"], products)
        issued = set()
        for loan in self.rows("loans"):
            a = apps[loan["application_id"]]
            self.assertEqual(a["status"], "approved")
            self.assertTrue(
                a["application_date"]
                <= a["decision_date"]
                <= loan["disbursed_date"]
                <= "2026-12-01"
            )
            self.assertIn(loan["lender_id"], lenders)
            self.assertNotIn(a["external_id"], issued)
            issued.add(a["external_id"])
        self.assertEqual(len(issued), 1200)

    def test_ledger(self):
        loans = {x["external_id"]: x for x in self.rows("loans")}
        principal = defaultdict(Decimal)
        paid = defaultdict(Decimal)
        dues = {}
        for x in self.rows("repayment_schedules"):
            self.assertLess(loans[x["loan_id"]]["disbursed_date"], x["due_date"])
            self.assertEqual(
                Decimal(x["total_due"]),
                Decimal(x["principal_due"]) + Decimal(x["interest_due"]),
            )
            principal[x["loan_id"]] += Decimal(x["principal_due"])
            self.assertNotIn(x["external_id"], dues)
            dues[x["external_id"]] = x
        self.assertEqual(
            principal, {k: Decimal(v["principal"]) for k, v in loans.items()}
        )
        tx = {
            x["repayment_id"]: x for x in self.rows("transactions") if x["repayment_id"]
        }
        for x in self.rows("repayments"):
            k = x["schedule_id"]
            self.assertTrue(dues[k]["due_date"] <= x["paid_at"] <= "2026-12-01")
            self.assertEqual(
                Decimal(x["amount"]),
                Decimal(x["principal_paid"]) + Decimal(x["interest_paid"]),
            )
            paid[k] += Decimal(x["amount"])
            self.assertLessEqual(paid[k], Decimal(dues[k]["total_due"]))
            self.assertEqual(tx.pop(x["external_id"])["amount"], x["amount"])
        self.assertFalse(tx)

    def test_web(self):
        visits = {x["external_id"]: x for x in self.rows("website_sessions")}
        seen = set()
        seq = defaultdict(int)
        for x in self.rows("website_events"):
            k = x["session_id"]
            self.assertTrue(
                visits[k]["started_at"] <= x["occurred_at"] <= visits[k]["ended_at"]
            )
            self.assertIn(x["event_name"], (STAGES[seq[k]], "page_view"))
            seq[k] += 1
            self.assertEqual(int(x["sequence_no"]), seq[k])
            self.assertNotIn(x["event_key"], seen)
            seen.add(x["event_key"])
        self.assertEqual((len(seq), len(seen)), (10000, 50000))

    def test_dirty_fixture(self):
        found = defaultdict(list)
        ids, events = set(), set()
        customers = {x["external_id"] for x in self.rows("customers")}
        for i, r in enumerate(self.rows("dirty_fixture")):
            if not r["source"]:
                found["missing_optional"].append(i)
            if r["external_id"] in ids:
                found["duplicate_id"].append(i)
            if r["event_key"] in events:
                found["replayed_event"].append(i)
            ids.add(r["external_id"])
            events.add(r["event_key"])
            if r["customer_id"] not in customers:
                found["broken_ref"].append(i)
            try:
                date.fromisoformat(r["date"])
            except ValueError:
                found["invalid_date"].append(i)
            try:
                if Decimal(r["amount"]) < 0:
                    found["negative"].append(i)
            except ArithmeticError:
                found["invalid_amount"].append(i)
        self.assertEqual(found, self.manifest["fixture_zero_based_rows"])

    def test_rounding(self):
        rows = list(schedule(Decimal(100000), Decimal("0.12"), 12, date(2024, 1, 31)))
        self.assertEqual(rows[0][1], date(2024, 2, 29))
        self.assertEqual(rows[1][1], date(2024, 3, 31))
        self.assertEqual(sum(rows[0][2:]), Decimal("8884.88"))
        self.assertEqual(sum(x[2] for x in rows), 100000)
        self.assertEqual(
            sum(x[2] for x in schedule(Decimal(100), Decimal(0), 3, date.today())), 100
        )

    def test_unknown(self):
        frame = pd.DataFrame({"y": ["yes", "no"], "job": ["unknown", None]})
        summary = describe("UCI-BM", frame)
        self.assertEqual(summary["unknown"], {"job": 1})
        self.assertEqual(summary["missing"]["job"], 1)
        with self.assertRaises(ValueError):
            describe("UCI-BM", pd.DataFrame({"y": ["maybe"]}))

    def test_archive(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("../bad.csv", "empty")
        with self.assertRaises(ValueError):
            member(buf.getvalue(), "bad.csv")

    def test_spec(self):
        with (ROOT / "docs/traceability.csv").open() as f:
            entries = list(csv.DictReader(f))
        self.assertEqual(
            [x["id"] for x in entries], [f"FR-{i:02}" for i in range(1, 32)]
        )
        spec = (ROOT / "docs/requirements.md").read_text(encoding="utf8")
        for i in range(1, 41):
            self.assertEqual(
                sum(spec.count(f"- [{mark}] T{i:02} ") for mark in (" ", "x")), 1
            )
