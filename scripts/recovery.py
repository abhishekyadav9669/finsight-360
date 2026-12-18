"""Local encrypted BSON snapshots and isolated restore drills. No in-place restores."""

import argparse
import hashlib
import json
import os
import re
import secrets
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED

from bson import BSON, decode_iter
from bson.raw_bson import DEFAULT_RAW_BSON_OPTIONS
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pymongo import IndexModel
from scripts.local_db import DATABASES, ROOT, STATE, connect, replica

BASE = ROOT / "artifacts" / "backups"
KEY = STATE / "recovery.key"
DATABASE_NAMES = {"finsight_" + name for name in DATABASES}
TRANSIENT = {"sessions", "assistant_limits", "login_attempts"}
STATIC = (
    "models/bank/card.json",
    "models/bank/model.json.gz",
    "models/credit/card.json",
    "models/credit/weights.json.gz",
    "data/manifests/demo.json",
    "data/manifests/UCI-BM.json",
    "data/manifests/UCI-CC.json",
    "data/fixtures/complaints.csv",
)
CHUNK = 2**20
MAX_FRAME = 17 * CHUNK


def safe_artifact(name):
    if name not in STATIC and not re.fullmatch(
        r"raw/(?:[a-f0-9]{64}\.(?:csv|xlsx|json)|[a-f0-9]{32}\.csv)", name
    ):
        raise ValueError("Unexpected artifact name")
    return name


def check(condition):
    if not condition:
        raise ValueError("Snapshot verification failed")


def key_file(path, create=False):
    if create and not path.exists():
        with path.open("xb") as f:
            path.chmod(0o600)
            f.write(AESGCM.generate_key(bit_length=256))
    key = path.read_bytes()
    check(len(key) == 32)
    return key


class Frames:
    """Each frame is bound to the snapshot ID and its ordinal. Manifest is encrypted too."""

    def __init__(self, archive, key):
        self.archive = archive
        self.cipher = AESGCM(key)
        if archive.mode == "x":
            self.token = secrets.token_bytes(16)
            archive.writestr("v1", self.token)
        else:
            header = archive.getinfo("v1")
            check(header.file_size == 16)
            self.token = archive.read(header)
        self.cursor = 0

    def write(self, data, label=None):
        if label is None:
            label = str(self.cursor)
            self.cursor += 1
        check(len(data) <= MAX_FRAME)
        nonce = secrets.token_bytes(12)
        self.archive.writestr(
            label, nonce + self.cipher.encrypt(nonce, data, self.token + label.encode())
        )

    def read(self, label=None):
        if label is None:
            label = str(self.cursor)
            self.cursor += 1
        info = self.archive.getinfo(label)
        check(
            info.compress_type == ZIP_STORED and 28 <= info.file_size <= MAX_FRAME + 28
        )
        body = self.archive.read(info)
        return self.cipher.decrypt(body[:12], body[12:], self.token + label.encode())


def describe(db):
    return {
        row["name"]: row["options"]
        for row in db.list_collections()
        if row["type"] == "collection" and not row["name"].startswith("system.")
    }


def documents(collection, session=None):
    raw = collection.with_options(codec_options=DEFAULT_RAW_BSON_OPTIONS)
    with raw.find({}, session=session).sort("_id", 1).batch_size(1000) as cursor:
        for doc in cursor:
            yield doc.raw


def dump_table(frames, table, session, skip):
    digest = hashlib.sha256()
    size = count = 0
    start = frames.cursor
    buf = bytearray()
    if not skip:
        for doc in documents(table, session):
            if buf and len(buf) + len(doc) > CHUNK:
                frames.write(bytes(buf))
                buf.clear()
            buf.extend(doc)
            digest.update(doc)
            size += len(doc)
            count += 1
    if buf:
        frames.write(bytes(buf))
    return dict(
        count=count, size=size, sha256=digest.hexdigest(), parts=frames.cursor - start
    )


def dump_file(frames, name, path, expected):
    digest = hashlib.sha256()
    size = 0
    start = frames.cursor
    check(not path.is_symlink() and path.is_file())
    with path.open("rb") as f:
        while chunk := f.read(CHUNK):
            frames.write(chunk)
            digest.update(chunk)
            size += len(chunk)
    if expected:
        check(digest.hexdigest() == expected)
    return dict(
        name=name, size=size, sha256=digest.hexdigest(), parts=frames.cursor - start
    )


def backup(client, folder, path, key):
    """Read one MongoDB snapshot. Run without schema migrations or artifact replacements."""
    tables = []
    references = {name: None for name in STATIC}
    created = datetime.now(timezone.utc).isoformat()
    schema = {db: describe(client[db]) for db in sorted(DATABASE_NAMES)}
    check("datasets" in schema["finsight_app"])
    # Stage on the destination filesystem and publish without replacing an existing file.
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "staged"
        with (
            ZipFile(staged, "x") as archive,
            client.start_session(snapshot=True) as session,
        ):
            frames = Frames(archive, key)
            portfolio = client.finsight_app.datasets.find_one(
                {"_id": "portfolio"}, session=session
            )
            check(portfolio is not None)
            for version in client.finsight_app.versions.find({}, session=session):
                references[
                    safe_artifact("raw/" + version["sha256"] + version["ext"])
                ] = version["sha256"]
                if version.get("issue_file"):
                    references[
                        safe_artifact("raw/" + version["issue_file"] + ".csv")
                    ] = None
            for db, names in schema.items():
                for name, options in sorted(names.items()):
                    table = client[db][name]
                    indexes = [
                        dict(i) for i in table.list_indexes() if i["name"] != "_id_"
                    ]
                    skip = db == "finsight_app" and name in TRANSIENT
                    data = dump_table(frames, table, session, skip)
                    tables.append(
                        dict(db=db, name=name, options=options, indexes=indexes, **data)
                    )
            files = []
            for name, expected in sorted(references.items()):
                root = ROOT if name in STATIC else folder
                source = root / name
                check(source.resolve().is_relative_to(root.resolve()))
                files.append(dump_file(frames, name, source, expected))
            check(schema == {db: describe(client[db]) for db in sorted(DATABASE_NAMES)})
            manifest = dict(
                created=created,
                version=portfolio["active"],
                tables=tables,
                files=files,
                parts=frames.cursor,
            )
            frames.write(BSON.encode(manifest), "manifest")
        if os.name == "nt":
            staged.rename(path)  # Windows refuses an existing destination.
        else:
            os.link(staged, path)
    return manifest


def table_digest(table):
    h = hashlib.sha256()
    count = size = 0
    for doc in documents(table):
        count += 1
        size += len(doc)
        h.update(doc)
    return count, size, h.hexdigest()


def unpack(path, key, owner, folder):
    """Only called with a new isolated replica. Fail closed on data or metadata mismatch."""
    check(all(not describe(owner[db]) for db in DATABASE_NAMES))
    with ZipFile(path) as archive:
        frames = Frames(archive, key)
        manifest = BSON(frames.read("manifest")).decode()
        check(len(archive.infolist()) == manifest["parts"] + 2)
        check(len(set(archive.namelist())) == len(archive.infolist()))
        for item in manifest["tables"]:
            db, name = item["db"], item["name"]
            check(db in DATABASE_NAMES and re.fullmatch(r"[a-z][a-z_0-9]*", name))
            table = owner[db].create_collection(name, **item["options"])
            for _ in range(item["parts"]):
                docs = decode_iter(
                    frames.read(), codec_options=DEFAULT_RAW_BSON_OPTIONS
                )
                table.insert_many(list(docs))
            check(table_digest(table) == (item["count"], item["size"], item["sha256"]))
        for item in manifest["files"]:
            dest = folder / safe_artifact(item["name"])
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as out:
                for _ in range(item["parts"]):
                    out.write(frames.read())
            check(dest.stat().st_size == item["size"])
            with dest.open("rb") as f:
                check(hashlib.file_digest(f, "sha256").hexdigest() == item["sha256"])
        check(frames.cursor == manifest["parts"])
        # Enable TTL cleanup only after checking all contents against the point-in-time image.
        for item in manifest["tables"]:
            table = owner[item["db"]][item["name"]]
            for spec in item["indexes"]:
                opts = {k: v for k, v in spec.items() if k not in {"v", "key", "ns"}}
                table.create_indexes([IndexModel(list(spec["key"].items()), **opts)])
            restored = {i["name"]: dict(i) for i in table.list_indexes()}
            check(all(restored.get(i["name"]) == i for i in item["indexes"]))
        return manifest


def summary(manifest):
    return dict(
        collections=len(manifest["tables"]),
        documents=sum(t["count"] for t in manifest["tables"]),
        artifacts=len(manifest["files"]),
        indexes=sum(len(t["indexes"]) for t in manifest["tables"]),
    )


def restore(path, key, folder):
    from backend.app.workspace import overview_totals

    # Require a previously nonexistent directory. No argument can target a running database.
    started = time.monotonic()
    folder.mkdir(mode=0o700, exist_ok=False)
    with replica(folder, 0) as (owner, runtime):
        manifest = unpack(path, key, owner, folder)
        snapshot = runtime.finsight_app.datasets.find_one({"_id": "portfolio"})
        check(snapshot["active"] == manifest["version"])
        check(runtime.finsight_app.sessions.count_documents({}) == 0)
        overview_totals.cache_clear()
        totals = overview_totals(runtime, snapshot["active"], snapshot["as_of"])
        check(totals["loans"] == snapshot["counts"]["loans"])
        (folder / "restore-port.txt").write_text(str(owner.address[1]))
        elapsed = time.monotonic() - started
        age = (
            datetime.now(timezone.utc) - datetime.fromisoformat(manifest["created"])
        ).total_seconds()
        return dict(
            **summary(manifest),
            restore_seconds=round(elapsed, 2),
            snapshot_age_seconds=round(age, 2),
            loans=totals["loans"],
            verified=True,
        )


def main():
    from scripts.offline import enable

    enable()
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["backup", "verify", "restore"])
    parser.add_argument("snapshot", nargs="?", type=Path)
    parser.add_argument("--key-file", type=Path, default=KEY)
    args = parser.parse_args()
    if args.action == "backup":
        if args.snapshot:
            parser.error("Backup names are assigned automatically.")
        BASE.mkdir(parents=True, exist_ok=True)
        path = BASE / (
            datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-")
            + secrets.token_hex(4)
            + ".fsb"
        )
        credentials = json.loads((STATE / "private.json").read_text())
        key = key_file(args.key_file, True)
        t = time.monotonic()
        with connect(27957, "owner", credentials["owner"]) as source:
            manifest = backup(source, STATE, path, key)
        print(
            json.dumps(
                dict(
                    **summary(manifest),
                    file=path.name,
                    backup_seconds=round(time.monotonic() - t, 2),
                )
            )
        )
    else:
        if not args.snapshot:
            parser.error("Specify an encrypted .fsb snapshot.")
        key = key_file(args.key_file)
        if args.action == "verify":
            with tempfile.TemporaryDirectory(prefix="fin-restore-") as tmp:
                result = restore(args.snapshot, key, Path(tmp) / "isolated")
        else:
            folder = ROOT / "artifacts" / ("restore-" + secrets.token_hex(8))
            result = restore(args.snapshot, key, folder)
            result["isolated_directory"] = folder.name
        print(json.dumps(result))


if __name__ == "__main__":
    main()
