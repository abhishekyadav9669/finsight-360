# Local Docker Compose setup

This configuration uses Docker Compose with Linux containers. The local Docker Desktop check passed on 17 December 2026. The first build requires package registries and container image access.

## Start from the repository root

Choose an unused host port. The default is 3000. To run next to the Windows demo set `$env:FINSIGHT_PORT="3001"` in PowerShell or `export FINSIGHT_PORT=3001` in a POSIX shell first. Use the same setting throughout the session.

```sh
docker compose config --quiet
docker compose up --build -d --wait
docker compose run --rm --no-deps seed
docker compose ps
```

The explicit seed runs under the migration identity. Running it in the API container would require granting the web process permission to write the finance collections. The seed uses the demo profile and seed 57. Wait for it to finish before signing in. View generated accounts only in a private terminal.

```sh
docker compose run --rm --no-deps seed python -m scripts.container_runtime credentials
```

Visit http://127.0.0.1:3000/ or your selected port. The API path is /api/v1 on the same origin. Choose analyst@gmail.com and its generated password. Check 1,200 loans on the dashboard. Open Reports and generate an Executive overview PDF. Confirm that it becomes ready and downloads. Sign in as administrator to review the worker status on the Evidence tab. Bundled model artifacts are available offline. Credit simulation starts disabled on a fresh database until an administrator reviews activation.

## Isolation and restart

- The keys service initializes private named volumes only on the first run. The single-node MongoDB replica uses a key file. The database has no host port. The initial administrator is created through the database network namespace. Application containers receive separate service credentials.
- Migrations finish before the worker and API start. The API tests database availability, disk space and the worker heartbeat. The frontend is the only externally mapped service and is bound to loopback. The worker and API share uploads in the storage volume.
- Docker uses separate data and credentials from the native Windows demo. Ordinary shutdown preserves volumes. To check persistence, record a report ID, stop the stack, start it again without seeding and check the same report with its original account.

```sh
docker compose down
docker compose up -d --wait
docker compose ps
```

For troubleshooting use `docker compose logs --tail 60 db-init migrate api worker frontend` locally. Avoid sharing logs or credentials. To try an independent empty installation use a separate Compose project name with the -p option on every command and choose a different host port. Keep the original database and secret volumes together.

## Test evidence and limitations

The native integration test in backend/tests/test_compose.py ran the migration twice, confirmed identical snapshot IDs after seeding again, checked that API and worker could not insert finance records, and served a PDF generated through the worker. It also checked that a missing or expired heartbeat fails readiness. A separate local run of `python -m scripts.compose_check` verified the build, container startup, frontend proxy and retrieval of the same PDF after container recreation. The final `docker compose down` removes the temporary containers and networks and leaves the named volumes. See the [test report](test-report.md). No public deployment, TLS, high availability or off-machine disaster recovery is configured. The backup command in the Windows guide is for the native database only.
