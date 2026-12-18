"""Non-admin, loopback-only single-node replica set for FinSight development."""

import base64
import json
import os
import secrets
import shutil
import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

from pymongo import MongoClient
from pymongo.errors import PyMongoError

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "artifacts" / "local"
RS = "finLocal"
DATABASES = ["app", "finance", "marketing", "analytics", "research"]


def server_binary():
    path = os.getenv("MONGOD_BIN") or shutil.which("mongod")
    if path:
        return path
    options = sorted(Path("C:/Program Files/MongoDB/Server").glob("*/bin/mongod.exe"))
    if not options:
        raise RuntimeError("Install MongoDB Server or set MONGOD_BIN")
    return str(options[-1])


def connect(port, user=None, password=None):
    options = dict(username=user, password=password, authSource="admin") if user else {}
    return MongoClient(
        "127.0.0.1",
        port,
        directConnection=True,
        uuidRepresentation="standard",
        serverSelectionTimeoutMS=6000,
        connectTimeoutMS=2000,
        tz_aware=True,
        connect=False,
        **options,
    )


@contextmanager
def replica(folder=STATE, port=27957):
    folder = folder.resolve()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    with socket.socket() as check:
        if port and os.name == "posix":
            # An exited mongod can leave connections in TIME_WAIT during restart.
            check.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        check.bind(("127.0.0.1", port))
        port = check.getsockname()[1]
    secret = folder / "private.json"
    key = folder / "cluster.key"
    dbpath = folder / "database"
    dbpath.mkdir(exist_ok=True)
    if not secret.exists():
        if any(dbpath.iterdir()):
            raise RuntimeError(
                "Existing data without credentials. Refusing initialization."
            )
        secret.write_text(
            json.dumps({k: secrets.token_hex(32) for k in ["owner", "runtime"]})
        )
        secret.chmod(0o600)
        key.write_text(base64.b64encode(os.urandom(384)).decode())
        key.chmod(0o600)
    credentials = json.loads(secret.read_text())
    host = f"127.0.0.1:{port}"
    args = [
        server_binary(),
        "--port",
        str(port),
        "--bind_ip",
        "127.0.0.1",
        "--dbpath",
        str(dbpath),
        "--logpath",
        str(folder / "server.log"),
        "--logappend",
        "--replSet",
        RS,
        "--keyFile",
        str(key),
        "--auth",
        "--wiredTigerCacheSizeGB",
        "0.25",
    ]
    with (folder / "startup.log").open("ab") as output:
        proc = subprocess.Popen(
            args,
            stdout=output,
            stderr=output,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    bootstrap = connect(port)
    owner = connect(port, "owner", credentials["owner"])
    runtime = connect(port, "runtime", credentials["runtime"])
    try:
        for attempt in range(50):
            if proc.poll() is not None:
                raise RuntimeError(
                    f"mongod exited {proc.returncode}. Inspect {folder}/server.log"
                )
            try:
                hello = bootstrap.admin.command("hello")
                if not hello.get("setName"):
                    bootstrap.admin.command(
                        "replSetInitiate",
                        {"_id": RS, "members": [{"_id": 0, "host": host}]},
                    )
                if hello.get("isWritablePrimary") and hello.get("setName") == RS:
                    break
            except PyMongoError:
                if attempt == 49:
                    raise
            time.sleep(0.35)
        else:
            raise RuntimeError("No writable primary")
        if not (folder / "owner.ready").exists():
            try:
                bootstrap.admin.command(
                    "createUser", "owner", pwd=credentials["owner"], roles=["root"]
                )
            except PyMongoError:
                owner.admin.command("ping")
            (folder / "owner.ready").touch()
        if not owner.admin.command("usersInfo", "runtime")["users"]:
            owner.admin.command(
                "createUser",
                "runtime",
                pwd=credentials["runtime"],
                roles=[
                    {
                        "role": "readWrite" if db in ("app", "analytics") else "read",
                        "db": "finsight_" + db,
                    }
                    for db in DATABASES
                ],
            )
        runtime.admin.command("ping")
        yield owner, runtime
    finally:
        if proc.poll() is None:
            try:
                owner.admin.command("shutdown", force=True, timeoutSecs=2)
            except PyMongoError:
                pass
            try:
                proc.wait(12)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(10)
        for client in (bootstrap, owner, runtime):
            client.close()


if __name__ == "__main__":
    with replica() as (admin, api):
        print(
            "Authenticated local replica",
            api.admin.command("hello")["setName"],
            flush=True,
        )
