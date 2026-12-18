"""Build immutable demo extracts for analyst use without database credentials."""

import csv
import io
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta, date
from decimal import Decimal as D
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.styles import Font, PatternFill
from openpyxl.chart import BarChart, Reference
from openpyxl.worksheet.table import Table, TableStyleInfo
from . import cohorts
from .emi import table_file
from .portfolio import context, report, allocation, band, load, BANDS
from .workspace import actor, require, client
from .intake import now

router = APIRouter(prefix="/api/v1")
STAGES = "visit register profile_complete application_start application_submit approved disbursed".split()


def clean(x):
    if isinstance(x, str) and x.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + x
    return x


@router.get(
    "/analytics/customers/segments.csv", dependencies=[Depends(require("portfolio"))]
)
def customer_segments(
    snapshot: str = Query(pattern="^[0-9a-f]{64}$"),
    ctx=Depends(context),
    user=Depends(actor),
    c=Depends(client),
):
    rows, start, end, meta = ctx
    if snapshot != meta["snapshot"]:
        raise HTTPException(409, "Snapshot changed. Refresh the dashboard.")
    result = cohorts.analyze(
        "customers", rows, load(c, snapshot), start, end, user["role"] == "manager"
    )
    export = [
        dict(
            dimension=dimension,
            segment=clean(row["name"]),
            distinct_borrowers=row["borrowers"],
            repeat_borrowers=row["repeat"],
            loans=row["loans"],
            funded_INR=D(row["amount"]),
            installments_due=row["due"],
            installments_on_time=row["on_time"],
            on_time_rate_pct=row["rate"],
            start=str(start),
            cutoff=str(end),
            **{key: clean(value) for key, value in meta["filters"].items()},
            snapshot=snapshot,
        )
        for dimension, group in result.get("segments", {}).items()
        for row in group["rows"]
    ]
    if not export:
        raise HTTPException(404, "No eligible borrower segments to export.")
    response = table_file(export, "Borrower_segments", "csv")
    c.finsight_app.audit.insert_one(
        dict(
            actor=user["email"],
            action="export.borrower_segments.csv",
            version=snapshot,
            at=now(),
        )
    )
    return response


def funnel(events):
    seen = set()
    progress = Counter()
    totals = Counter()
    for r in events:
        sid = r["session_id"]
        key = r["event_key"]
        if key in seen:
            continue
        seen.add(key)
        n = progress[sid]
        if n < len(STAGES) and STAGES[n] == r["event_name"]:
            progress[sid] += 1
            totals[n] += 1
    return [[i + 1, name, totals[i]] for i, name in enumerate(STAGES)]


def extract(ctx, c):
    rows, start, end, meta = ctx
    data = report(ctx)
    version = meta["snapshot"]
    events = c.finsight_marketing.website_events.find(
        {
            "version": version,
            "occurred_at": {
                "$gte": datetime.combine(start, time.min),
                "$lte": datetime.combine(end, time.max),
            },
        },
        {
            "event_key": 1,
            "session_id": 1,
            "event_name": 1,
            "occurred_at": 1,
            "sequence_no": 1,
        },
    ).sort([("session_id", 1), ("occurred_at", 1), ("sequence_no", 1)])
    out = {}

    def add(name, headers, body):
        out[name] = [headers.split(), *body]

    add(
        "Metadata",
        "snapshot start_date end_date source_as_of refreshed currency region category lender",
        [
            [
                version,
                start,
                end,
                meta["as_of"],
                meta["refreshed"],
                "INR",
                *(
                    meta["filters"][k] or "All"
                    for k in ("region", "category", "lender")
                ),
            ]
        ],
    )
    add("Funnel", "position stage sessions", funnel(events))
    add(
        "KPIs",
        "id measure value unit numerator denominator definition",
        [
            [
                k,
                label,
                *[
                    D(data["metrics"][k]["value"])
                    if data["metrics"][k]["value"] is not None
                    else None
                ],
                unit,
                D(data["metrics"][k]["n"]),
                D(data["metrics"][k]["d"])
                if data["metrics"][k]["d"] is not None
                else None,
                desc,
            ]
            for k, label, unit, desc in data["registry"]
        ],
    )
    add(
        "Repayments",
        "month scheduled_INR collected_INR",
        [[m["month"], D(m["scheduled"]), D(m["collected"])] for m in data["monthly"]],
    )
    add(
        "Vintage",
        "cohort loans age_months rate_pct",
        [
            [v["month"], v["size"], a, r]
            for v in data["movement"]["vintage"]
            for a, r in zip(data["movement"]["ages"], v["rates"])
        ],
    )
    add(
        "Dates",
        "day month",
        [
            [start + timedelta(days=i), str(start + timedelta(days=i))[:7]]
            for i in range((end - start).days + 1)
        ],
    )
    for key, name in [
        ("category", "Products"),
        ("lender", "Lenders"),
        ("region", "Regions"),
    ]:
        add(name, key, [[v] for v in meta["options"][key]])
    loans = []
    apps = defaultdict(Counter)
    installments = defaultdict(Counter)
    points = [end]
    while points[-1].replace(day=1) > start:
        points.append(points[-1].replace(day=1) - timedelta(days=1))
    aging = defaultdict(Counter)
    for row in rows:
        a = row["app"]
        product, region, lender = row["category"], row["region"], row["lender"]
        if start <= a["application_date"] <= end:
            status = (
                a["status"]
                if a["decision_date"] and a["decision_date"] <= end
                else "pending"
            )
            apps[a["application_date"], product, region][status] += 1
        loan = row["loan"]
        if not loan or loan["disbursed_date"] > end:
            continue
        issued = loan["disbursed_date"]
        if issued >= start:
            loans.append(
                [
                    issued,
                    product,
                    region,
                    lender,
                    loan["principal"],
                    loan["tenure_months"],
                ]
            )
        for due, total, receipts in row["dues"]:
            if start <= due <= end:
                item = installments[due, product, region, lender]
                item["scheduled"] += total
                item["collected"] += allocation(due, total, receipts, end)[0]
        for at in points:
            if at < issued:
                continue
            dpd = 0
            unpaid = D(0)
            balance = loan["principal"]
            for due, total, receipts in row["dues"]:
                _, principal, remaining, days, _ = allocation(due, total, receipts, at)
                balance -= principal
                if days:
                    dpd = max(dpd, days)
                    unpaid += remaining
            item = aging[at, band(dpd)]
            item["loans"] += 1
            item["active"] += int(balance > 0)
            item["overdue"] += unpaid
            item["principal"] += balance
    add(
        "LoanFacts",
        "issued category region lender principal tenure_months",
        sorted(loans),
    )
    add(
        "Applications",
        "submitted category region applications approved decided",
        [
            [*k, sum(v.values()), v["approved"], v["approved"] + v["rejected"]]
            for k, v in sorted(apps.items())
        ],
    )
    add(
        "Installments",
        "due category region lender scheduled_INR collected_INR",
        [[*k, v["scheduled"], v["collected"]] for k, v in sorted(installments.items())],
    )
    add(
        "Aging",
        "as_of band loans active overdue_INR principal_INR",
        [
            [
                at,
                b,
                *[
                    aging[at, b][key]
                    for key in ("loans", "active", "overdue", "principal")
                ],
            ]
            for at in sorted(points)
            for b in BANDS
        ],
    )
    add(
        "Quality",
        "check_name count",
        [
            ["Applications submitted", sum(r[3] for r in out["Applications"][1:])],
            [
                "Without final credit decision",
                sum(r[3] - r[5] for r in out["Applications"][1:]),
            ],
            ["Nonpositive disbursements", sum(r[4] <= 0 for r in loans)],
            [
                "Collections above scheduled",
                sum(r[5] > r[4] for r in out["Installments"][1:]),
            ],
        ],
    )
    return out


def csv_zip(tables):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, rows in tables.items():
            f = io.StringIO(newline="")
            csv.writer(f).writerows([[clean(v) for v in row] for row in rows])
            z.writestr(name + ".csv", f.getvalue().encode("utf-8-sig"))
    return data.getvalue()


def funding_matrix(ws, loans):
    """Cross-tab for readers who have no native pivot support."""
    from openpyxl.formatting.rule import DataBarRule

    regions = sorted({row[2] for row in loans})
    categories = sorted({row[1] for row in loans})
    ws["B23"] = "Disbursed by category and region (INR)"
    ws["B23"].font = Font(bold=True, color="103748", size=13)
    if not loans:
        ws["B24"] = "No loans issued in this period"
        return
    last = len(loans) + 1
    right = len(regions) + 3
    bottom = len(categories) + 25
    source = "'Loan Pivot Input'!"
    for col, label in enumerate(["Category", *regions, "Total"], 2):
        ws.cell(24, col, clean(label))
        key = get_column_letter(col)
        ws.column_dimensions[key].width = max(20, ws.column_dimensions[key].width)
    for r, category in enumerate(categories, 25):
        ws.cell(r, 2, clean(category))
        for col in range(3, right):
            key = get_column_letter(col)
            ws.cell(
                r,
                col,
                f"=SUMIFS({source}$E$2:$E${last},{source}$B$2:$B${last},$B{r},{source}$C$2:$C${last},{key}$24)",
            )
        ws.cell(r, right, f"=SUM(C{r}:{get_column_letter(right - 1)}{r})")
    ws.cell(bottom, 2, "Grand total")
    for col in range(3, right + 1):
        key = get_column_letter(col)
        ws.cell(bottom, col, f"=SUM({key}25:{key}{bottom - 1})")
    for row in ws.iter_rows(min_row=24, max_row=bottom, min_col=2, max_col=right):
        for cell in row:
            if cell.row in (24, bottom):
                cell.fill = PatternFill("solid", fgColor="103748")
                cell.font = Font(bold=True, color="FFFFFF")
            if cell.column > 2 and cell.row > 24:
                cell.number_format = "#,##0.00"
    ws.conditional_formatting.add(
        f"C25:{get_column_letter(right - 1)}{bottom - 1}",
        DataBarRule(start_type="num", start_value=0, end_type="max", color="8AD9C7"),
    )


def workbook(tables):
    book = Workbook()
    book.remove(book.active)

    def sheet(name, rows):
        ws = book.create_sheet(name)
        for row in rows:
            ws.append([clean(v) for v in row])
        ws.freeze_panes = "A2"
        ws.sheet_view.showGridLines = False
        ws.row_dimensions[1].height = 24
        for cell in ws[1]:
            cell.fill = PatternFill("solid", fgColor="103748")
            cell.font = Font(bold=True, color="FFFFFF")
            ws.column_dimensions[cell.column_letter].width = max(
                18, len(cell.value) + 5
            )
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                if isinstance(cell.value, date):
                    cell.number_format = "yyyy-mm-dd"
                elif isinstance(cell.value, D):
                    cell.number_format = "#,##0.00"
        if ws.max_row > 1:
            tab = Table(
                displayName="FinTable" + str(len(book.sheetnames)), ref=ws.dimensions
            )
            tab.tableStyleInfo = TableStyleInfo(
                name="TableStyleMedium4", showRowStripes=True
            )
            ws.add_table(tab)
        else:
            ws.auto_filter.ref = ws.dimensions
        return ws

    meta = tables["Metadata"]
    intro = sheet(
        "README",
        [
            ["FinSight 360", "Synthetic INR portfolio"],
            *map(list, zip(*meta)),
            [
                "Scope",
                "Loan filters apply to financial facts. Funnel uses all website sessions in the date range.",
            ],
            [
                "Balances",
                "All loans through the cutoff, including issues before the range.",
            ],
            [
                "Examples",
                "KPI Summary row 23 shows funding by category and region. Recalculate after editing the loan inputs.",
            ],
        ],
    )
    intro.column_dimensions["B"].width = 112
    kpi = sheet("KPI Summary", tables["KPIs"])
    kpi.column_dimensions["B"].width = 32
    kpi.column_dimensions["G"].width = 84
    sheet("Loan Pivot Input", tables["LoanFacts"])
    repay = sheet("Repayment Summary", tables["Repayments"])
    sheet("Funnel", tables["Funnel"])
    sheet("Data Quality", tables["Quality"])
    sheet(
        "Data Dictionary",
        [
            ["CSV table", "Fields in file order"],
            *[[k, ", ".join(t[0])] for k, t in tables.items()],
        ],
    ).column_dimensions["B"].width = 120
    for ws, first, last, title, idx in [
        (repay, 2, 3, "Due and collected (INR)", 1),
        (book["Funnel"], 3, 3, "Ordered sessions", 2),
    ]:
        chart = BarChart()
        chart.title = title
        chart.add_data(
            Reference(ws, min_col=first, max_col=last, min_row=1, max_row=ws.max_row),
            titles_from_data=True,
        )
        chart.set_categories(Reference(ws, min_col=idx, min_row=2, max_row=ws.max_row))
        ws.add_chart(chart, "E2")
    # Only static, application-authored formulas go into formula cells.
    last = max(2, len(tables["LoanFacts"]))
    keys = tables["KPIs"]
    for i, (name, formula, expected) in enumerate(
        [
            (
                "Positive principal",
                f"""=SUMIFS('Loan Pivot Input'!E2:E{last},'Loan Pivot Input'!E2:E{last},">0")""",
                keys[1][2],
            ),
            (
                "Issued loans",
                f"""=COUNTIFS('Loan Pivot Input'!E2:E{last},">0")""",
                len(tables["LoanFacts"]) - 1,
            ),
            ("Approval rate (%)", '=IFERROR(E4/F4*100,"N/A")', keys[3][2]),
            ("Active loans", '=VLOOKUP("M11",A2:C12,3,FALSE)', keys[11][2]),
            ("EMI 100k, 12%, 12 mo", "=-PMT(12%/12,12,100000)", 8884.88),
        ],
        16,
    ):
        kpi.cell(i, 2, name)
        kpi.cell(i, 3, formula).number_format = "#,##0.00"
        kpi.cell(i, 4, expected)
    funding_matrix(kpi, tables["LoanFacts"][1:])
    kpi["B15"] = "Formula examples"
    kpi["C15"] = "Excel"
    kpi["D15"] = "Reference"
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()


@router.get("/reports/portfolio/{kind}")
def download(
    kind: Literal["xlsx", "zip"],
    ctx=Depends(context),
    email=Depends(require("import")),
    c=Depends(client),
):
    tables = extract(ctx, c)
    payload = workbook(tables) if kind == "xlsx" else csv_zip(tables)
    c.finsight_app.audit.insert_one(
        dict(actor=email, action="export." + kind, version=ctx[3]["snapshot"], at=now())
    )
    mime = (
        "application/zip"
        if kind == "zip"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return Response(
        payload,
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="FinSight-portfolio.{kind}"',
            "Cache-Control": "no-store",
        },
    )
