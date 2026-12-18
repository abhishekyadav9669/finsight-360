# Local backup and restore

This development build provides an encrypted BSON snapshot for the local single-node MongoDB demo. The encrypted backup commands below work on the existing demo. The native recovery test uses only disposable data.

## Test native recovery

Install MongoDB Server and MongoDB Database Tools with mongod, mongodump and mongorestore available on PATH. On Windows the two tools can also be placed under artifacts/tools-100.20.1. From a configured project environment run the following command.

```powershell
python -m scripts.native_drill
```

The script seeds an isolated authenticated replica, processes a CSV with issues, restarts the source, and verifies the saved job and unchanged seed. It keeps application writers stopped throughout the per-database dumps. It restores only the project databases into a new authenticated replica. It compares ordered BSON digests, collection options, index definitions, the active portfolio and SHA-256 hashes for the restored files. After a second restart it signs in as an analyst, reads the portfolio, asks a local question and signs out.

On 17 December 2026, Database Tools 100.20.1 verified 35 collections, 100,352 documents, 36 secondary indexes, 10 files and 1,200 loans. The dump and artifact pack took 1.41 seconds. Target startup, restore and comparisons took 5.83 seconds. This excludes the final restart and API checks. A clean clone repeated the drill with the updated driver and confirmed identical counts. The second run took 4.19 seconds for capture and 8.95 seconds for target startup, restoration and comparison. The temporary dump is compressed and unencrypted. Use the encrypted snapshot commands for real demo data. The test deletes its disposable directories on exit.

## Automatic local maintenance

From the installed Windows demo directory, run:

```powershell
.\scripts\install_maintenance.ps1
```

The task checks the local readiness endpoint every five minutes while the Windows account is signed in. On the first ready check each day in India time, it creates an encrypted archive under `artifacts/backups/verified-daily`. It restores into a disposable replica and checks the saved data and artifact hashes before publishing the daily file. Repeated checks reuse that day's archive. The task skips an unready application.

The latest check is recorded in `artifacts/local/maintenance/latest.json`. The rotating `events.jsonl` records availability changes, verified backups and backup failures. Review the history after a service interruption. The command exits with a failure status if a one-off check sees an unready application or a failed backup. It does not send external alerts.

If Task Scheduler is unavailable, the same check can run every five minutes in its own terminal with `.\.venv\Scripts\python.exe -m scripts.local_maintenance --watch`. The loop can detect when the app stops while the terminal remains active. Stop the loop with Ctrl+C. Omit `--watch` for a single check.

## Retention for a private demo

After a successful restore check, maintenance keeps the latest seven daily backups and up to four weekly copies from older dates. Pruning is limited to the dated files in the scheduled-backup directory. Manually created backups have their own location. An unsuccessful restore leaves the previous daily files in place. Keep a verified copy on a separate device and store the recovery key separately. If a deletion request affects an older snapshot, track the request and reapply it before any recovered instance resumes service.

## Take a snapshot

Use the project's installed Python environment. Install the updated backend requirements including cryptography first. Start the existing local app and wait for it to become ready. Avoid schema migrations, artifact changes and new collection creation during capture. From another terminal in the repository run the following commands.

```powershell
. .\scripts\local_only.ps1
.\.venv\Scripts\python.exe -m scripts.recovery backup
```

The command prints counts and the assigned filename. Save that filename. The private archive goes under artifacts/backups. The default recovery key is artifacts/local/recovery.key. Keep a protected copy of that key separately from the snapshot. Losing the key makes recovery impossible. Never upload the snapshot, recovery key, database folder or credentials to Git. A local disk copy alone cannot recover from a lost PC. This command does not configure off-device transfers or scheduled runs.

The snapshot reads the FinSight application databases in one MongoDB snapshot session. It preserves BSON types, indexes, validators, report files in the database, referenced raw files and issue lists, bundled model artifacts, manifests and the complaint fixture. It excludes active sessions, temporary rate-limit state, MongoDB internal accounts, demo login files and the original server key. Application account hashes are sensitive. The encrypted manifest records SHA-256 for collection streams ordered by ID and individual artifact bytes. Framed AES-GCM authenticates payloads and the manifest. Use only trusted snapshots and keys.

## Run a disposable restore drill

Replace the example filename with the name printed at backup time. On another machine supply the matching key using --key-file with a local path.

```powershell
.\.venv\Scripts\python.exe -m scripts.recovery verify .\artifacts\backups\EXAMPLE.fsb
```

The verifier creates a new authenticated local replica on an available port, imports the contents, rereads and compares counts and hashes, checks indexes and calculates the restored loan count with the runtime role. The temporary replica is removed when the check exits. A failed check must be investigated before relying on the archive.

## Retain an isolated copy

```powershell
.\.venv\Scripts\python.exe -m scripts.recovery restore .\artifacts\backups\EXAMPLE.fsb
```

This writes a new private directory under artifacts and shuts down its separate replica after verification. Keep the entire restored directory together, including its new credentials and restore-port.txt. Restrict access to the recovered database and raw files. No action overwrites the running app or switches its data source. Production cutover, credential rotation and reactivating workers require a separate review. Never use a partially restored folder.

## First drill on 16 December 2026

The local demo produced a 26,821,046-byte encrypted archive in 0.70 seconds. In a fresh disposable replica 36 collections, 100,562 documents, 36 secondary indexes, 10 files and 1,200 loans passed verification. The restore and checks took 7.25 seconds. The snapshot was 16.17 seconds old at verification. These are measured local drill timings. A daily backup schedule, off-device retention, the 24-hour recovery point objective and the two-hour service recovery objective have yet to be demonstrated.
