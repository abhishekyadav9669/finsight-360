"""Reducing-balance estimates. Inputs and money calculations stay decimal."""

import calendar
import csv
import io
from datetime import date
from decimal import Decimal as D, ROUND_HALF_UP, localcontext
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field, ConfigDict, model_validator
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from .workspace import require, wrap

router = APIRouter(prefix="/api/v1/tools", dependencies=[Depends(require("portfolio"))])
NonNegative = Annotated[
    D, Field(ge=0, max_digits=16, decimal_places=2, allow_inf_nan=False)
]


class Terms(BaseModel):
    model_config = ConfigDict(extra="forbid")
    principal: D = Field(ge=1, le=100000000, decimal_places=2, allow_inf_nan=False)
    annual_rate_pct: D = Field(ge=0, le=60, decimal_places=6, allow_inf_nan=False)
    months: int = Field(ge=1, le=360, strict=True)
    start_date: date
    monthly_income: NonNegative | None = None
    existing_monthly_debt: NonNegative = D(0)

    @model_validator(mode="after")
    def validate_date(self):
        if (
            self.start_date.year + (self.start_date.month - 1 + self.months) // 12
            > 9999
        ):
            raise ValueError("Last installment exceeds supported calendar")
        return self


def cash(n):
    return D(n).quantize(D(".01"), rounding=ROUND_HALF_UP)


def calculate(terms: Terms):
    with localcontext() as ctx:
        ctx.prec = 40
        p = cash(terms.principal)
        rate = terms.annual_rate_pct / 1200
        months = terms.months
        emi = cash(p * rate / (1 - (1 + rate) ** (-months)) if rate else p / months)
        start = terms.start_date
        balance = p
        schedule = []
        interest_total = cash(0)
        for i in range(1, months + 1):
            yr, m = divmod(start.year * 12 + start.month - 1 + i, 12)
            due = date(yr, m + 1, min(start.day, calendar.monthrange(yr, m + 1)[1]))
            interest = cash(balance * rate)
            paid = (
                balance if i == months else min(balance, max(cash(0), emi - interest))
            )
            closing = balance - paid
            schedule.append(
                dict(
                    month=i,
                    due=due.isoformat(),
                    opening=str(balance),
                    principal=str(paid),
                    interest=str(interest),
                    payment=str(paid + interest),
                    closing=str(closing),
                )
            )
            interest_total += interest
            balance = closing
        income = terms.monthly_income
        return dict(
            emi=str(emi),
            total_interest=str(interest_total),
            total_repayment=str(interest_total + p),
            principal=str(p),
            months=months,
            annual_rate_pct=str(terms.annual_rate_pct),
            dti_pct=str(cash((emi + terms.existing_monthly_debt) * 100 / income))
            if income
            else None,
            emi_income_pct=str(cash(emi * 100 / income)) if income else None,
            schedule=schedule,
        )


def table_file(rows, name, kind):
    headers = list(rows[0])
    if kind == "csv":
        out = io.StringIO(newline="")
        writer = csv.DictWriter(out, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)
        payload = out.getvalue().encode("utf-8-sig")
        mime = "text/csv"
    else:
        book = Workbook()
        ws = book.active
        ws.title = name
        ws.append(headers)
        for row in rows:
            ws.append([row[h] for h in headers])
        for col in ws[1]:
            col.font = Font(bold=True, color="FFFFFF")
            col.fill = PatternFill("solid", fgColor="10495A")
            ws.column_dimensions[col.column_letter].width = max(18, len(col.value) + 4)
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                if isinstance(cell.value, D):
                    cell.number_format = "#,##0.00"
        ws.auto_filter.ref = ws.dimensions
        ws.freeze_panes = "B2"
        stream = io.BytesIO()
        book.save(stream)
        payload = stream.getvalue()
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(
        payload,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{name}.{kind}"'},
    )


@router.post("/emi")
def simulation(terms: Terms):
    return wrap(calculate(terms))


@router.post("/emi/{kind}")
def export_emi(terms: Terms, kind: Literal["csv", "xlsx"]):
    rows = calculate(terms)["schedule"]
    for row in rows:
        for key in ("opening", "principal", "interest", "payment", "closing"):
            row[key] = D(row[key])
    return table_file(rows, "EMI_INR", kind)
