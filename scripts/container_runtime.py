"""Private local Compose services. Never invoked by the Windows demo launcher."""

import base64
from pathlib import Path
import json
import os
import secrets
import sys
import time

from pymongo import MongoClient
from pymongo.errors import PyMongoError

from scripts.local_db import DATABASES, RS

KEYS = Path("/keys")
STORAGE = Path("/storage")
USERS = ("migrate", "api", "worker")


def provision():
    # Separate named volumes. Only the bootstrap process sees the entire set.
    for name in ("replica", "owner", *USERS, "logins", "storage"):
        directory = KEYS / name
        directory.mkdir(exist_ok=True)
        uid = 999 if name == "replica" else 10001
        if name not in ("storage", "logins"):
            target = directory / "secret"
            if not target.exists():
                temporary = directory / ".pending"
                temporary.write_bytes(
                    base64.b64encode(os.urandom(384))
                    if name == "replica"
                    else secrets.token_hex(32).encode()
                )
                temporary.chmod(0o400)
                temporary.replace(target)
            os.chown(target, uid, uid)
            target.chmod(0o400)
        os.chown(directory, uid, uid)
        directory.chmod(0o700)


def roles(name):
    if name not in USERS:
        raise ValueError("Unknown service")
    result = []
    for db in DATABASES:
        writable = (
            name == "migrate" or db == "app" or (name == "api" and db == "analytics")
        )
        result.append(
            dict(db="finsight_" + db, role="readWrite" if writable else "read")
        )
        if name == "migrate":
            result.append(dict(db="finsight_" + db, role="dbAdmin"))
    return result


def credential(name):
    return (KEYS / name / "secret").read_text().strip()


def connection(name, host="db", port=27017, password=None):
    options = {}
    if name:
        options = dict(
            username=name, password=password or credential(name), authSource="admin"
        )
    return MongoClient(
        host,
        port,
        directConnection=True,
        uuidRepresentation="standard",
        tz_aware=True,
        serverSelectionTimeoutMS=3500,
        connectTimeoutMS=2500,
        **options,
    )


def configure_users(owner, passwords):
    for name in USERS:
        if owner.admin.command("usersInfo", name)["users"]:
            owner.admin.command("updateUser", name, roles=roles(name))
        else:
            owner.admin.command(
                "createUser", name, pwd=passwords[name], roles=roles(name)
            )


def initialize():
    # Share only the database network namespace for first-user localhost access.
    with connection(None, "127.0.0.1") as local:
        for _ in range(90):
            try:
                info = local.admin.command("hello")
                if not info.get("setName"):
                    local.admin.command(
                        "replSetInitiate",
                        {"_id": RS, "members": [{"_id": 0, "host": "db:27017"}]},
                    )
                elif info["setName"] == RS and info.get("isWritablePrimary"):
                    break
            except PyMongoError:
                pass
            time.sleep(1)
        else:
            raise RuntimeError("Replica did not elect a primary")
        with connection("owner", "127.0.0.1") as owner:
            try:
                owner.admin.command("usersInfo", "owner")
            except PyMongoError:
                local.admin.command(
                    "createUser", "owner", pwd=credential("owner"), roles=["root"]
                )
            with connection("owner", "127.0.0.1") as authenticated:
                configure_users(authenticated, {k: credential(k) for k in USERS})


class Pulse:
    def __init__(self, root):
        self.path = root / "worker.status"

    def beat(self):
        tmp = self.path.with_suffix(".pending")
        tmp.write_text(str(time.time()))
        tmp.replace(self.path)

    @property
    def value(self):
        try:
            age = time.time() - float(self.path.read_text())
            if 0 <= age <= 180:
                return time.monotonic() - age
        except (ValueError, OSError):
            pass
        return 0.0


def run_jobs(client, raw, pulse):
    from backend.app.intake import work_once
    from backend.app.report_jobs import tick

    tick(client)
    work_once(client, raw, heartbeat=pulse.beat)
    pulse.beat()


def serve(client, raw, pulse):
    import uvicorn
    from backend.app.main import app

    app.state.mongo = client
    app.state.storage = raw
    app.state.worker_pulse = pulse
    uvicorn.run(app, host="0.0.0.0", port=8000, access_log=False, proxy_headers=False)


def main(mode):
    if mode == "keys":
        return provision()
    if mode == "db-init":
        return initialize()
    if mode == "credentials":
        print(
            json.dumps(
                json.loads((KEYS / "logins/demo-logins.json").read_text()), indent=2
            )
        )
        return
    if mode in ("migrate", "seed"):
        from scripts.seed_demo import configure_local_logins, migration, seed

        with connection("migrate") as c:
            if mode == "seed":
                print(seed(c, KEYS / "logins"))
                configure_local_logins(c.finsight_app, KEYS / "logins")
            else:
                migration(c)
        return
    if mode not in ("api", "worker"):
        raise ValueError("Unknown mode")
    from backend.app.operations import configure_log, record

    raw = STORAGE / "raw"
    raw.mkdir(exist_ok=True)
    pulse = Pulse(STORAGE)
    configure_log(STORAGE / (mode + ".log"))
    with connection(mode) as client:
        client.admin.command("ping")
        if mode == "api":
            return serve(client, raw, pulse)
        while True:
            started = time.monotonic()
            try:
                run_jobs(client, raw, pulse)
            except Exception:
                record("worker.cycle", None, 503, started)
                time.sleep(2)
            time.sleep(0.5)


if __name__ == "__main__":
    main(sys.argv[1])
