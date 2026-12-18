from datetime import date, timedelta
from decimal import Decimal as D
from backend.app.cohorts import analyze, bands

DAY = date(2026, 1, 1)
END = DAY + timedelta(days=45)


def row(i, person=None, amount=100, lender="One", day=DAY):
    return dict(
        app=dict(
            customer_id=i if person is None else person,
            status="approved",
            decision_date=day,
        ),
        loan=dict(_id=i, status="active", principal=D(amount), disbursed_date=day),
        category="auto",
        income_band="low",
        debt_band="low",
        lender=lender,
        dues=[
            (END, D(10), [(END, D(4), 4), (END, D(6), 6)]),
            (END + timedelta(days=1), D(10), []),
        ],
    )


def test_T14_distinct_period_and_all_history():
    old = row(10, 0, day=DAY - timedelta(days=1))
    first = row(0)
    second = row(1, amount=300, lender=None)
    pending = row(3)
    pending["app"]["status"] = "pending"
    cancelled = row(4)
    cancelled["loan"]["status"] = "cancelled"
    future = row(5, 1, day=END + timedelta(days=1))
    current = [first, first, second, pending, cancelled, future]
    result = analyze("customers", current, current + [old], DAY, END, False)
    assert result["overall"]["repeat"] == 1
    assert result["overall"]["borrowers"] == 2
    assert result["overall"]["rate"] is None
    l = analyze("lenders", current, [], DAY, END, False)
    assert l["overall"]["amount"] == "400.00" and l["overall"]["loans"] == 2
    assert l["overall"]["on_time"] == l["overall"]["due"] == 2
    assert l["hhi"] == 0.625 and [x["share"] for x in l["lenders"]] == [75, 25]
    assert l["matrix"]["rows"][0]["amounts"]["Unknown"] == "300.00"
    assert analyze("customers", [], [], DAY, END, False)["overall"]["borrowers"] == 0


def test_T14_restricted_breakdowns_and_maturity():
    rows = [
        row(i, lender="One" if i < 10 else "Two" if i < 20 else "Tiny")
        for i in range(21)
    ]
    rows[-1]["income_band"] = "rare"
    rows[-1]["dues"] = [(END, D(10), [(END + timedelta(days=1), D(10), 10)])]
    assert analyze("customers", rows[:9], rows, DAY, END, True) == dict(hidden=True)
    result = analyze("customers", rows, rows + [row(25, 0)], DAY, END, True)
    assert result["overall"]["repeat"] is None
    assert result["segments"]["income_band"] == dict(hidden=True, rows=[])
    l = analyze("lenders", rows, [], DAY, END, True)
    assert l["masked"] and l["hhi"] is None and "Tiny" not in str(l)
    assert len(l["lenders"]) == 1 and l["matrix"]["rows"] == []
    assert l["overall"]["rate"] == 95.24
    assert l["lenders"][0]["rate"] == 100
    assert bands(D(25000), D(5000)) == ("25,000 to under 50,000", "20% to under 40%")
    assert bands(0, 0) == ("Unknown", "Unknown")
    assert bands(100000, 60000) == ("1,00,000 and above", "60% and above")
