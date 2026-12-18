"""Offline checks for the tracked FinSight source archive. Never print matched values."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
from zipfile import ZipFile

from scripts.local_db import STATE

PREFIX = "finsight-360/"
REQUIRED = {
    "README.md",
    ".github/workflows/verify.yml",
    "compose.yaml",
    "Dockerfile",
    ".dockerignore",
    "deploy/nginx.conf",
    "docs/ci.md",
    "scripts/query_worker.py",
    "scripts/container_runtime.py",
    "scripts/compose_check.py",
    "frontend/tests/import.spec.ts",
    "backend/app/cohorts.py",
    "frontend/src/Cohorts.tsx",
    "frontend/tests/cohorts.spec.ts",
    "frontend/tests/usability.spec.ts",
    "scripts/verify_training.py",
    "Start-Offline.cmd",
    "Start-FinSight.cmd",
    "frontend/package-lock.json",
    "backend/app/main.py",
    "backend/requirements.txt",
    "backend/constraints-windows-py312.txt",
    "scripts/recovery.py",
    "scripts/native_drill.py",
    "scripts/check_logs.py",
    "scripts/verify_excel.ps1",
    "scripts/verify_bi.py",
    "scripts/bi_contract.py",
    "powerbi/schema.json",
    "powerbi/FinSight.pq",
    "scripts/load_check.py",
    "docs/backup-restore.md",
    "models/credit/weights.json.gz",
    "models/bank/model.json.gz",
    "data/manifests/demo.json",
}
PRIVATE_DIRS = {
    ".git",
    "artifacts",
    "node_modules",
    "dist",
    ".venv",
    "__pycache__",
    "test-results",
    "raw",
    "processed",
    "synthetic",
    "backups",
}
PRIVATE_FILES = {"demo-logins.json", "private.json", "mongod.lock", "owner.ready"}
PRIVATE_EXT = {
    ".duckdb",
    ".wt",
    ".lockb",
    ".db",
    ".log",
    ".pem",
    ".key",
    ".fsb",
    ".bson",
    ".sqlite",
    ".pyc",
    ".zip",
    ".pfx",
}
SENSITIVE = re.compile(
    rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----|"
    rb"mongodb(?:\+srv)?://[^\s/:]+:[^\s@]+@|"
    rb"(?:ghp_|github_pat_)[A-Za-z0-9_]{30,}|AIza[A-Za-z0-9_-]{35}|"
    rb"\$argon2id\$v=\d+\$m=\d+,t=\d+,p=\d+\$[a-zA-Z0-9+/]+\$[a-zA-Z0-9+/]+"
)


def local_values(folder):
    for name in ("private.json", "demo-logins.json"):
        path = folder / name
        if path.exists():
            for value in json.loads(path.read_text()).values():
                if isinstance(value, str) and len(value) >= 8:
                    yield value.encode()
    for name in ("cluster.key", "recovery.key"):
        path = folder / name
        if path.exists() and path.stat().st_size:
            yield path.read_bytes()


def inspect_entry(name, data, secrets):
    path = PurePosixPath(name)
    parts = set(part.casefold() for part in path.parts)
    base = path.name.casefold()
    if (
        path.is_absolute()
        or ".." in parts
        or "\\" in name
        or ":" in name
        or parts & PRIVATE_DIRS
        or base in PRIVATE_FILES
        or path.suffix.casefold() in PRIVATE_EXT
        or (base.startswith(".env") and base != ".env.example")
    ):
        raise ValueError("Unexpected private or unsafe path")
    if base.endswith(".gz"):
        data = gzip.decompress(data)
    if SENSITIVE.search(data) or any(value in data for value in secrets):
        raise ValueError("Potential secret found. Release blocked.")


def verify(archive, folder=STATE):
    secrets = tuple(local_values(folder))
    included = set()
    with ZipFile(archive) as source:
        for entry in source.infolist():
            if (
                not entry.filename.startswith(PREFIX)
                or (entry.external_attr >> 16) & 0o170000 == 0o120000
            ):
                raise ValueError("Unexpected path or symbolic link")
            name = entry.filename[len(PREFIX) :]
            if name in included:
                raise ValueError("Duplicate entry")
            if entry.is_dir():
                inspect_entry(name, b"", secrets)
                continue
            inspect_entry(name, source.read(entry), secrets)
            included.add(name)
    if REQUIRED - included:
        raise ValueError("Missing required project files")
    return dict(
        files=len(included),
        sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
        checked_local_values=bool(secrets),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    print(json.dumps(verify(parser.parse_args().archive)))
