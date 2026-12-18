import pytest
import duckdb
from scripts.offline import local_only
from scripts.query_worker import validate, Rejected


def test_offline_policy():
    for event in ("socket.bind", "socket.connect", "socket.sendto"):
        for host in ("127.0.0.1", "::1"):
            local_only(event, (None, (host, 3000)))
        for host in ("0.0.0.0", "192.0.2.1", "example.invalid", "::"):
            with pytest.raises(PermissionError):
                local_only(event, (None, (host, 80)))
    with pytest.raises(PermissionError):
        local_only("socket.getaddrinfo", ("example.invalid", 443))


@pytest.mark.parametrize(
    "query",
    [
        "DELETE FROM LoanFacts",
        "SELECT * FROM LoanFacts; SELECT * FROM Aging",
        "SELECT * FROM information_schema.tables",
        "PRAGMA version",
        "SELECT * FROM read_csv('anything')",
        "SELECT * FROM unlisted",
        "SELECT current_setting('threads') FROM Dates",
        "SELECT * FROM LoanFacts CROSS JOIN Dates",
        "WITH x AS (SELECT * FROM unlisted) SELECT * FROM x",
        "SELECT * FROM Dates UNION SELECT * FROM Dates",
        "SELECT * FROM Dates JOIN range(10) x ON true",
    ],
)
def test_read_only_parser(query):
    with duckdb.connect(config={"enable_external_access": False}) as db:
        with pytest.raises(Rejected):
            validate(db, query)
