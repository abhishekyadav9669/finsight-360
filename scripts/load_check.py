"""Exercise the three G7 dashboard endpoints on an isolated local HTTP server."""

import argparse
import json
import math
import os
import platform
import socket
import statistics
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

import httpx
import uvicorn
from backend.app import portfolio, workspace
from backend.app.main import app
from scripts.local_db import ROOT, replica
from scripts.seed_demo import seed

ENDPOINTS = ("overview", "loans", "repayments")
USERS = 20


def stats(rows):
    values = sorted(ms for ms, ok in rows if ok)
    return dict(
        requests=len(rows),
        errors=len(rows) - len(values),
        error_rate=round(1 - len(values) / len(rows), 5),
        median_ms=round(statistics.median(values), 2) if values else None,
        p95_ms=round(values[math.ceil(0.95 * len(values)) - 1], 2) if values else None,
    )


def plans(c, version):
    out = {}
    db = c.finsight_finance
    for name in ["loans", "repayment_schedules", "repayments", "loan_applications"]:
        spec = {"find": name, "filter": {"version": version}}
        info = db.command("explain", spec, verbosity="executionStats")
        stats = info["executionStats"]
        plan = info["queryPlanner"]["winningPlan"]
        node = plan.get("queryPlan", plan)
        stages = []
        while node:
            stages.append(node["stage"])
            node = node.get("inputStage")
        out[name] = dict(
            stages=stages,
            indexes=sorted(db[name].index_information()),
            **{
                k: stats[k]
                for k in (
                    "nReturned",
                    "totalDocsExamined",
                    "totalKeysExamined",
                    "executionTimeMillis",
                )
            },
        )
    return out


def exercise(stack, folder, port, owner, counts, rounds):
    sample = owner.finsight_app.users.find_one({"role": "analyst"})
    password = json.loads((folder / "demo-logins.json").read_text())[
        "analyst@demo.invalid"
    ]
    clients = []
    for i in range(USERS):
        email = f"load-{i}@demo.invalid"
        owner.finsight_app.users.insert_one(
            dict(
                role="analyst",
                active=True,
                email=email,
                password_hash=sample["password_hash"],
            )
        )
        client = stack.enter_context(
            httpx.Client(
                base_url=f"http://127.0.0.1:{port}/api/v1/",
                trust_env=False,
                timeout=180,
            )
        )
        client.post(
            "auth/login", json=dict(email=email, password=password)
        ).raise_for_status()
        clients.append(client)
    version = owner.finsight_app.datasets.find_one({"_id": "portfolio"})["active"]
    cold = {}
    expected = {}
    for name in ENDPOINTS:
        portfolio._aggregate.cache_clear()
        portfolio.load.cache_clear()
        workspace.overview_totals.cache_clear()
        t = time.perf_counter()
        payload = clients[0].get("analytics/" + name).raise_for_status().json()["data"]
        cold[name] = round(1000 * (time.perf_counter() - t), 2)
        if name == "overview":
            assert payload["loans"] == counts["loans"]
        else:
            assert payload["snapshot"] == version and "M07" in payload["metrics"]
        expected[name] = payload
        print(name, "cold ms", cold[name], flush=True)
    for name in ENDPOINTS:
        assert (
            clients[0].get("analytics/" + name).raise_for_status().json()["data"]
            == expected[name]
        )
    assert expected["loans"] == expected["repayments"]
    gate = threading.Barrier(USERS, timeout=90)

    def hit(i, name):
        gate.wait()
        started = time.perf_counter()
        try:
            r = clients[i].get("analytics/" + name)
            duration = 1000 * (time.perf_counter() - started)
            return duration, r.status_code == 200 and r.json().get("data") == expected[
                name
            ]
        except (httpx.HTTPError, ValueError):
            return 1000 * (time.perf_counter() - started), False

    results = {k: [] for k in ENDPOINTS}
    with ThreadPoolExecutor(max_workers=USERS) as pool:
        for iteration in range(rounds):
            for name in ENDPOINTS:
                jobs = [pool.submit(hit, i, name) for i in range(USERS)]
                results[name].extend(f.result() for f in jobs)
    return dict(
        portfolio_metrics=expected["loans"]["metrics"],
        snapshot=version,
        first_request_ms=cold,
        warm={k: stats(v) for k, v in results.items()},
        query_plans=plans(owner, version),
    )


def run(profile, rounds=5):
    with (
        tempfile.TemporaryDirectory(prefix="fin-load-") as tmp,
        socket.socket() as sock,
    ):
        folder = Path(tmp)
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        t = time.perf_counter()
        with replica(folder, 0) as (owner, runtime):
            startup = time.perf_counter() - t
            t = time.perf_counter()
            print("Seeding isolated", profile, flush=True)
            counts = seed(owner, folder, profile=profile)
            seed_time = time.perf_counter() - t
            print("Seeded", sum(counts.values()), "rows", flush=True)
            app.state.mongo = runtime
            app.state.storage = folder / "raw"
            app.state.storage.mkdir()
            api = uvicorn.Server(
                uvicorn.Config(
                    app,
                    host="127.0.0.1",
                    port=port,
                    access_log=False,
                    log_level="warning",
                )
            )
            thread = threading.Thread(
                target=api.run, kwargs={"sockets": [sock]}, daemon=True
            )
            thread.start()
            try:
                for _ in range(300):
                    if api.started:
                        break
                    time.sleep(0.1)
                if not api.started:
                    raise RuntimeError("HTTP startup failed")
                with ExitStack() as stack:
                    report = exercise(stack, folder, port, owner, counts, rounds)
                status = owner.admin.command("serverStatus")
                info = owner.admin.command("hostInfo")["system"]
                report.update(
                    profile=profile,
                    concurrency=USERS,
                    rounds=rounds,
                    counts=counts,
                    mongo_start_seconds=round(startup, 2),
                    seed_seconds=round(seed_time, 2),
                    os=platform.system() + " " + platform.release(),
                    logical_cpus=os.cpu_count(),
                    cpu=platform.processor(),
                    ram_mb=info.get("memSizeMB"),
                    mongo_resident_mb=status["mem"]["resident"],
                    mongo_version=status["version"],
                    python=platform.python_version(),
                    db_directory_bytes=sum(
                        p.stat().st_size
                        for p in (folder / "database").rglob("*")
                        if p.is_file()
                    ),
                )
                return report
            finally:
                api.should_exit = True
                thread.join(10)
                portfolio.load.cache_clear()
                portfolio._aggregate.cache_clear()
                workspace.overview_totals.cache_clear()


if __name__ == "__main__":
    from scripts.offline import enable

    enable()
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", choices=["full", "demo"])
    args = parser.parse_args()
    result = run(args.profile)
    dest = ROOT / "artifacts" / ("load-" + args.profile + ".json")
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["warm"]))
    if any(
        m["errors"] or (args.profile == "demo" and m["p95_ms"] > 2000)
        for m in result["warm"].values()
    ):
        raise SystemExit(1)
