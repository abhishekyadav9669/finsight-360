"""Readiness failures must be observable without recording request contents."""

import json
import time
from types import SimpleNamespace

from fastapi.testclient import TestClient
from pymongo.errors import ConnectionFailure

from backend.app import operations
from backend.app.main import app
from backend.app.workspace import client


class LocalProbe:
    def command(self, name):
        assert name == "ping"
        return {"ok": 1}


def test_ready_requires_recent_worker_and_space(monkeypatch, tmp_path):
    db = SimpleNamespace(admin=LocalProbe())
    state = app.state
    monkeypatch.setattr(state, "storage", tmp_path, raising=False)
    pulse = SimpleNamespace(value=0)
    monkeypatch.setattr(state, "worker_pulse", pulse, raising=False)
    monkeypatch.setitem(app.dependency_overrides, client, lambda: db)
    web = TestClient(app)
    url = "/api/v1/health/ready"
    assert web.get(url).status_code == 503
    pulse.value = time.monotonic()
    response = web.get(url)
    assert response.status_code == 200
    assert response.headers["x-request-id"] == response.json()["meta"]["request_id"]
    pulse.value -= operations.MAX_AGE + 2
    assert web.get(url).status_code == 503
    assert web.get("/api/v1/health/live").status_code == 200
    pulse.value = time.monotonic()
    monkeypatch.setattr(
        operations.shutil, "disk_usage", lambda path: SimpleNamespace(free=1)
    )
    assert web.get(url).status_code == 503


def test_storage_and_database_failure(tmp_path):
    def down(name):
        raise ConnectionFailure("example")

    state = SimpleNamespace(storage=tmp_path / "missing")
    result = operations.health(
        state, SimpleNamespace(admin=SimpleNamespace(command=down))
    )
    assert not result["database"] and not result["storage"] and not result["ready"]


def test_request_logs_use_route_templates(monkeypatch):
    captured = []
    monkeypatch.setattr(operations.events, "info", captured.append)
    web = TestClient(app)
    res = web.get("/api/v1/reports/private-test-value/download?sample=private-filter")
    assert res.status_code in (401, 503)
    assert (
        "private-test-value" not in captured[-1]
        and "private-filter" not in captured[-1]
    )
    event = json.loads(captured[-1])
    assert event["event"] == "/api/v1/reports/{key}/download"
    assert event["request_id"] == res.headers["x-request-id"]
    assert event["status"] == res.status_code and event["duration_ms"] >= 0
    monkeypatch.setitem(app.dependency_overrides, client, lambda: LocalProbe())
    bad = web.post("/api/v1/auth/login", json={"password": "private-input"})
    assert bad.status_code == 422
    assert bad.json()["request_id"] == bad.headers["x-request-id"]
    assert "private-input" not in str(captured)
