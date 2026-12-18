"""Check the native demo and retain verified encrypted daily backups."""

import argparse
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import time

import httpx
from scripts.local_db import STATE, connect
from scripts.offline import enable
from scripts.recovery import BASE, KEY, backup, key_file, restore

IST = timezone(timedelta(hours=5, minutes=30))
HEALTH_URL = "http://127.0.0.1:3000/api/v1/health/ready"
OPS = STATE / "maintenance"
DAILY = BASE / "verified-daily"
ARCHIVE = re.compile(r"(\d{4}-\d{2}-\d{2})\.fsb")


@contextmanager
def exclusive(path):
    """An OS lock is released even if the scheduler terminates the process."""
    with path.open("a+b") as handle:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt

            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                yield False
                return
        else:
            import fcntl

            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
        yield True


def probe():
    try:
        response = httpx.get(HEALTH_URL, timeout=4, trust_env=False)
        return (
            "ready"
            if response.is_success and response.json().get("data") == {"ready": True}
            else "unready"
        )
    except (httpx.HTTPError, ValueError, AttributeError):
        return "unreachable"


def expired_archives(folder):
    """Keep seven daily backups and the newest older backup in each of four weeks."""
    dated = []
    for path in folder.iterdir():
        match = ARCHIVE.fullmatch(path.name)
        if match and path.is_file() and not path.is_symlink():
            try:
                dated.append((date.fromisoformat(match[1]), path))
            except ValueError:
                continue
    older = sorted(dated, reverse=True)[7:]
    weeks, expired = set(), []
    for day, path in older:
        year, week, _ = day.isocalendar()
        bucket = (year, week)
        if bucket in weeks or len(weeks) == 4:
            expired.append(path)
        else:
            weeks.add(bucket)
    return expired


def daily_snapshot(source, state, folder, key_path, day):
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / (day.isoformat() + ".fsb")
    if destination.is_file() and not destination.is_symlink():
        key_file(key_path)
        return {"backup": "up_to_date", "file": destination.name}
    has_history = any(ARCHIVE.fullmatch(path.name) for path in folder.iterdir())
    key = key_file(key_path, create=not has_history)
    # Stage on the same drive. Failed snapshots never enter the retention set.
    with TemporaryDirectory(prefix="pending-", dir=folder) as tmp:
        stage = Path(tmp) / "candidate.fsb"
        backup(source, state, stage, key)
        result = restore(stage, key, Path(tmp) / "restore")
        if not result["verified"]:
            raise RuntimeError("Backup restore did not verify")
        if os.name == "nt":
            stage.rename(destination)
        else:
            os.link(stage, destination)
    expired = expired_archives(folder)
    for path in expired:
        if path.is_symlink() or path.resolve().parent != folder.resolve():
            raise ValueError("Unexpected archive path")
        path.unlink(missing_ok=True)
    return {
        "backup": "verified",
        "file": destination.name,
        "loans": result["loans"],
        "restore_seconds": result["restore_seconds"],
        "expired": len(expired),
    }


def cycle(ops=OPS, daily=DAILY):
    ops.mkdir(parents=True, exist_ok=True)
    with exclusive(ops / "cycle.lock") as acquired:
        if not acquired:
            return {"cycle": "busy"}
        instant = datetime.now(IST)
        status = {
            "checked_at": instant.isoformat(),
            "health": probe(),
            "backup": "waiting",
        }
        if status["health"] == "ready":
            try:
                credentials = json.loads((STATE / "private.json").read_text())
                with connect(27957, "owner", credentials["owner"]) as source:
                    status.update(
                        daily_snapshot(source, STATE, daily, KEY, instant.date())
                    )
            except Exception as error:
                status.update(backup="failed", error=type(error).__name__)
        latest = ops / "latest.json"
        try:
            prior = json.loads(latest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            prior = {}
        tmp = latest.with_suffix(".pending")
        tmp.write_text(json.dumps(status) + "\n", encoding="utf-8")
        tmp.replace(latest)
        if (
            status["health"] != prior.get("health")
            or status["backup"] in ("verified", "failed")
            or prior.get("backup") == "failed"
        ):
            handler = RotatingFileHandler(
                ops / "events.jsonl", maxBytes=250_000, backupCount=3, encoding="utf-8"
            )
            try:
                handler.emit(
                    logging.LogRecord(
                        "finsight.maintenance",
                        logging.INFO,
                        __file__,
                        0,
                        json.dumps(status),
                        (),
                        None,
                    )
                )
            finally:
                handler.close()
        return status


def main():
    enable()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--watch", action="store_true", help="Repeat every five minutes"
    )
    options = parser.parse_args()
    while True:
        status = cycle()
        if not options.watch:
            print(json.dumps(status))
            return int(
                status.get("cycle") != "busy"
                and (status["health"] != "ready" or status["backup"] == "failed")
            )
        time.sleep(300)


if __name__ == "__main__":
    raise SystemExit(main())
