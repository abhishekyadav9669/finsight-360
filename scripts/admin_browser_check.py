"""Test admin, research, reports and import on a disposable MongoDB replica, never on the user's demo."""

import os
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from fastapi.staticfiles import StaticFiles

from scripts.local_db import ROOT, replica
from scripts.seed_demo import seed
from scripts.compose_check import check_stack
import json
from backend.app.intake import ingest, work_once
from backend.app.main import app
from backend.app.report_jobs import tick


def main():
    with (
        tempfile.TemporaryDirectory(prefix="fin-admin-test-") as tmp,
        socket.socket() as listener,
    ):
        folder = Path(tmp)
        storage = folder / "raw"
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        with replica(folder, 0) as (owner, runtime):
            seed(owner, folder)
            content = (ROOT / "frontend/public/sample.csv").read_bytes()
            job = ingest(runtime, storage, "analyst@demo.invalid", "test.csv", content)
            # Reproduce a temporary storage failure without touching any live files.
            try:
                work_once(runtime, folder / "unavailable")
            except FileNotFoundError:
                pass
            assert (
                runtime.finsight_app.jobs.find_one({"_id": job["job"]})["status"]
                == "failed"
            )
            app.state.mongo = runtime
            app.state.storage = storage
            app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True))
            server = uvicorn.Server(
                uvicorn.Config(
                    app,
                    host="127.0.0.1",
                    port=port,
                    access_log=False,
                    log_level="warning",
                )
            )
            thread = threading.Thread(
                target=server.run, kwargs={"sockets": [listener]}, daemon=True
            )
            done = threading.Event()

            imports = threading.Event()

            def run_reports():
                while not done.wait(0.6):
                    tick(runtime)
                    if imports.is_set():
                        work_once(runtime, storage)

            reports = threading.Thread(target=run_reports, daemon=True)
            reports.start()
            thread.start()
            try:
                for _ in range(100):
                    if server.started:
                        break
                    time.sleep(0.1)
                assert server.started
                base_url = f"http://127.0.0.1:{port}"
                logins = json.loads((folder / "demo-logins.json").read_text())
                receipt = check_stack(base_url, logins)
                check_stack(base_url, logins, receipt)
                env = dict(
                    os.environ,
                    FIN_ADMIN_TEST_PORT=str(port),
                    FIN_ADMIN_TEST_DIR=str(folder),
                )
                subprocess.run(
                    [
                        "node",
                        "node_modules/@playwright/test/cli.js",
                        "test",
                        "tests/admin.spec.ts",
                        "tests/reports.spec.ts",
                        "tests/review.spec.ts",
                        "tests/advanced.spec.ts",
                        "--workers=1",
                        "--reporter=list",
                        "--output=../artifacts/admin-browser",
                    ],
                    env=env,
                    cwd=ROOT / "frontend",
                    check=True,
                    timeout=130,
                )
                assert work_once(runtime, storage)
                assert (
                    runtime.finsight_app.jobs.find_one({"_id": job["job"]})["status"]
                    == "done"
                )
                imports.set()
                runtime.finsight_app.settings.update_one(
                    {"_id": "limits"}, {"$set": {"assistant_enabled": True}}
                )
                subprocess.run(
                    [
                        "node",
                        "node_modules/@playwright/test/cli.js",
                        "test",
                        "tests/import.spec.ts",
                        "tests/cohorts.spec.ts",
                        "tests/usability.spec.ts",
                        "tests/role-navigation.spec.ts",
                        "--workers=1",
                        "--reporter=list",
                        "--output=../artifacts/import-browser",
                    ],
                    env=env,
                    cwd=ROOT / "frontend",
                    check=True,
                    timeout=300,
                )
                print(
                    "Admin actions and successful replay verified in disposable database."
                )
            finally:
                done.set()
                reports.join(10)
                server.should_exit = True
                thread.join(timeout=10)


if __name__ == "__main__":
    main()
