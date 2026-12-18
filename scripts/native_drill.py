"""T32. Seed, shut down, dump and restore a private, disposable MongoDB demo."""

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from zipfile import ZipFile

from scripts.local_db import ROOT, replica
from scripts.recovery import (
    DATABASE_NAMES,
    STATIC,
    TRANSIENT,
    describe,
    safe_artifact,
    table_digest,
)


def tools():
    result = {}
    for name in ("mongodump", "mongorestore"):
        binary = shutil.which(name)
        if not binary and os.name == "nt":
            packaged = ROOT / "artifacts" / "tools-100.20.1" / (name + ".exe")
            if packaged.is_file():
                binary = str(packaged)
        if not binary:
            raise RuntimeError(
                f"Install MongoDB Database Tools on PATH. Missing {name}"
            )
        result[name] = binary
    return result


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def native(binary, owner, folder, *args):
    host, port = owner.address
    require(host == "127.0.0.1", "Expected a disposable loopback database")
    config = folder / "tool.yml"
    password = json.loads((folder / "private.json").read_bytes())["owner"]
    with config.open("x", encoding="ascii") as fp:
        config.chmod(0o600)
        fp.write("password: " + json.dumps(password) + "\n")
    try:
        result = subprocess.run(
            [
                binary,
                "--config=" + str(config),
                "--host=127.0.0.1",
                "--port=" + str(port),
                "--authenticationDatabase=admin",
                "--username=owner",
                "--gzip",
                *args,
            ],
            capture_output=True,
            timeout=300,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode:
            message = result.stderr.decode(errors="replace").replace(
                password, "[redacted]"
            )
            raise RuntimeError(
                f"{Path(binary).name} failed ({result.returncode}) {message[-450:]}"
            )
    finally:
        config.unlink(missing_ok=True)


def manifest(owner):
    result = {}
    for name in sorted(DATABASE_NAMES):
        db = owner[name]
        for collection, options in describe(db).items():
            table = db[collection]
            digest = table_digest(table)
            if name == "finsight_app" and collection in TRANSIENT:
                require(
                    digest[0] == 0, "Disposable session state must be empty before dump"
                )
            indices = {item["name"]: dict(item) for item in table.list_indexes()}
            result[name + "." + collection] = (digest, options, indices)
    return result


def pack_artifacts(owner, source, path):
    hashes = {}
    references = dict.fromkeys(STATIC)
    for version in owner.finsight_app.versions.find():
        references["raw/" + version["sha256"] + version["ext"]] = version["sha256"]
        if version.get("issue_file"):
            references["raw/" + version["issue_file"] + ".csv"] = None
    with ZipFile(path, "x") as archive:
        for name, expected in references.items():
            base = ROOT if name in STATIC else source
            src = base / safe_artifact(name)
            require(
                not src.is_symlink() and src.resolve().is_relative_to(base.resolve()),
                "Invalid file",
            )
            data = src.read_bytes()
            digest = sha256(data).hexdigest()
            require(
                expected is None or expected == digest, "Raw upload checksum mismatch"
            )
            archive.writestr(name, data)
            hashes[name] = digest
    return hashes


def restore_artifacts(path, hashes, destination):
    with ZipFile(path) as archive:
        require(
            sorted(hashes) == sorted(archive.namelist()), "Artifact inventory changed"
        )
        for name, digest in hashes.items():
            out = destination / safe_artifact(name)
            out.parent.mkdir(exist_ok=True, parents=True)
            with out.open("xb") as stream:
                stream.write(archive.read(name))
            require(
                sha256(out.read_bytes()).hexdigest() == digest,
                "Restored artifact checksum mismatch",
            )


def verify_login(client, state, user_file):
    from fastapi.testclient import TestClient
    from backend.app.main import app

    app.state.mongo = client
    app.state.storage = state / "raw"
    try:
        email = "analyst@demo.invalid"
        password = json.loads(user_file.read_bytes())[email]
        with TestClient(app, base_url="http://localhost") as web:
            api = "/api/v1"
            response = web.post(
                api + "/auth/login", json={"email": email, "password": password}
            )
            response.raise_for_status()
            web.headers["x-csrf-token"] = response.json()["data"]["csrf"]
            overview = (
                web.get(api + "/analytics/overview").raise_for_status().json()["data"]
            )
            require(overview["loans"] == 1200, "Loan count changed after restart")
            require(
                web.post(
                    api + "/assistant/ask", json={"question": "Active loans"}
                ).status_code
                == 200,
                "Local answer unavailable",
            )
            web.post(api + "/auth/logout").raise_for_status()
            return overview["loans"]
    finally:
        del app.state.mongo
        del app.state.storage


def drill():
    from backend.app.intake import ingest, work_once
    from scripts.seed_demo import seed

    bins = tools()
    with tempfile.TemporaryDirectory(prefix="finsight-native-") as tmp:
        root = Path(tmp)
        source, target = root / "source", root / "target"
        dump = root / "dump"
        pack = root / "artifacts.zip"
        with replica(source, 0) as (owner, runtime):
            counts = seed(owner, source)
            raw = source / "raw"
            job = ingest(
                runtime,
                raw,
                "analyst@demo.invalid",
                "sample.csv",
                (ROOT / "frontend/public/sample.csv").read_bytes(),
            )
            require(work_once(runtime, raw), "Import worker did not finish")
            anchor = owner.finsight_app.datasets.find_one({"_id": "portfolio"})[
                "active"
            ]
            port = owner.address[1]
        with replica(source, port) as (owner, runtime):
            require(seed(owner, source) == counts, "Seed changed after process restart")
            require(
                owner.finsight_app.jobs.find_one({"_id": job["job"]})["status"]
                == "done",
                "Job lost across restart",
            )
            original = manifest(owner)
            started = time.monotonic()
            for name in sorted(DATABASE_NAMES):
                native(
                    bins["mongodump"],
                    owner,
                    source,
                    "--db=" + name,
                    "--out=" + str(dump),
                )
            hashes = pack_artifacts(owner, source, pack)
            elapsed = time.monotonic() - started
            require(original == manifest(owner), "Source changed during offline dump")
        started = time.monotonic()
        with replica(target, 0) as (owner, runtime):
            require(not manifest(owner), "Expected new empty restore target")
            native(
                bins["mongorestore"],
                owner,
                target,
                "--stopOnError",
                *["--nsInclude=" + name + ".*" for name in sorted(DATABASE_NAMES)],
                str(dump),
            )
            restore_artifacts(pack, hashes, target)
            actual = manifest(owner)
            require(set(actual) == set(original), "Restored namespaces differ")
            for name, expected in original.items():
                for i, label in enumerate(("BSON content", "options", "indexes")):
                    require(expected[i] == actual[name][i], f"{name} {label} mismatch")
            require(
                runtime.finsight_app.datasets.find_one({"_id": "portfolio"})["active"]
                == anchor,
                "Snapshot changed",
            )
            restored_port = owner.address[1]
            restore_seconds = time.monotonic() - started
        with replica(target, restored_port) as (owner, runtime):
            loans = verify_login(runtime, target, source / "demo-logins.json")
        return dict(
            collections=len(original),
            documents=sum(x[0][0] for x in original.values()),
            secondary_indexes=sum(len(x[2]) - 1 for x in original.values()),
            artifacts=len(hashes),
            loans=loans,
            backup_seconds=round(elapsed, 2),
            restore_seconds=round(restore_seconds, 2),
            source_restart=True,
            restored_restart=True,
            local_assistant=True,
        )


if __name__ == "__main__":
    from scripts.offline import enable

    enable()
    print(json.dumps(drill(), indent=2))
