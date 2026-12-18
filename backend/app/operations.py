"""Small, local-only service checks and allow-listed operational events."""

from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
import shutil
import time

from pymongo.errors import PyMongoError

request_id = ContextVar("request_id", default=None)
events = logging.getLogger("finsight.ops")
MIN_FREE = 100 * 1024 * 1024
MAX_AGE = 180


def configure_log(path):
    handler = RotatingFileHandler(
        path, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(message)s"))
    events.addHandler(handler)
    events.setLevel(logging.INFO)
    events.propagate = False


def record(event, identifier, status, start):
    events.info(
        json.dumps(
            dict(
                timestamp=datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                level="error"
                if status >= 500
                else "warning"
                if status >= 400
                else "info",
                event=event,
                request_id=identifier,
                status=status,
                duration_ms=round((time.monotonic() - start) * 1000, 2),
            )
        )
    )


def health(state, client):
    database = False
    try:
        database = client.admin.command("ping").get("ok") == 1
    except PyMongoError:
        pass
    free = None
    try:
        if state.storage.is_dir():
            free = shutil.disk_usage(state.storage).free
    except OSError:
        pass
    pulse = getattr(state, "worker_pulse", None)
    last = pulse.value if pulse is not None else None
    age = round(max(0, time.monotonic() - last), 1) if last else None
    if pulse is None:
        worker = "unmonitored"
    elif not last:
        worker = "starting"
    elif age > MAX_AGE:
        worker = "stale"
    else:
        worker = "online"
    storage = free is not None and free >= MIN_FREE
    return dict(
        ready=database and storage and worker in ("online", "unmonitored"),
        database=database,
        storage=storage,
        free_mb=free // (1024 * 1024) if free is not None else None,
        worker=worker,
        heartbeat_seconds=age,
    )
