"""Run the FinSight development instance on loopback. Stop with Ctrl+C."""

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.offline import enable

enable()

import time
from backend.app.operations import configure_log, record
import multiprocessing as mp
import json

import uvicorn
from fastapi.staticfiles import StaticFiles

from backend.app.intake import work_once
from backend.app.main import app
from backend.app.report_jobs import tick
from scripts.local_db import ROOT, STATE, replica, connect
from scripts.seed_demo import configure_local_logins, seed


def worker(storage, stop, pulse):
    configure_log(STATE / "worker.log")
    c = connect(
        27957, "runtime", json.loads((STATE / "private.json").read_text())["runtime"]
    )

    def beat():
        pulse.value = time.monotonic()

    while not stop.wait(0.4):
        healthy = True
        for name, task in (
            ("reports", lambda: tick(c)),
            ("imports", lambda: work_once(c, storage, heartbeat=beat)),
        ):
            started = time.monotonic()
            try:
                if task():
                    record(name + ".cycle", None, 200, started)
            except Exception:
                healthy = False
                record(name + ".cycle", None, 503, started)
        if healthy:
            beat()
        else:
            stop.wait(2)


if __name__ == "__main__":
    dist = ROOT / "frontend/dist"
    if not (dist / "index.html").exists():
        raise SystemExit("Run npm run build in frontend first")
    with replica() as (owner, runtime):
        print("Demo records:", seed(owner), flush=True)
        configure_local_logins(owner.finsight_app, STATE)
        storage = STATE / "raw"
        storage.mkdir(exist_ok=True)
        app.state.mongo = runtime
        app.state.storage = storage
        app.mount("/", StaticFiles(directory=dist, html=True))
        stop = mp.Event()
        configure_log(STATE / "requests.log")
        pulse = mp.Value("d", 0.0, lock=False)
        app.state.worker_pulse = pulse
        thread = mp.Process(target=worker, args=(storage, stop, pulse), daemon=True)
        thread.start()
        try:
            print("Local sign-ins:", STATE / "demo-logins.json", flush=True)
            uvicorn.run(app, host="127.0.0.1", port=3000, access_log=False)
        finally:
            stop.set()
            thread.join(10)
