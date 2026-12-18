from datetime import date, timedelta
from decimal import Decimal as D
import pandas as pd
import pytest
from pydantic import ValidationError
from backend.app.emi import Terms, calculate
from backend.app.portfolio import allocation, band, compute, pct
from backend.app.explore import summary, explore


def test_T12_partial_and_cutoff():
    at = date(2026, 12, 1)
    due = at - timedelta(days=30)
    partial = allocation(
        due,
        D(1000),
        [(due, D(400), D(360)), (at + timedelta(days=1), D(600), D(600))],
        at,
    )
    assert partial == (400, 360, 600, 30, None)
    assert allocation(at + timedelta(days=9), 1000, [], at)[3] == 0
    assert allocation(at, 1000, [], at)[3] == 0
    for days in [0, 5]:
        paid = due + timedelta(days=days)
        assert allocation(due, 1000, [(paid, 1000, 950)], at) == (1000, 950, 0, 0, paid)
    assert [band(x) for x in (0, 30, 31, 60, 61, 89, 90)] == [
        "Current",
        "1–30",
        "31–60",
        "31–60",
        "61–89",
        "61–89",
        "90+",
    ]


def test_T11_T14_cohort():
    day = date(2026, 1, 1)
    r = dict(category="auto", region="East", dues=[], lender="Bank", loan=None)
    rows = []
    for i, state in enumerate(
        ["approved", "approved", "pending", "withdrawn", "rejected", "approved"]
    ):
        a = dict(
            application_date=day,
            requested_amount=D(5000),
            decision_date=day if i != 5 else day + timedelta(days=5),
            status=state,
            customer_id="c0",
        )
        rows.append(dict(r, app=a))
        if i < 2:
            rows[-1]["loan"] = dict(principal=D(5000), disbursed_date=day)
            rows[-1]["lender"] = str(i)
    data = compute(rows, day, day)
    assert data["metrics"]["M03"] == dict(value="66.67", n="2", d="3")
    assert data["distinct"] == data["repeat"] == 1
    assert data["hhi"] == 0.5 and sum(x["share"] for x in data["lenders"]) == 100
    assert pct(0, 0) is None
    assert compute([], day, day)["metrics"]["M04"]["value"] is None


def test_loan_breakdown_manager_hides_small_and_complementary_groups():
    from backend.app.loan_breakdown import breakdown

    day = date(2026, 1, 1)
    rows = [
        dict(
            category=category,
            loan=None,
            app=dict(
                application_date=day,
                decision_date=day,
                status="approved",
                requested_amount=D(1000),
                customer_id=f"{category}-{n}",
            ),
        )
        for category, total in (("education", 1), ("vehicle", 12), ("personal", 13))
        for n in range(total)
    ]
    visible, hidden = breakdown(rows, day, day, "category", restricted=True)
    assert hidden and [r["group"] for r in visible] == ["personal"]
    visible, hidden = breakdown(rows, day, day, "category", restricted=False)
    assert not hidden and sum(r["applications"] for r in visible) == 26


@pytest.mark.parametrize(
    ("dimension", "expected"),
    [
        (
            "tenure",
            ["Up to 12 months", "13-24 months", "25-36 months", "Over 36 months"],
        ),
        (
            "rate",
            ["Below 10%", "10% to under 15%", "15% to under 20%", "20% and above"],
        ),
    ],
)
def test_contract_distribution(dimension, expected):
    from backend.app.loan_breakdown import breakdown

    day = date(2026, 1, 1)
    rows = []
    for i, (months, rate) in enumerate(
        [
            (12, D("0")),
            (24, D(".10")),
            (36, D(".15")),
            (37, D(".20")),
            (None, None),
            (6, D(".08")),
        ]
    ):
        rows.append(
            dict(
                app=dict(
                    application_date=day,
                    decision_date=day,
                    status="approved",
                    requested_amount=D(100),
                    customer_id=str(i),
                ),
                loan=dict(
                    principal=D(100),
                    disbursed_date=day + timedelta(days=int(i == 5)),
                    tenure_months=months,
                    annual_rate=rate,
                ),
            )
        )
    values, hidden = breakdown(rows, day, day, dimension, False)
    assert not hidden
    assert [r["group"] for r in values] == expected + [
        "Unknown",
        "Not issued by cutoff",
    ]
    assert [r["issued_loans"] for r in values] == [1, 1, 1, 1, 1, 0]
    assert sum(D(r["disbursed_INR"]) for r in values) == 500
    assert breakdown(rows, day, day, dimension, True) == ([], True)


def test_T10_stats():
    s = pd.Series([1.0, 2.0, 3.0, 4.0, None])
    v = summary(s)
    assert (v["mean"], v["median"], v["missing"], v["iqr"]) == (2.5, 2.5, 1, 1.5)
    assert summary(s * float("nan"))["count"] == 0
    df = pd.DataFrame(dict(x=s, y=s * 3, z=0, category="A", month="2026-01"))
    data = explore(df, ["x", "y", "z"], "x", 5, "pearson")
    assert data["corr"][0] == [1.0, 1.0, None] and sum(data["counts"]) == 4


@pytest.mark.parametrize(
    "p,r,n",
    [(12000, 0, 12), (100000, 12, 12), (1, 60, 360), (100000000, 60, 360), (1, 0, 360)],
)
def test_T13_schedule(p, r, n):
    result = calculate(
        Terms(
            principal=p,
            annual_rate_pct=r,
            months=n,
            start_date=date(2024, 1, 31),
            monthly_income=0,
        )
    )
    schedule = result["schedule"]
    assert schedule[0]["due"] == "2024-02-29" and schedule[1]["due"] == "2024-03-31"
    assert D(schedule[-1]["closing"]) == 0 and result["dti_pct"] is None
    assert sum(D(x["principal"]) for x in schedule) == p
    assert all(D(x["closing"]) >= 0 for x in schedule)
    assert sum(D(x["payment"]) for x in schedule) == D(result["total_repayment"])
    monthly = r / 1200
    expected = p / n if not r else p * monthly / (1 - (1 + monthly) ** -n)
    assert abs(float(result["emi"]) - expected) < 0.01
    if p == 100000:
        assert result["emi"] == "8884.88"


@pytest.mark.parametrize(
    "p,r,n",
    [(0, 2, 2), (-1, 12, 1), (1, 61, 10), (1, 0, 2.3), (1, 0, 361), ("NaN", 0, 1)],
)
def test_T13_invalid(p, r, n):
    with pytest.raises(ValidationError):
        Terms(principal=p, annual_rate_pct=r, months=n, start_date="2026-01-01")


def test_T12_month_end_movements_and_unobserved_vintage():
    from backend.app.portfolio import movements

    first = date(2024, 1, 1)
    due = date(2024, 1, 30)
    late = [(date(2024, 3, 1), D(100), D(100))]
    rows = [
        dict(loan=dict(disbursed_date=first), dues=[(due, D(100), receipts)])
        for receipts in (late, [])
    ]
    rows.append(dict(loan=dict(disbursed_date=date(2024, 3, 15)), dues=[]))
    m = movements(rows, first, date(2024, 4, 1))
    assert (m["previous"], m["current"]) == ("2024-02-29", "2024-03-31")
    assert m["transitions"][1]["counts"] == [1, 0, 0, 1, 0]
    assert sum(t["total"] for t in m["transitions"]) == 2
    assert m["vintage"][0]["rates"] == [100.0, None, None, None, None]
    assert m["vintage"][1]["rates"][0] is None
    assert movements([], first, date(2024, 2, 29))["current"] == "2024-02-29"


def test_T10_sample_bound_and_source_order():
    n = 5103
    frame = pd.DataFrame(
        dict(
            x=range(n),
            y=1.0,
            customer_id="private",
            category=[str(i % 32) for i in range(n)],
            month="2026-01",
        )
    )
    frame.loc[0, "x"] = float("nan")
    a = explore(frame, ["x", "y"], "x", 12, "spearman")
    b = explore(frame, ["x", "y"], "x", 8, "pearson")
    assert a["sample"] == b["sample"] and len(a["sample"]["x"]) == a["sampled"] == 5000
    assert set(a["sample"]) == {"x", "y"} and a["corr"][0][1] is None
    assert (
        sum(a["counts"]) == n - 1
        and a["stats"]["mean"] == a["stats"]["median"] == 2551.5
    )
    assert a["category_total"] == 32 and len(a["ranked_categories"]) == 20
    assert summary(frame.y)["iqr"] == summary(frame.y)["variance"] == 0
    frame["x"] = float("nan")
    empty = explore(frame, ["x", "y"], "x", 12, "pearson")
    assert (
        empty["sampled"] == sum(empty["counts"]) == 0 and empty["stats"]["missing"] == n
    )


def test_T11_only_valid_funded_applications():
    from backend.app.portfolio import indexed_loans

    day = date(2026, 11, 1)

    def row(status, offset=1):
        return dict(
            app=dict(
                application_date=day,
                status=status,
                decision_date=day + timedelta(days=offset)
                if offset is not None
                else None,
                requested_amount=D(100),
                customer_id="one",
            ),
            loan=dict(principal=D(90), disbursed_date=day + timedelta(days=2)),
            category="auto",
            region="East",
            lender="Bank",
            dues=[],
        )

    rows = [
        row("approved"),
        row("approved"),
        row("pending", None),
        row("approved", -1),
        row("approved", 20),
        row("rejected"),
    ]
    data = compute(rows, day, day + timedelta(days=4))
    assert data["status"] == {"approved": 2, "pending": 3, "rejected": 1}
    assert data["distinct"] == data["repeat"] == 1
    assert data["metrics"]["M01"]["value"] == "180"
    assert data["conversion"] == 33.33 and data["latency"] == [1, 1]
    loan = dict(status="active", currency="INR", application_id="app")
    with pytest.raises(ValueError, match="Multiple funded"):
        indexed_loans([loan, loan])
    with pytest.raises(ValueError, match="INR"):
        indexed_loans([dict(loan, currency="USD")])


def test_T12_complete_repayment_fixture():
    from backend.app.portfolio import successful_payments

    cutoff = date(2026, 12, 1)

    def day(n):
        return date(2026, 11, n)

    def payment(key, ref, when, amount, status="success"):
        return dict(
            external_id=key,
            schedule_id=ref,
            paid_at=when,
            amount=str(amount),
            principal_paid=str(amount),
            payment_status=status,
        )

    raw = [
        payment("a", "A", day(15), 400),
        payment("c", "C", day(10), 1000),
        payment("d", "D", day(20), 1000),
        payment("failed", "A", day(15), 600, "failed"),
        payment("reversed", "A", day(15), 600, "reversed"),
    ]
    with pytest.raises(ValueError, match="Duplicate allocation"):
        successful_payments(raw + [raw[0]])

    def fixture(payments):
        by_due = successful_payments(payments)
        dues = [
            (due, D(1000), by_due[key])
            for key, due in [
                ("A", day(1)),
                ("C", day(10)),
                ("D", day(15)),
                ("B", date(2026, 12, 10)),
            ]
        ]
        assert allocation(*dues[0], cutoff)[2:4] == (600, 30)
        assert allocation(*dues[2], cutoff)[3:] == (0, day(20))
        row = dict(
            app=dict(
                application_date=day(1),
                status="approved",
                decision_date=day(1),
                customer_id="one",
                requested_amount=D(4000),
            ),
            loan=dict(principal=D(4000), disbursed_date=day(1)),
            dues=dues,
            lender="Demo",
            category="auto",
        )
        return compute([row], day(1), cutoff)

    data = fixture(raw)
    assert data == fixture(raw + [payment("future", "A", date(2026, 12, 2), 600)])
    assert data["paid_late"] == 1 and data["aging"][1]["accounts"] == 1
    assert data["metrics"]["M06"]["value"] == "33.33"
    assert data["metrics"]["M07"] == dict(n="2400", d="3000", value="80.0")
    assert (
        D(data["metrics"]["M08"]["value"]) == 600
        and D(data["scheduled_remaining"]) == 1600
    )
    assert sum(D(row["overdue"]) for row in data["aging"]) == 600
