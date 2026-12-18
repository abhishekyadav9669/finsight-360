import json

import pytest

from scripts.check_logs import inspect_logs


def test_T30_log_screening(tmp_path):
    row = {
        "timestamp": "2026-12-17T07:10:00.000+00:00",
        "level": "info",
        "status": 200,
        "duration_ms": 1.5,
        "event": "/api/v1/reports/{key}/download",
        "request_id": "b" * 32,
    }
    log = tmp_path / "requests.log"
    log.write_text(json.dumps(row))
    worker = dict(row, request_id=None, event="reports.cycle")
    (tmp_path / "worker.log").write_text(json.dumps(worker))
    assert inspect_logs(tmp_path) == {"files": 2, "requests": 1, "worker_events": 1}
    for overrides in (
        {"event": "/api/v1/reports/private-id/download"},
        {"event": "/api/v1/auth/login?q=private"},
        {"request_id": "raw-id"},
        {"email": "someone@demo.invalid"},
        {"timestamp": "x"},
    ):
        log.write_text(json.dumps(row | overrides))
        with pytest.raises(ValueError, match="Unrecognized"):
            inspect_logs(tmp_path)
    log.write_text(json.dumps(row))
    (tmp_path / "private.json").write_text(json.dumps({"owner": "dummy-log-test"}))
    (tmp_path / "server.log").write_text("dummy-log-test")
    with pytest.raises(ValueError, match="Possible credential") as exc:
        inspect_logs(tmp_path)
    assert "dummy-log-test" not in str(exc.value)
