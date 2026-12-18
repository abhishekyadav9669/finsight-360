from datetime import date, datetime, timedelta, timezone
from backend.app.marketing import prepare, summarize, Filters, STAGES
from scripts.complaints import terms

D = datetime(2026, 1, 1, tzinfo=timezone.utc)
END = date(2026, 2, 1)


def test_T15_T16_visitor_fixture():
    sessions = []
    events = []

    def add(i, name, t):
        events.append(
            dict(
                session_id=i,
                event_name=name,
                occurred_at=D + timedelta(seconds=t),
                event_key=str(len(events)),
                sequence_no=len(events),
            )
        )

    for i in range(10):
        sessions.append(
            dict(
                _id=i,
                visitor_key=i,
                started_at=D,
                ended_at=None,
                source="email",
                campaign_id=1,
                device_type="mobile",
            )
        )
        for j, n in enumerate([10, 8, 6, 4, 3, 2, 1]):
            if i < n:
                add(i, STAGES[j], j * 10)
    add(0, "register", 12)
    events.append(events[-1])
    add(3, "approved", 38)
    add(8, "register", 86400 * 33)
    add(9, "register", 86400 * 30 + 1)
    sessions.append(
        dict(sessions[0], _id=10, source="search", started_at=D + timedelta(hours=1))
    )
    add(10, "visit", 3600)
    campaigns = [
        dict(
            _id=1,
            channel="email",
            campaign_name="A",
            spend=320,
            currency="INR",
            start_date=D,
            end_date=D + timedelta(days=31),
        )
    ]
    prepared = prepare(sessions, events, END)

    def run(**kw):
        return summarize(
            prepared, campaigns, Filters(start=D.date(), end=D.date(), **kw), END
        )

    data = run()
    rows = data["stages"]
    assert [r["visitors"] for r in rows] == [10, 8, 6, 4, 3, 2, 1]
    assert rows[2]["conversion"] == 75 and rows[5]["conversion"] == 66.67
    s = data["stats"]
    assert s["overall"] == 10 and s["invalid_order"] == 1 and s["sessions"] == 11
    assert s["cac"] == 1.25 and s["missing_duration"] == 2
    assert run(source="search")["stats"]["overall"] is None
    assert run(source="social")["stats"]["cac"] is None
    assert run(source="email")["stats"]["visitors"] == 10
    assert run(mature=True)["stats"]["visitors"] == 10
    partial = summarize(
        prepare(sessions, events, D.date()),
        campaigns,
        Filters(start=D.date(), end=D.date(), mature=True),
        D.date(),
    )
    assert partial["stats"]["incomplete"] == 10 and not partial["stats"]["visitors"]
    assert partial["campaigns"][0]["cac"] is None


def test_T20_safe_vocabulary():
    assert terms(
        "Sneha +91 9999999999 name@fee.in missing debit AB23 support@example.com"
    ) == ["debit", "missing"]


def test_T15_T16_registration_cutoff_and_first_touch():
    sessions = [
        dict(
            _id=i,
            visitor_key=i,
            started_at=D,
            ended_at=None,
            source="email",
            campaign_id=1,
            device_type="mobile",
        )
        for i in range(2)
    ]
    sessions.append(
        dict(
            sessions[0],
            _id=2,
            source="search",
            started_at=D + timedelta(days=1),
            campaign_id=2,
        )
    )

    def event(sid, visitor_time, name, key):
        return dict(
            session_id=sid,
            event_key=str(key),
            event_name=name,
            sequence_no=key,
            occurred_at=visitor_time,
        )

    events = [
        event(0, D, "visit", 1),
        event(1, D, "visit", 2),
        event(2, D + timedelta(days=1), "visit", 3),
        event(2, D + timedelta(days=30), "register", 4),
        event(1, D + timedelta(days=30, seconds=1), "register", 5),
    ]
    campaign = dict(
        _id=1,
        channel="email",
        campaign_name="A",
        spend=320,
        currency="INR",
        start_date=D,
        end_date=D + timedelta(days=31),
    )
    result = summarize(
        prepare(sessions, events, END),
        [campaign],
        Filters(start=D.date(), end=D.date()),
        END,
    )
    assert result["stats"]["acquired"] == 1 and result["stats"]["cac"] == 10
    assert result["stages"][1]["visitors"] == 1
    assert (
        result["campaigns"][0]["acquired"] == 1
        and result["campaigns"][0]["spend"] == 10
    )
