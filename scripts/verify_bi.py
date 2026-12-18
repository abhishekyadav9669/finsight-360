"""Check exports using repository-owned SELECTs. No free-form query execution."""

from pathlib import Path
from decimal import Decimal as D
import sys
import zipfile

from scripts.bi_contract import SCHEMA, validate

import duckdb
import pandas as pd
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]


def verify(path, workbook):
    if not __debug__:
        raise RuntimeError("Run verification without Python optimization")
    book = load_workbook(workbook)
    with (
        zipfile.ZipFile(path) as z,
        duckdb.connect(
            config={
                "enable_external_access": "false",
                "threads": "1",
                "memory_limit": "256MB",
            }
        ) as db,
    ):
        assert z.testzip() is None
        tables = validate(z, book)
        print("14 tables, 12 relationships and workbook inputs verified")
        for name in (
            "Dates",
            "Applications",
            "Installments",
            "LoanFacts",
            "Aging",
            "Funnel",
            "Quality",
        ):
            frame = pd.DataFrame(tables[name], columns=SCHEMA[name], dtype=str)
            db.register("raw_" + name, frame)
            cols = []
            for field in SCHEMA[name]:
                kind = "VARCHAR"
                if field.endswith("_INR") or field == "principal":
                    kind = "DECIMAL(24,2)"
                elif field in {
                    "applications",
                    "approved",
                    "decided",
                    "loans",
                    "active",
                    "sessions",
                    "position",
                    "count",
                }:
                    kind = "BIGINT"
                cols.append(f'CAST("{field}" AS {kind}) AS "{field}"')
            db.execute(
                f"CREATE VIEW {name} AS SELECT {', '.join(cols)} FROM raw_{name}"
            )
        metrics = {row["id"]: row for row in tables["KPIs"]}
        result = {}
        for key in ("Q01", "Q02", "Q03", "Q04", "Q05", "Q08", "Q09", "Q10", "Q12"):
            sql = (ROOT / "sql" / (key + ".sql")).read_text(encoding="utf8")
            result[key] = db.execute(sql).fetchall()
            print(key, len(result[key]), "rows")
        for key, col, metric, field in [
            ("Q01", 2, "M01", "value"),
            ("Q02", 1, "M03", "numerator"),
            ("Q02", 2, "M03", "denominator"),
            ("Q03", 1, "M07", "denominator"),
            ("Q03", 2, "M07", "numerator"),
            ("Q04", 3, "M08", "value"),
            ("Q05", 1, "M01", "value"),
            ("Q12", 1, "M01", "value"),
        ]:
            assert sum(row[col] for row in result[key]) == D(metrics[metric][field]), (
                key
            )
        assert result["Q10"][-1][1] == D(metrics["M05"]["value"])
        assert result["Q10"][-1][2] == D(metrics["M11"]["value"])
        assert sum(
            D(str(row[4])) for row in list(book["Loan Pivot Input"].values)[1:]
        ) == D(metrics["M01"]["value"])
        for k, v in metrics.items():
            cell = book["KPI Summary"]["C" + str(int(k[1:]) + 1)].value
            assert (D(str(cell)) if cell is not None else None) == (
                D(v["value"]) if v["value"] else None
            ), k
        # Independently check Excel's expected values without trusting cached cells.
        sheet = book["KPI Summary"]
        positive = [
            D(str(r[4]))
            for r in list(book["Loan Pivot Input"].values)[1:]
            if r[4] is not None and r[4] > 0
        ]
        apps = result["Q02"]
        decided = sum(r[2] for r in apps)
        rate = D("0.01")
        reference = [
            sum(positive, D(0)),
            len(positive),
            D(sum(r[1] for r in apps)) * 100 / decided if decided else None,
            result["Q10"][-1][2],
            D(100000) * rate / (1 - (1 + rate) ** -12),
        ]
        for row, (expected, op) in enumerate(
            zip(reference, ("SUMIFS", "COUNTIFS", "IFERROR", "VLOOKUP", "PMT")), 16
        ):
            assert sheet[f"C{row}"].data_type == "f" and op in sheet[f"C{row}"].value
            value = sheet[f"D{row}"].value
            if expected is None:
                assert value is None
            else:
                assert abs(D(str(value)) - D(expected)) <= D("0.005"), op
        print("Independent verification passed for five Excel reference values.")
        print("Excel and DuckDB checks passed", metrics["M01"]["value"])


if __name__ == "__main__":
    verify(*sys.argv[1:])
