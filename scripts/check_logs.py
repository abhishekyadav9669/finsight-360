"""Screen local demo logs without printing log contents or credential values."""

from datetime import datetime
import json
import math
from pathlib import Path
import re

from scripts.check_release import SENSITIVE, local_values
from scripts.local_db import ROOT, STATE

FIELDS = {"timestamp", "level", "event", "request_id", "status", "duration_ms"}
WORKER = {"imports.cycle", "reports.cycle"}


def valid_event(row, routes, worker):
    if not isinstance(row, dict) or row.keys() != FIELDS:
        return False
    status, duration = row["status"], row["duration_ms"]
    if type(status) is not int or not 100 <= status <= 599:
        return False
    if (
        type(duration) not in (int, float)
        or not math.isfinite(duration)
        or duration < 0
    ):
        return False
    level = "error" if status >= 500 else "warning" if status >= 400 else "info"
    if row["level"] != level:
        return False
    stamp = datetime.fromisoformat(row["timestamp"])
    if (
        stamp.tzinfo is None
        or stamp.isoformat(timespec="milliseconds") != row["timestamp"]
    ):
        return False
    if worker:
        return row["event"] in WORKER and row["request_id"] is None
    return (row["event"] in routes or row["event"] == "unknown") and bool(
        re.fullmatch("[0-9a-f]{32}", row["request_id"])
    )


def inspect_logs(folder: Path):
    routes = json.loads((ROOT / "docs/research-openapi.json").read_bytes())["paths"]
    secrets = list(local_values(folder))
    files = requests = cycles = 0
    for path in folder.glob("*.log*"):
        if path.is_symlink() or not path.is_file():
            raise ValueError("Unexpected log path")
        files += 1
        data = path.read_bytes()
        if SENSITIVE.search(data) or any(value in data for value in secrets):
            raise ValueError("Possible credential in local log")
        if path.name.split(".")[0] not in {"worker", "requests"}:
            continue
        worker = path.name.startswith("worker.")
        for line in data.splitlines():
            try:
                clean = valid_event(json.loads(line), routes, worker)
            except (ValueError, TypeError, OverflowError):
                clean = False
            if not clean:
                raise ValueError("Unrecognized field or value in application log")
            if worker:
                cycles += 1
            else:
                requests += 1
    if not requests:
        raise ValueError("Use the local demo before checking request logs")
    return dict(files=files, requests=requests, worker_events=cycles)


if __name__ == "__main__":
    print(json.dumps(inspect_logs(STATE)))
