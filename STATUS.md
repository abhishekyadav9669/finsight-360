# Local checkpoint 0.16 | 17 December 2026

G7 local hardening is in progress. Earlier gates have acceptance gaps. This checkpoint is for development and review.

## 18 December 2026 verification

- Loans now show application and funding breakdowns by month, product category, region, lender and application source. Downloads include denominators, filters and the snapshot. Borrowers can export the same aggregate segment counts they see on screen. Small manager groups remain subject to suppression.
- Desktop and phone navigation checks now cover all six roles. The Power BI guide includes borrower and lender, marketing and quality pages with the corresponding exports. The README includes a three-minute reviewer walkthrough.
- Native maintenance now makes one encrypted backup per India calendar date and verifies it in a disposable replica before retention. The restore reproduced 1,200 loans. The local monitor recorded an outage and the subsequent return to readiness. Task Scheduler was unavailable in this environment, so the native demonstration runs the five-minute monitor in a background session.
- Transaction review shows live row counts and the saved initial quality profile. The worker renews a lease at row checkpoints and stops when the lease is cancelled or replaced. Cancellation and retry passed on an isolated replica.
- Assistant accepts explicit date ranges through the date fields or ISO dates in a question. Disbursal growth uses the dashboard calculation, with a minimum borrower count in both periods.
- An isolated HTTP check exercised concurrent CSV uploads, cleaning, publication, role ownership and idempotent repeat publication. Two one-million-row files published successfully on native MongoDB. Use `python -m scripts.import_check --rows 2000` for a quick run. See [the test report](docs/test-report.md) for memory, timings and Docker verification status.

## Checkpoint 0.16 changes

- Chunked transaction imports, disk-backed checks, opt-in date and amount normalization, limited issue previews and batched publication. The one-million-row profiling run used a synthetic CSV. See README for upload limits.

- The local assistant supports a count of contracts issued, Hinglish period and category follow-ups, signed period differences and a reset control. It still uses a controlled vocabulary.

- Portfolio exports now include a category-by-region funding matrix on KPI Summary. The CSV verifier checks the 14 table schemas, 12 relationships, loan records, snapshot and filters against the workbook. The repository includes a Power Query definition and a native Excel PivotTable check. Power BI Desktop and Excel automation still need an interactive Windows check.

Local evidence covers 39 of 40 scenarios within their stated scope. T40 passed the local Docker checks and still needs a hosted workflow run. See [the test report](docs/test-report.md) for scope and limitations.

- T30 now includes the npm and Windows Python dependency review, credential checks on the source ZIP and local log checks. Use the updated Windows launcher once after upgrading.
- T32 now includes a native MongoDB dump, isolated restore, file checksums, restart, login and assistant checks. A clean local clone repeated the drill.
- Owners can delete generated files. Admin can choose a lifetime for future downloads. History and schedules remain. Report file retention is independent of backup retention.
- Expired import attempts cannot commit. Demo calculations validate funding currency and dates. Uploaded source labels render as text. Charts and portfolio data offer retry controls.
- The two UCI studies reproduced with the local data archives. Both temporary training runs matched the packaged model bytes and evaluation results.

- Borrower and lender views cover period funding, repeat history, income and debt bands, repayment comparisons, lender concentration, monthly cohorts and category details. See docs/cohorts.md.

- The analyst import journey now covers review, publication, exploration and private monthly CSV and Excel downloads. T34 passed in a disposable browser run.
- GitHub Actions definitions cover application tests, Compose recreation, dependency audits and source packaging. See docs/ci.md. A clean Windows installation was tested from a local Git bundle. The hosted run remains outstanding.

## Deployment work

A Compose configuration and image definitions are included. A disposable native MongoDB test exercised separate service accounts, migration replay, a second seed, readiness, login, data access restrictions, job generation and PDF download. The local Compose test verified the container build, access through the frontend proxy and report persistence after container recreation. Independent network isolation testing remains open.

## Available locally

- Encrypted BSON backups and verified restore into a new isolated replica. See docs/backup-restore.md for scope and recovery limits.
- Worker heartbeat, readiness, structured request logs, operations in the Evidence tab, versioned dashboard caches and a 20-user benchmark. See docs/performance.md.
- A source archive checker and Windows Python dependency constraints.

- Local metric questions, evidence and comparisons with role checks and an admin pause switch.
- Eight report types in PDF, Excel and CSV with private history, retries and daily, weekly or monthly schedules in India time.

- Advanced ML for analyst and admin. K-means groups, rolling monthly forecasts, anomaly review history, ZIP exports and UCI Bank Marketing research. See docs/advanced.md and docs/bank-study.md.

- Marketing engagement and ordered visitor funnel with first-touch attribution, incomplete follow-up and estimated acquisition costs. Complaint trends, safe terms, synthetic Q11, competitor evidence with revision history, and approval of saved marketing findings.

- Administration for six preset roles, account creation, access updates, session invalidation, password changes, job recovery, audit CSV, lineage summary and configurable session and upload limits.
- Manager category drill-down, prior-period collection evidence and snapshot-bound aggregate reports in both CSV and Excel. Independent checks cover all five formula references.

- Offline restart for an installed demo with a Python loopback socket policy. The original telemetry source is unconfirmed. Two offline starts and subsequent live checks succeeded here.
- Analyst and admin SQL workspace with 16 snapshot tables, 12 examples, per-user storage, limited previews and CSV. The separate worker uses DuckDB syntax tree validation. SQLGlot was unavailable. See docs/API.md for isolation limits.

- Authenticated native MongoDB replica, six demo roles, synthetic INR dashboard, loans, repayments, EMI scenarios and interactive EDA.
- CSV, JSON and XLSX transaction column mapping, worker recovery, issue exports and versioned publication. Manager date filters receive a minimum cohort check. The scheduled balance now includes unpaid future installments.
- UCI-CC offline training, four classifier comparisons and a restricted educational simulator. A reviewed admin action enables scoring. This installation has a reviewed model, and a fresh database starts with scoring disabled.
- Filtered seven-sheet Excel reports, Power BI source CSVs, DAX guide and nine fixed DuckDB queries. Results and remaining checks are in docs/test-report.md.

## Open work

G1 and G2 still need more dataset contracts, broader quarantine workflows, and mixed-workload performance tests. G3 still needs OS-enforced SQL worker isolation, SQLGlot parity review, native Excel recalculation and Power BI Desktop review. Q06 and Q07 use generated aggregate tables in the interactive workspace. Q11 uses the controlled synthetic complaint fixture. G4 through G7 need remaining workflow and privacy checks, persistent Windows task registration, and off-device recovery and monitoring. Docker and hosted CI passed on commit bfb7e7d. The Loans screen and its CSV and XLSX exports support contract tenure and annual interest rate. The Power BI Desktop report remains open. Record the final demo after all remaining work is verified.
