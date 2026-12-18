"""Create self-contained local reports from the approved aggregate payload."""

import io
import csv
import textwrap
from xml.sax.saxutils import escape
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Font, PatternFill, Alignment
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Table,
    TableStyle,
    Spacer,
    KeepTogether,
)
from reportlab.graphics.shapes import Drawing, Rect, String
from .reporting import clean

HEADER = ["Measure", "Value", "Unit", "Definition or source"]
META = [
    "dataset",
    "license",
    "generated",
    "cutoff",
    "filters",
    "version",
    "source",
    "method",
    "limits",
    "finding",
]
MIME = {
    "pdf": "application/pdf",
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def records(data):
    return [
        [data["title"]],
        *[[key.title(), data[key]] for key in META],
        [],
        HEADER,
        *data["rows"],
    ]


def spreadsheet(data):
    wb = Workbook()
    sheet = wb.active
    sheet.title = "Summary"
    widths = [32, 22, 24, 72]
    for letter, width in zip("ABCD", widths):
        sheet.column_dimensions[letter].width = width
    for rownum, row in enumerate(records(data), 1):
        sheet.append([clean(v) for v in row])
        if len(row) == 2:
            sheet.merge_cells(
                start_row=rownum, start_column=2, end_row=rownum, end_column=4
            )
        if rownum == 1:
            sheet.merge_cells("A1:D1")
        lines = 1
        for j, v in enumerate(row):
            cell = sheet.cell(rownum, j + 1)
            w = 104 if len(row) == 2 and j == 1 else widths[j] - 4
            lines = max(lines, len(textwrap.wrap(str(v), w)))
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            if rownum == 1 or row == HEADER:
                cell.fill = PatternFill("solid", fgColor="103748")
                cell.font = Font(bold=True, color="FFFFFF")
            elif j == 0:
                cell.font = Font(bold=True, color="006E61")
            if isinstance(v, str) and v.startswith("https://doi.org/"):
                cell.hyperlink = v
        sheet.row_dimensions[rownum].height = min(400, 15 * lines + 14)
    sheet.freeze_panes = "B2"
    if data["chart"]:
        chart_sheet = wb.create_sheet("Chart")
        chart_sheet.column_dimensions["A"].width = 30
        chart_sheet.append(["Group", data["axis"]])
        for row in data["chart"]:
            chart_sheet.append([clean(v) for v in row])
        plot = BarChart()
        plot.title = data["axis"]
        plot.type = "col"
        plot.legend = None
        plot.add_data(
            Reference(chart_sheet, min_col=2, min_row=1, max_row=chart_sheet.max_row),
            titles_from_data=True,
        )
        plot.set_categories(
            Reference(chart_sheet, min_col=1, min_row=2, max_row=chart_sheet.max_row)
        )
        plot.width = 22
        plot.height = 11
        chart_sheet.add_chart(plot, "D2")
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def pdf(data):
    out = io.BytesIO()
    doc = SimpleDocTemplate(
        out,
        pagesize=A4,
        leftMargin=38,
        rightMargin=38,
        topMargin=62,
        bottomMargin=49,
        title=data["title"],
        author="FinSight 360",
    )
    navy = "#103748"
    teal = "#006E61"

    def para(v, size=9, bold=False, color=navy):
        value = escape(str(v)).replace("\n", "<br/>")
        if str(v).startswith("https://doi.org/"):
            value = f'<link href="{value}">{value}</link>'
        return Paragraph(
            value,
            ParagraphStyle(
                "report",
                fontName="Helvetica-Bold" if bold else "Helvetica",
                fontSize=size,
                leading=size + 3,
                textColor=colors.HexColor(color),
                splitLongWords=True,
            ),
        )

    def chrome(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(colors.HexColor(navy))
        canvas.rect(0, 796, 596, 46, fill=1, stroke=0)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 12)
        canvas.drawString(42, 814, "FinSight 360")
        canvas.setFont("Helvetica", 9)
        canvas.drawRightString(552, 814, "ANALYTICS    /    LOCAL REPORT")
        canvas.setFillColor(colors.HexColor(navy))
        canvas.drawString(
            42, 25, "Version " + data["version"][:16] + "   /   " + data["dataset"][:46]
        )
        canvas.drawRightString(552, 25, "Page " + str(doc.page))
        canvas.restoreState()

    blocks = [
        para(data["title"], 21, True),
        Spacer(1, 10),
        para(data["dataset"] + "   /   " + data["license"], 10, True, teal),
        Spacer(1, 5),
        para(
            "Period   "
            + data["filters"]
            + "     |     Source cutoff   "
            + data["cutoff"]
        ),
        para("Generated   " + data["generated"]),
        Spacer(1, 10),
    ]
    note = Table(
        [[para("Review", 10, True, teal), para(data["finding"], 10)]],
        colWidths=[72, 436],
    )
    note.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#E3F4F0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
            ]
        )
    )
    blocks.extend([note, Spacer(1, 12)])
    grid = [[para(v, 9, True, "#FFFFFF") for v in HEADER]]
    for row in data["rows"]:
        grid.append(
            [
                para(
                    f"{v:,.4f}".rstrip("0").rstrip(".") if isinstance(v, float) else v,
                    8.5,
                    i == 0,
                )
                for i, v in enumerate(row)
            ]
        )
    padding = 3 if len(grid) > 12 else 6
    table = Table(grid, colWidths=[118, 89, 73, 228], repeatRows=1, splitInRow=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(navy)),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#EFF4F7")],
                ),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), padding),
                ("BOTTOMPADDING", (0, 0), (-1, -1), padding),
            ]
        )
    )
    blocks.extend([table, Spacer(1, 14)])
    if data["chart"]:
        height = 16 * len(data["chart"])
        chart = Drawing(508, height)
        high = max(1, max(v for _, v in data["chart"]))
        for i, (label, n) in enumerate(data["chart"]):
            y = height - 14 - i * 16
            chart.add(
                String(
                    0,
                    y,
                    str(label)[:28],
                    fontName="Helvetica",
                    fontSize=8,
                    fillColor=colors.HexColor(navy),
                )
            )
            chart.add(
                Rect(
                    137,
                    y,
                    264 * n / high,
                    8,
                    fillColor=colors.HexColor(teal),
                    strokeWidth=0,
                    strokeColor=None,
                )
            )
            chart.add(
                String(
                    504,
                    y,
                    f"{n:,.4f}".rstrip("0").rstrip("."),
                    textAnchor="end",
                    fontName="Helvetica",
                    fontSize=8,
                )
            )
        blocks.append(
            KeepTogether(
                [para(data["axis"], 11, True), Spacer(1, 6), chart, Spacer(1, 12)]
            )
        )
    blocks.append(
        KeepTogether(
            [
                para("Method and limitations", 11, True),
                Spacer(1, 4),
                para(data["method"]),
                para(data["limits"]),
                Spacer(1, 5),
                para(data["source"], 8, False, teal),
                para("Version   " + data["version"], 8),
            ]
        )
    )
    doc.build(blocks, onFirstPage=chrome, onLaterPages=chrome)
    return out.getvalue()


def render(data, fmt):
    if fmt == "pdf":
        return pdf(data)
    if fmt == "xlsx":
        return spreadsheet(data)
    buf = io.StringIO(newline="")
    csv.writer(buf).writerows(
        [
            [clean(v) for v in row]
            for row in [*records(data), [], [data["axis"]], *data["chart"]]
        ]
    )
    return buf.getvalue().encode("utf-8-sig")
