"""Check a fresh Compose stack and verify a private PDF survives recreation."""

import hashlib
import json
import os
import secrets
import socket
import subprocess
import time

import httpx


def ensure(condition, message):
    if not condition:
        raise RuntimeError(message)


def check_stack(base_url, logins, previous=None):
    # Only used on the throwaway demo seeded by the test harness.
    with httpx.Client(base_url=base_url, trust_env=False, timeout=60) as web:
        web.get("/").raise_for_status()
        web.get("/api/v1/health/ready").raise_for_status()
        email = (
            "analyst@gmail.com"
            if "analyst@gmail.com" in logins
            else "analyst@demo.invalid"
        )
        auth = (
            web.post(
                "/api/v1/auth/login", json={"email": email, "password": logins[email]}
            )
            .raise_for_status()
            .json()["data"]
        )
        web.headers["x-csrf-token"] = auth["csrf"]
        try:
            overview = (
                web.get("/api/v1/analytics/overview").raise_for_status().json()["data"]
            )
            ensure(overview["loans"] == 1200, "Unexpected loan count")
            catalog = (
                web.get("/api/v1/reports/catalog")
                .raise_for_status()
                .json()["data"]["types"]
            )
            version = next(r["version"] for r in catalog if r["type"] == "executive")
            if previous is None:
                spec = dict(
                    type="executive",
                    version=version,
                    format="pdf",
                    request_id=secrets.token_hex(16),
                    filters={"start": "2025-12-02", "end": "2026-12-01"},
                )
                key = (
                    web.post("/api/v1/reports", json=spec)
                    .raise_for_status()
                    .json()["data"]["job_id"]
                )
            else:
                key = previous["key"]
                ensure(
                    version == previous["version"], "Snapshot changed across restart"
                )
            for _ in range(60):
                response = web.get(f"/api/v1/reports/{key}/download")
                if response.status_code != 409:
                    break
                time.sleep(1)
            raw = response.raise_for_status().content
            ensure(raw.startswith(b"%PDF") and b"%%EOF" in raw[-128:], "Invalid PDF")
            digest = hashlib.sha256(raw).hexdigest()
            if previous is not None:
                ensure(digest == previous["hash"], "Changed PDF after restart")
            return dict(key=key, version=version, hash=digest)
        finally:
            web.post("/api/v1/auth/logout").raise_for_status()


def main():
    project = "fincheck-" + secrets.token_hex(6)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    env = dict(os.environ, FINSIGHT_PORT=str(port))
    base_url = f"http://127.0.0.1:{port}"

    def compose(*args, private=False):
        return subprocess.run(
            ["docker", "compose", "-p", project, *args],
            check=True,
            env=env,
            stdout=subprocess.PIPE if private else None,
            timeout=900,
        ).stdout

    print("Isolated test project", project, flush=True)
    compose("config", "--quiet")
    try:
        compose("up", "--build", "-d", "--wait", "--wait-timeout", "240")
        compose("run", "--rm", "--no-deps", "-T", "seed")
        # Keep credentials in this process. No file, command argument or job output.
        credentials = compose(
            "run",
            "--rm",
            "--no-deps",
            "-T",
            "seed",
            "python",
            "-m",
            "scripts.container_runtime",
            "credentials",
            private=True,
        )
        logins = json.loads(credentials)
        receipt = check_stack(base_url, logins)
        compose("down")
        compose("up", "-d", "--wait", "--wait-timeout", "240")
        check_stack(base_url, logins, receipt)
        print("Login, seed, worker, PDF and persistent restart verified.")
    finally:
        compose("down")


if __name__ == "__main__":
    main()
