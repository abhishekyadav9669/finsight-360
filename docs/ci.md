# Verification on GitHub

Keep the contents of the finsight-360 directory at the repository root, including .github/workflows/verify.yml. Enable Actions on the repository. Pushes, pull requests and manual runs start verification. No production credentials, AI provider key or live demo database are required.

| Job | What it checks |
| --- | --- |
| Application | Installs Python and npm dependencies, checks Python, builds React, runs pytest with loopback-only Python sockets, checks a native MongoDB dump and restore, then runs 13 Playwright journeys against a temporary MongoDB replica. |
| Stack | Builds a separate Compose project, seeds it once, logs in through the frontend proxy and downloads a worker-generated PDF. Recreates containers and compares the portfolio version and PDF hash. |
| Security | Inspects a tracked source archive for private paths and selected secret patterns. Runs pip-audit and npm audit with a high severity threshold for npm. |
| Package | Requires all three checks to pass. Uploads FinSight_360.zip and its SHA-256 checksum as a workflow artifact for seven days. |

The workflow has read-only repository permissions. It does not deploy or create a public release. The runner needs internet access for dependency installation, browser and image downloads, and vulnerability data. A failed scan or unavailable registry blocks the package job. Review any findings before sharing the build.

## Windows dependency and log checks

From the project environment, run `python -m pip check` and compare installed versions with backend/constraints-windows-py312.txt. Use an independent environment with pip-audit installed and run `python -m pip_audit --strict --no-deps --disable-pip -r backend/constraints-windows-py312.txt` to scan all Windows pins. Run `npm audit --package-lock-only` from frontend. These commands use public registries. Linux CI resolves the requirements for its platform separately.

After exercising the local demo, run `python -m scripts.check_logs`. It looks for known local credential values and selected secret patterns in local logs. It requires application request and worker records to use the expected fields, route templates or worker event names, request ID format, timestamp, status and duration. The check reads files under artifacts/local and prints counts only. It cannot identify every possible sensitive value in arbitrary text or other log locations.

## Reproduce locally

1. Follow the [setup instructions](../README.md) and build the frontend. Use Python 3.12 with the project dependencies. Make mongod available on PATH or set MONGOD_BIN to the executable.
2. Run `python -I scripts/check_offline.py`. Let it finish before the browser run. The SQL worker has 15 seconds to start and a separate five-second query limit.
3. With Chrome installed, run `python -m scripts.admin_browser_check`. To use the Playwright Chromium installation, set FIN_BROWSER to chromium. This test creates disposable accounts and never needs the credentials for an existing local demo.
4. Install MongoDB Database Tools on PATH and run `python -m scripts.native_drill`. See [recovery checks](backup-restore.md) for the scope.
5. On a Docker Compose host, run `python -m scripts.compose_check` from the project root. It uses a random project name and loopback port. The script stops test containers with Compose down and retains that project's named volumes. On hosted runners the temporary VM is discarded after the job. For a personal demo use [the normal Compose guide](compose.md).

The native test checks login and PDF retrieval twice on a single server. Only the Docker job tests container recreation. A manually prepared Windows source ZIP is independent of the hosted workflow. Check the Actions results for the exact commit before claiming a successful CI run.
