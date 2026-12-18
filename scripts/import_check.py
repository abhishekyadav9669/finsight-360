"""Measure concurrent transaction uploads through HTTP on a disposable replica."""

import argparse
import csv
import json
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.offline import enable

import httpx
import uvicorn

from backend.app.intake import FIELDS, work_once
from backend.app.main import app
from scripts.local_db import replica
from scripts.seed_demo import seed


def peak_python_bytes():
    import sys

    if sys.platform == "win32":
        import ctypes as ct
        from ctypes import wintypes

        class Counters(ct.Structure):
            _fields_ = [
                ("size", wintypes.DWORD),
                ("faults", wintypes.DWORD),
                ("peak_working_set", ct.c_size_t),
                ("remaining", ct.c_size_t * 7),
            ]

        get_process = ct.windll.kernel32.GetCurrentProcess
        get_process.restype = wintypes.HANDLE
        get_info = ct.windll.psapi.GetProcessMemoryInfo
        get_info.argtypes = (wintypes.HANDLE, ct.POINTER(Counters), wintypes.DWORD)
        data = Counters()
        data.size = ct.sizeof(data)
        if not get_info(get_process(), ct.byref(data), data.size):
            raise ct.WinError()
        return data.peak_working_set
    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def make_file(path, n, prefix):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(FIELDS)
        for i in range(n):
            writer.writerow((i, "C0", "31/01/2026", "1,200.50", "APP", f"{prefix}{i}"))


def measure(call, *args, **kwargs):
    start = time.perf_counter()
    result = call(*args, **kwargs)
    return result, round(time.perf_counter() - start, 2)


def exercise(folder, port, owner, runtime, rows):
    credentials = json.loads((folder / "demo-logins.json").read_text())
    result = {"rows_per_file": rows, "concurrent_requests": 2, "files": {}}
    with ExitStack() as stack, ThreadPoolExecutor(max_workers=2) as pool:
        clients, files = {}, {}
        for role in ("analyst", "admin"):
            file = folder / f"{role}.csv"
            make_file(file, rows, role[0:2])
            files[role] = file
            result["files"][role] = {"bytes": file.stat().st_size}
            web = stack.enter_context(
                httpx.Client(
                    base_url=f"http://127.0.0.1:{port}/api/v1/",
                    timeout=600,
                    trust_env=False,
                )
            )
            email = role + "@demo.invalid"
            login = web.post(
                "auth/login", json={"email": email, "password": credentials[email]}
            )
            web.headers["x-csrf-token"] = login.raise_for_status().json()["data"][
                "csrf"
            ]
            clients[role] = web

        def upload(role):
            with files[role].open("rb") as fp:
                return (
                    clients[role]
                    .post(
                        "datasets/import",
                        files={"file": (files[role].name, fp, "text/csv")},
                    )
                    .raise_for_status()
                    .json()["data"]
                )

        started = time.perf_counter()
        futures = {role: pool.submit(measure, upload, role) for role in clients}
        uploads = {}
        for role, future in futures.items():
            uploads[role], result["files"][role]["upload_seconds"] = future.result()
            assert not uploads[role]["duplicate"]
        result["concurrent_upload_seconds"] = round(time.perf_counter() - started, 2)
        print("Concurrent uploads accepted", flush=True)
        assert (
            clients["admin"]
            .get(f"versions/{uploads['analyst']['version']}/profile")
            .status_code
            == 404
        )

        def profile_queue():
            for _ in uploads:
                assert work_once(runtime, app.state.storage)

        _, result["worker_profile_seconds"] = measure(profile_queue)

        def publish(role):
            web, upload_data = clients[role], uploads[role]
            job = (
                web.get(f"jobs/{upload_data['job']}").raise_for_status().json()["data"]
            )
            assert job["status"] == "done"
            profile = (
                web.get(f"versions/{upload_data['version']}/profile")
                .raise_for_status()
                .json()["data"]["profile"]
            )
            assert profile["rows"] == profile["quarantined"] == rows

            def preview():
                return (
                    web.post(
                        f"versions/{upload_data['version']}/recipes",
                        params={"day_first": "true", "grouped": "true"},
                    )
                    .raise_for_status()
                    .json()["data"]
                )

            info = result["files"][role]
            recipe, info["preview_seconds"] = measure(preview)
            assert recipe["profile"]["accepted"] == rows
            url = f"recipes/{recipe['recipe']}"
            web.post(url + "/approve").raise_for_status()
            response, info["publish_seconds"] = measure(web.post, url + "/publish")
            expected = response.raise_for_status().json()["data"]
            assert expected == recipe["profile"]
            response, info["retry_seconds"] = measure(web.post, url + "/publish")
            assert response.raise_for_status().json()["data"] == expected
            active = owner.finsight_app.datasets.find_one(
                {"_id": "import-" + role + "@demo.invalid"}
            )
            assert active["active"] == recipe["recipe"]
            records = owner.finsight_analytics.records
            assert records.count_documents({"version": active["active"]}) == rows
            last = records.find_one(
                {"version": active["active"], "external_id": str(rows - 1)}
            )
            assert (last["date"], str(last["amount"]), last["source"]) == (
                "2026-01-31",
                "1200.50",
                "app",
            )
            return rows

        print(
            "Worker profiles stored; starting both review and publish flows", flush=True
        )
        started = time.perf_counter()
        result["published_rows"] = sum(pool.map(publish, clients))
        result["concurrent_review_publish_seconds"] = round(
            time.perf_counter() - started, 2
        )
        result["python_peak_bytes"] = peak_python_bytes()
        status = owner.admin.command("serverStatus")
        result["mongodb_resident_mb_after_publish"] = status["mem"]["resident"]
        result["mongodb_version"] = status["version"]
        return result


def run(rows):
    with TemporaryDirectory(prefix="fin-import-check-") as tmp, socket.socket() as sock:
        folder = Path(tmp)
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        with replica(folder, 0) as (owner, runtime):
            seed(owner, folder)
            app.state.mongo = runtime
            app.state.storage = folder / "raw"
            app.state.storage.mkdir()
            server = uvicorn.Server(
                uvicorn.Config(app, log_level="warning", access_log=False)
            )
            thread = threading.Thread(
                target=server.run, kwargs={"sockets": [sock]}, daemon=True
            )
            thread.start()
            try:
                deadline = time.monotonic() + 30
                while (
                    not server.started
                    and thread.is_alive()
                    and time.monotonic() < deadline
                ):
                    time.sleep(0.1)
                if not server.started:
                    raise RuntimeError("Local import check server did not start")
                return exercise(folder, port, owner, runtime, rows)
            finally:
                server.should_exit = True
                thread.join(10)


if __name__ == "__main__":
    enable()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=1_000_000)
    args = parser.parse_args()
    if not 1 <= args.rows <= 1_000_000:
        parser.error("--rows must be between 1 and 1000000")
    print(json.dumps(run(args.rows), indent=2))
