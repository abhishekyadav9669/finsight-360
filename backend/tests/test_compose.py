"""Exercise the Compose users and shared worker state against a disposable native replica."""

import secrets
import json
from fastapi.testclient import TestClient
from pymongo.errors import OperationFailure
import pytest
from backend.app.main import app
from scripts.local_db import replica
from scripts.container_runtime import (
    configure_users,
    connection,
    Pulse,
    USERS,
    run_jobs,
)
from scripts.seed_demo import migration, seed


def test_deployment_roles_and_restart(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    pulse = Pulse(tmp_path)
    passwords = {name: secrets.token_hex(32) for name in USERS}
    with replica(tmp_path, 0) as (owner, _):
        port = owner.address[1]
        configure_users(owner, passwords)
        configure_users(owner, passwords)
        with connection("migrate", "127.0.0.1", port, passwords["migrate"]) as db:
            migration(db)
            counts = seed(db, tmp_path)
            version = db.finsight_app.datasets.find_one({"_id": "portfolio"})["active"]
            migration(db)
            assert seed(db, tmp_path) == counts
            assert (
                db.finsight_app.datasets.find_one({"_id": "portfolio"})["active"]
                == version
            )
        with (
            connection("api", "127.0.0.1", port, passwords["api"]) as api,
            connection("worker", "127.0.0.1", port, passwords["worker"]) as worker,
        ):
            for client in (api, worker):
                with pytest.raises(OperationFailure) as err:
                    client.finsight_finance.loans.insert_one({"_id": "blocked"})
                assert err.value.code == 13
            monkeypatch.setattr(app.state, "mongo", api, raising=False)
            monkeypatch.setattr(app.state, "storage", raw, raising=False)
            monkeypatch.setattr(app.state, "worker_pulse", pulse, raising=False)
            web = TestClient(app, base_url="http://localhost")
            url = "/api/v1"
            assert web.get(url + "/health/ready").status_code == 503
            run_jobs(worker, raw, pulse)
            assert web.get(url + "/health/ready").status_code == 200
            email = "analyst@demo.invalid"
            pwd = json.loads((tmp_path / "demo-logins.json").read_text())[email]
            web.headers["x-csrf-token"] = web.post(
                url + "/auth/login", json=dict(email=email, password=pwd)
            ).json()["data"]["csrf"]
            assert web.get(url + "/analytics/overview").json()["data"]["loans"] == 1200
            job = web.post(
                url + "/reports",
                json=dict(
                    request_id="compose-test-001",
                    type="executive",
                    version=version,
                    format="pdf",
                    filters={"start": "2025-12-02", "end": "2026-12-01"},
                ),
            )
            assert job.status_code == 202
            run_jobs(worker, raw, pulse)
            download = web.get(
                url + "/reports/" + job.json()["data"]["job_id"] + "/download"
            )
            assert download.status_code == 200 and download.content.startswith(b"%PDF")
            pulse.path.write_text("0")
            assert web.get(url + "/health/ready").status_code == 503
