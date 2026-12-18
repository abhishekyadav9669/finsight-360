# Loan analytics, role navigation and native maintenance | 18 December 2026

The current React build, 122 backend tests and 13 Chrome workflows passed. The browser suite covers all six roles at 1,440 and 360 pixels, both new CSV download links, and the earlier import, report, administration and navigation checks. An isolated source archive passed the private-file and selected credential checks. The native app was restarted and its readiness, login and portfolio smoke checks passed.

The loan breakdown reconciles allocations of submitted applications and issued principal by five dimensions with the portfolio API. Monthly results reconcile each month's submitted applications and disbursement amount independently. CSV and XLSX exports include the selected period and snapshot, refuse a stale snapshot, and apply the same access and suppression rules as the screen. Borrower segment CSV rows match the filtered manager screen and exclude raw identifiers.

The encrypted daily backup restored 1,200 loans after 7.11 seconds of verification. A repeat run on the same day reused that file. The five-minute monitor recorded an unreachable endpoint during a controlled app restart. A check after startup recorded readiness and the same verified archive. The retention tests use disposable files and preserve earlier backups after a failed restore. Windows denied Task Scheduler access, so the persistent Windows registration was not verified.

The saved portfolio BI bundle and workbook still reconcile 14 table schemas, 12 relationships, nine independent DuckDB queries and five Excel reference values. Total disbursed is INR 298,891,000.00 for the full example. Native Excel COM previously failed with access denied. Windows PowerShell blocked the verifier under its execution policy. Power BI Desktop and the updated Docker engine were unavailable.

# Import progress and assistant date range | 18 December 2026

The local backend suite passed 116 checks. The import regression checks cancellation at a row checkpoint, removal of the uncommitted issue file, a successful retry, and the final row count. The assistant regression compares the disbursal growth metric with the portfolio API, checks equal-length custom comparison periods, and verifies that dates outside the snapshot or metrics outside the user's role are refused. The React build and seven Chrome journeys passed, including the manager's custom date range and the analyst opening a saved quality profile before cleaning and publishing.

An isolated HTTP run with two concurrent 2,000-row CSVs published 4,000 transactions, verified each account's active dataset and repeated each publish without duplication. The pair completed the upload stage in 0.11 seconds, the worker profiled both in 0.16 seconds, and concurrent cleaning, publication and verification took 0.86 seconds. The peak Python working set was 287,023,104 bytes for the entire benchmark process. MongoDB 8.3.11 reported 318 MB resident after publication. These measurements include a seeded demo and are specific to the local host.

Two concurrent 1,000,000-row CSV uploads used 44,777,833 bytes each. Both uploads completed in 20.12 seconds. The worker profiled both files in 81.46 seconds. The concurrent review, publication and verification phase took 530.51 seconds. Individual publish requests took 401.57 and 403.16 seconds. Both active pointers and exact record counts matched. Each repeat publish returned the original result without duplicates. The Python process peaked at 287,399,936 bytes, and MongoDB reported 351 MB resident at the end. This run used native loopback HTTP and a disposable MongoDB replica. The Docker proxy now allows up to 900 seconds of response inactivity on this publish route. An updated Compose run and million-row JSON/XLSX measurements are pending.

# Transaction imports | 0.16 | 17 December 2026

The [backend results](checks-0.16.json) contain 114 unique passes. The main run passed 111 cases in 145.49 seconds and the later focused run passed three additional cases. Seven Chrome journeys passed, including an analyst selecting the new rules, previewing, publishing and exporting reviewed data. TypeScript and Vite built successfully.

A local streaming profile of a 44,777,833-byte synthetic CSV with 1,000,000 rows took 38.86 seconds. Every row converted its day-first date, grouped amount and source. The median amount was 1,200.50. This timing measures parsing, profiling and cleaning. A separate disposable MongoDB run exercised ingestion, worker, preview and bulk publication of 25,000 transactions, including an idempotent repeat, in 14.89 seconds. Its initial strict profile produced 50,000 issues and a 100-issue sample. The HTTP integration test confirmed raw byte preservation, valid normalization and quarantine of an impossible date and a malformed amount. Tests also cover JSON chunk boundaries and removal of incomplete or oversized uploads. The large-volume measurements used CSV. Memory peaks and concurrent large imports remain unmeasured.

# Assistant follow-ups | 0.15 | 17 December 2026

The [offline backend suite](checks-0.15.json) passed 110 tests with no errors or skips in 100.62 seconds. The Starlette test client deprecation warning remains. The TypeScript and Vite build passed with a Plotly bundle size warning.

The seven Chrome journeys passed after restoring the visible approval-rate shortcut. The manager journey exercised follow-ups, reset, category comparison, the mobile layout and report scheduling. The admin pause switch was also checked.

The local analyst smoke test counted 1,200 contracts in the full synthetic history. A follow-up for November 2026 returned 58 loans versus 69 for October. Vehicle loans accounted for 24 versus 31. The November comparison returned 20 education, 14 personal and 24 vehicle loans. The cutoff had 1,153 active loans. Tests reject unrecognized context, a stale snapshot, a request outside the current role and ambiguous multi-metric text.

This is a local, supported-metric assistant. See the [usage guide](assistant-reports.md). The hosted workflow, native Excel checks and Power BI Desktop review are outstanding. Earlier Docker evidence predates this revision.

# Portfolio export verification | 17 December 2026

The [offline test run](checks-bi.json) passed 109 cases with zero skips or errors in 90.30 seconds. The Starlette test client warning remains. The local application returned paired Excel and CSV reports for 1 December 2024 through 1 December 2026. All 14 table headers, 12 relationship keys, snapshot and filter fields, and 1,200 loan rows matched. Nine fixed DuckDB queries and five Excel reference checks passed. Funding was INR 298,891,000.00.

The filtered vehicle export and an empty day passed the same checks. Tests rejected a modified loan region and a different snapshot. The query definition was checked against the schema. The Excel matrix contains three category rows and four regions in the full example. Its formula structure was inspected, with native evaluation pending. Windows denied Excel COM automation (80070005). The revised PivotTable checker passed PowerShell parsing only. Power BI Desktop was unavailable, so importer execution and visual review remain open. The previous Docker and browser results below predate these report changes. Hosted GitHub Actions still requires a connected project repository.

# Checkpoint 0.14 | 17 December 2026

The [local checklist](requirements.md) now has evidence for 39 of 40 scenarios in the tested scope. T40 needs a successful hosted workflow including a container build, startup, worker, reverse proxy and volume persistence. Scenario counts do not measure feature completion or production readiness.

## Security and recovery

- **T30**. The initial npm audit flagged Vite 6.4.2. PyPI version records listed active advisories for pytest, python-multipart, PyMongo and Starlette. Updated Vite to 6.4.6, pytest to 9.2.0, python-multipart to 0.0.35, PyMongo to 4.20.3 and Starlette to 1.10.0 with FastAPI 0.168.1. The new lockfile audit returned zero findings across all severities. The 64 Windows application and test pins returned no active advisories in their PyPI version records. These findings describe the registries at scan time. Linux CI resolves a separate platform environment.
- **T30**. The archive checker screened private paths, selected credential patterns and local secret values. Four local logs passed credential screening. All 336 application request records passed schema and route checks. No worker events were present, so the regression test exercises a separate worker fixture. It also rejects raw paths, query strings, added user fields, nonstandard request IDs and a known secret. The owner and role integration tests check private report downloads. See [the verification guide](ci.md).
- **T32**. The [native recovery drill](backup-restore.md) with Database Tools 100.20.1 compared 35 collections, 100,352 documents, 36 secondary indexes and 10 files. The application verified a 1,200-loan portfolio and local assistant after restart. This test uses isolated credentials and a synthetic dataset. Off-device backups and service recovery objectives remain open.

## Setup and regression tests

- **T40, local checks**. A local Git bundle was cloned into a new directory. Python 3.12 installed the project into a separate empty environment from SHA-256-checked wheels. The clone resolved its requirements against that environment and pip check passed. The clean npm install and production build used the committed lockfile. Docker Compose 5.8.1 accepted the configuration with `config --quiet`. The subsequent Docker Desktop run passed locally.
- **T40, local Docker evidence**. On 17 December 2026 the user supplied the completed PowerShell output of `python -m scripts.compose_check` for `fincheck-0200c2eea3c3`. MongoDB, worker, API and frontend were healthy after recreation. The script verified analyst login, 1,200 loans, a worker-generated executive PDF and matching snapshot version and PDF SHA-256 after recreating the containers. The final cleanup removed the test containers and networks. This run exercises container recreation on one host. The hosted GitHub Actions workflow remains unverified.
- **Backend**. The clean clone passed all 107 tests in 160.20 seconds with no failures, errors or skips. See [case names and timings](checks-0.14.json). Starlette still warns that the httpx test client integration is deprecated.
- **Browser**. Seven Playwright journeys passed using Chrome and an isolated database in the development workspace. Checks covered admin access, advanced analysis, reports and schedules, marketing review, cohorts, import and responsive keyboard navigation.
- **Local demo**. The offline launcher served version 0.14.0. With the worker ready, the smoke test passed assets, login, logout and reconciliation against the local loan CSV. It reported 1,200 loans and INR 298,891,000 disbursed. Plotly still produces a bundle size warning.

Native Excel recalculation could not start with the current Windows COM permissions. Power BI Desktop was unavailable. The earlier workbook and BI data checks are recorded below.

# Checkpoint 0.13 | 17 December 2026

The [local acceptance checklist](requirements.md) has evidence for 37 of 40 scenarios. It records the scope of the tests below. This is not an estimate of production readiness. Run the commands from the source root with the project dependencies installed.

- `python -I scripts/check_offline.py` passed 106 tests with no skips or errors in 84.35 seconds. [Test names and timings](checks-0.13.json) are from the run that started at 07:47 IST. The Starlette test client emits a deprecation warning.
- `python -m scripts.admin_browser_check` passed all seven Chrome journeys in a disposable database. The TypeScript/Vite build and Python formatting and lint checks passed. Plotly still triggers a bundle size warning.
- `python -m scripts.verify_training` rebuilt both research studies in temporary storage using the local UCI files. Both reproduced their selected model file, splits, metrics and confidence intervals. No live model was replaced.
- The offline launcher served 0.13.0. The live smoke check verified assets, readiness, login, logout, 1,200 loans and INR 298,891,000 disbursed. Report retention was still 30 days. Deletion tests used disposable files only.

| Scenario | Evidence and scope |
| --- | --- |
| T03 | Six roles across nine route groups and anonymous access. A second analyst and other roles could not access the first analyst's private file. Schedule ownership, CSRF, idempotent deletion, expiry and settings changes were checked. |
| T09 | A filtered period and an empty period agreed across MongoDB, the DuckDB snapshot, Pandas, the dashboard and the BI CSV. Empty rates stayed null. Non-INR funding was rejected. |
| T10 | The 5,103-row fixture verifies deterministic sampling at 5,000, complete numeric rows, null and constant fields, both correlation methods and the top 20 categories. |
| T11 and T12 | Two valid loans counted as one borrower. The four-installment example produced INR 600 overdue, 30 DPD, one late payment and 80% collection. Failed, reversed and future payments were excluded and duplicate allocations rejected. |
| T15 and T16 | The ordered funnel produced 10, 8, 6, 4, 3, 2 and 1 visitors. A first-touch registration at exactly 30 days counted and one second later did not. Zero acquisitions give no CAC. |
| T20 | Controlled complaint terms, category totals, exports without raw phrases, source validation, future access date rejection and stale comparison flags. Only the controlled synthetic complaint dataset is in scope. |
| T21 and T22 | Credit uses group-disjoint partitions. Bank marketing uses chronological contact-day boundaries. Preprocessing fits training rows only. Scoring checks include feature restrictions, artifact integrity and bounded probabilities. The credit random forest and bank logistic regression each reproduced their saved SHA-256 digest. Missing client IDs in bank data limit cross-period person checks. |
| T28 and T29 | A published synthetic instruction-like source left the local assistant answer unchanged. The simulated metric provider failure returned 503 with no answer. Role boundaries, request tokens, invalid field types, path checks, the SQL allowlist, plain-text rendering of imported markup and CSV escaping were exercised. The assistant has no external provider. These are targeted regression checks. |
| T31 | Simulated worker loss and expired leases, stale result rejection, cancel, retry, publication rollback, report deduplication and stored-file deletion. The interrupted worker scenario uses an abandoned claim on a real disposable database. |
| T39 | All 11 analyst portfolio tabs opened at 1440 and 360 pixels by keyboard. Focus, chart labels, horizontal page width, loading, a simulated service interruption, retry, empty selection, reset and logout were checked. Other browser journeys cover role-specific workflows. This is a smoke test of the exercised controls. |

Still open are T30 (online dependency audit), T32 (native MongoDB Database Tools restore), and T40 (clean setup and hosted CI including Docker). Local archive screening, report ownership tests and the earlier BSON restore do not complete these items. Power BI Desktop and native Excel recalculation also remain unverified.

# Checkpoint 0.12 | 17 December 2026

- The workspace and an extracted source candidate each passed 96 backend tests with zero skips, errors or failures. The application code and assets are the same in both runs. The extracted copy generated its own synthetic data, used a disposable MongoDB replica and reused the installed Python environment. Both TypeScript/Vite builds produced matching asset names using the installed npm dependencies. See [individual test timings](checks-0.12.json).
- Six browser tests passed in Chrome against a disposable database. T14 selected vehicle loans, switched borrower dimensions, filtered lender Demo 0, checked HHI of 1, checked a rejected small manager cohort, reset the filter and checked screen widths at 360 pixels. Earlier runs used an imprecise selector for the category control. The final check uses its accessible combobox name.
- The restarted local server returned 835 issued loans, 559 distinct borrowers, 307 repeat borrowers and 10 lenders from 2025-12-02 through 2026-12-01. The funding total for this period was INR 209,650,000. The full synthetic portfolio has 1,200 loans. See [cohort definitions](cohorts.md).
- The Excel and Power BI data exports passed nine fixed DuckDB queries and five workbook reference checks for both the full range and vehicle loans from March through September 2026. Disbursed amounts were INR 298,891,000 and INR 40,021,000 respectively. Approval and collection numerators and denominators matched the KPI export. Power BI Desktop and native Excel recalculation remain unverified.
- The bundle size warning and Starlette test client deprecation warning remain. A clean dependency install, Docker execution, hosted CI, online dependency scans and native Database Tools restore still need separate verification.

## Local acceptance evidence

The [checklist](requirements.md) records 23 of 40 scenarios with local evidence. This counts acceptance scenarios, independent of feature coverage or production readiness. Previously open entries were checked against the new run.

| Scenarios | Evidence |
| --- | --- |
| T01, T02 | Fresh replica, six roles, repeated seed preserves the password hash and an account deactivation. Authentication tests cover invalid password, logout, expiry and deactivation. |
| T04 to T08 | Real uploads, duplicate detection, size and filename rejection, manifest issue counts, original bytes preserved, approval, forced publication rollback and repeat publication without duplicates. |
| T13, T14 | Zero and 12% EMI schedules, month-end dates and invalid inputs. Funded cohort fixture and authenticated checks cover distinct borrowers, HHI, shares and manager suppression. |
| T17 to T19 | Parser rejection suite, real worker timeout and successful queries. CSV escapes, workbook loading and the two independent export checks above. T19 covers data reconciliation only because Desktop is unavailable. |
| T23 | Inactive model, denied activation, authorized review and invalid feature responses. |

# Checkpoint 0.11 | 17 December 2026

- The final Windows offline run passed 93 backend tests with no failures, errors or skips. A Starlette test client deprecation warning remains. Earlier runs exposed a timeout while saving a valid query. A separate worker readiness handshake now limits startup to 15 seconds and keeps the five-second query deadline. The forced timeout, query execution, CSV and save tests passed on rerun.
- Five Playwright tests passed with a disposable MongoDB replica. These covered administration and job replay, advanced analytics, manager reports, research review and the analyst import journey. A Windows socket reset was logged on browser disconnect during the run.
- For T34 the browser submitted a 20-row file with one changed month and amount, confirmed 14 accepted and six quarantined rows, published and explored them, then downloaded both files. CSV totals were 1,300 for 13 January records and 321.45 for one February record. The screen had no horizontal overflow at 360 pixels. The separate API test opened an Excel workbook for the original sample and checked its count, amounts and version. It also verified denial of a foreign version, a replaced version and a manager request.
- Ruff checks and TypeScript/Vite build passed. The bundle size warning remains. A local restart served API 0.11.0 and the new reviewed export route. The analyst smoke test checked assets, readiness, login, logout, 1,200 synthetic loans and a disbursed total of INR 298,891,000 against the generated CSV.
- The native HTTP smoke test downloaded the same PDF twice and compared hashes. Docker container recreation, hosted Actions, online dependency audits and a clean machine installation are unverified. See [CI details](ci.md).

# Checkpoint 0.10 | 16 December 2026

- The saved pytest XML recorded all 92 backend tests passing, with zero failures, errors or skips. Coverage includes transaction rollback after a forced publication failure, login rate boundaries, role-specific caches, request-log redaction, worker readiness, encrypted frame integrity and archive screening.
- Chrome passed six local runs in 48.7 seconds and four disposable runs in 30.9 seconds. Advanced ML ran in both sets. One Windows connection reset was logged during the disposable browser run. The four tests and subsequent job replay still completed successfully.
- T35 covered model evidence, invalid inputs, a valid simulation and manager restrictions. T36 covered vehicle and region filtering, the manager CSV and all 11 KPI values checked against the API. T37 covered source and date filters, the visitor funnel, complaints and approval of a research finding. T38 exercised session invalidation, job retry, audit download and service status. T34 and the complete accessibility pass are still open.
- The restarted app passed the asset, readiness, login, portfolio and logout smoke test. The admin summary verified an online background worker, database and storage. The demo returned 1,200 loans, 1,153 active loans and INR 298,891,000 disbursed. Responses before and after the narrower database projection matched for default, vehicle and custom date filters.
- See [the dashboard load measurements](performance.md) for the two profile sizes and cold versus warm results. See [the recovery drill](backup-restore.md) for 36 collections and 10 artifacts. The local encrypted restore is separate from native MongoDB Database Tools verification.
- Seven selected backend checks passed in an extracted source candidate using the existing Python environment and a new disposable MongoDB replica. The first offline npm installation attempt lacked the cached Vite package. The extracted frontend was built with installed dependencies. The Vite bundle size warning and the Starlette/AnyIO deprecation warning remain.
- The source archive checker screens private paths and known secrets. Independent security and dependency audits, fresh dependency installation, CI, Docker, Power BI Desktop and public deployment remain unverified.

# Checkpoint 0.9 | 16 December 2026

- All 74 backend tests passed in 117.53 seconds with a Starlette/AnyIO deprecation warning. The nine data and traceability checks passed again after documentation updates.
- Six Chrome runs passed against the restarted local app in 52.1 seconds. Four passed with a disposable database in 40.9 seconds. Advanced ML ran in both environments. The disposable run included manager questions, report generation, download, monthly schedule creation, pause, edit, retirement and the admin disable switch. Mobile checks used browser emulation at 390 pixels.
- Full-history disbursal matched the INR 298,891,000 synthetic reference. November overdue matched the loan endpoint. Tests covered all suggested questions, empty data, invalid instructions, role restrictions, rate limiting and the disabled state. T28 remains open for independent adversarial review of uploaded data and outage behavior.
- All eight report types rendered in three formats. PDF text checks found the title and methodology in each sample. Visual inspection included customer, executive, credit, marketing and quality reports. The quality test also uses deliberately inconsistent records. T31 includes duplicate submission, expired leases, stale completion, cancellation, failure, retry, integrity and calendar checks. Forced OS process failure and a complete recovery exercise remain open.
- TypeScript and Vite built the frontend with the existing large Plotly chunk warning. Demo smoke checks verified static assets, 1,200 loans and 1,153 active loans after restart. No external provider, email delivery, Docker run or independent clean installation was tested here.

# Checkpoint 0.8 | 16 December 2026

- 69 backend tests passed in 66.95 seconds with one Starlette/AnyIO deprecation warning. Coverage includes temporal boundaries, constant and insufficient samples, forecast backtesting, controlled anomaly detection, artifact validation, roles, stale versions and audited review history.
- Six Chrome journeys passed on the local demo in 43.1 seconds. Three passed on an isolated database in 23.4 seconds. The advanced journey ran twice. Only the isolated run wrote a test review. The mobile checks used a 390-pixel browser viewport.
- The TypeScript and Vite build passed with the existing Plotly size warning. The bank notebook repeated training, matched the selected model hash and reproduced the four main metrics for each model. See docs/bank-study.md for the observed rate shift and limitations. No separate-PC installation or public deployment was tested.

# Checkpoint 0.7 | 16 December 2026

- Backend suite passed all 62 tests in 56.75 seconds with one Starlette/AnyIO deprecation warning. Used scripts/check_offline.py with plugin auto-discovery disabled and a process-local external proxy block. Earlier runs were stopped by automatic review over a Visual Studio telemetry connection. The source of that connection was not confirmed.
- Five Chrome scenarios on the running app passed in 33.3 seconds. Two other scenarios on a disposable replica passed in 17.7 seconds. Coverage includes mobile width 390, marketing filters and ZIP, complaint filtering, incompatible units, three-role review, finance, manager, risk, SQL and admin. Browser mobile emulation only.
- T15 fixture reached 10%, 75% and 66.67% as specified. T16 handles zero acquisitions. T17 ran all twelve interactive SQL examples including the Q11 total of 360. T20 and T37 include safe vocabulary, source and stale checks, historical research revisions and a snapshot restored after review.
- TypeScript and Vite build passed. The existing Plotly chunk still exceeds the size warning threshold. No standalone Windows installation on another computer, Docker deployment or Power BI Desktop validation in this increment.

# Checkpoint 0.6 | 16 December 2026

- Backend tests. 59 passed in 53.37 seconds. New coverage includes old session rejection, access changes, role restrictions, password replacement, safe validation responses, administrator retries across owners, duplicate retry handling, settings, filtered reporting and stale snapshot rejection. One Starlette/AnyIO deprecation warning remains.
- Browser tests. Four Chrome journeys passed in 29.0 seconds on the local server. A fifth passed in 9.9 seconds on a temporary replica. This admin journey created a test user, invalidated a live session, checked a denied sign-in, retried a failed import, modified test settings, exported audit evidence and verified auditor restrictions at mobile width. The worker subsequently processed the retried job successfully. The screenshot in README shows the intentional failure before retry.
- Live checks on the development instance returned six active demo accounts, zero failed jobs and an active credit model. The admin account could list users. The auditor received HTTP 403 on that operation and HTTP 200 on audit history.
- The reference values for SUMIFS, COUNTIFS, IFERROR, VLOOKUP and PMT matched independent calculations on the portfolio workbook. Launching native Excel automation failed with Windows E_ACCESSDENIED 0x80070005. This run does not establish native formula recalculation or Power BI Desktop compatibility. The Vite build passed with the existing chart bundle warning.
- Outstanding work includes marketing, fine-grained permissions, independent backup and restore testing, security review, production isolation and fresh-machine verification. Counts describe automated tests, not complete specification scenarios.

# Checkpoint 0.5 | 16 December 2026

- The offline launcher completed two starts. The live checks verified login, static assets, MongoDB totals, the active research simulator and a SQL SUM of INR 298,891,000.00. Source attribution for the original telemetry event remains unconfirmed.
- 56 backend tests passed in 67.95 seconds. They include loopback policy tests, statement restrictions, 11 examples, cross-account ownership denial, output limits, rejection of stale snapshots, timeout handling and CSV escaping. One AnyIO deprecation warning remains.
- Three Chrome journeys passed in 30.8 seconds. The SQL flow verified 69 monthly funding groups, save and remove, an invalid table error, 1,200 loans, CSV content and a 390 px screen. The finance and credit tests passed on the same server. The frontend build succeeded with a Plotly chunk-size warning.
- The offline Python policy is tested directly. No machine-wide packet capture or independent sandbox certification was performed. Native Windows setup on a new machine is unverified.

# Checkpoint 0.4 | 16 December 2026

- 43 pytest cases passed in 42.05 seconds in the final backend run. One Starlette/AnyIO deprecation warning remains. The number of tests does not equal the count of passed PDF scenarios.
- Two Chrome journeys passed in 14.5 seconds. They cover finance, EDA, simulation, model card download, invalid data, role-restricted menus and narrow screens. Vite reported a large lazy Plotly chunk.
- The original training command and the one-thread repeat produced identical model weights and JSON cards. An unconstrained numeric-thread run produced identical forest weights with tiny differences in logistic regression diagnostics. The data-only predictor matched scikit-learn across 4,501 holdout rows to within 1e-12.
- A separate replica test exercised activation, denied roles, missing active model, malformed features and the audit entry. A vehicle-filtered export matched the API across disbursal, approval, collection and overdue balances. The scheduled balance includes future dues.
- The full 2024-12-01 to 2026-12-01 workbook and CSV pack were checked with openpyxl and nine DuckDB queries. All eleven KPI values matched. Disbursal was INR 298,891,000. Two charts and formula cells were generated. Desktop Excel formula recalculation, Power BI visuals and arbitrary SQL execution have not been verified.

## Earlier checks

# Checkpoint 0.3 | 16 December 2026

Latest local run on Windows with native MongoDB 8.3.11 and Python 3.12.

- The backend suite passed 38 checks in 38.87 seconds. [Checks with timings](checks.json) include an isolated MongoDB replica set, import lease recovery, issue exports, portfolio reconciliation, cutoff handling, overdue bands, vintage censoring, EMI and XLSX validation. These checks overlap parts of the 40 acceptance scenarios.
- On the full simulated snapshot, MongoDB, DuckDB, Pandas and the dashboard agreed on the disbursed principal of INR 298,891,000.00. The default 365-day dashboard window covers a shorter period. The live smoke check verified 1,200 loans and 1,153 active accounts, loaded assets and session termination.
- Chrome passed one Playwright analyst journey. It signed in, loaded eleven cards, changed category, start date, region and lender, opened loan and repayment summaries, changed the correlation method, checked six exploratory plots, tried the default and zero-interest EMI cases, downloaded Excel, checked a 390 px layout, opened Imports and signed out. An initial chart overflow was fixed with a resize observer. Edge launch failed on this host.
- Live demo import of the bundled sample under admin reached review with 14 accepted and 6 quarantined. A repeat upload reused the same job. The sample was left unpublished. The executed analysis notebook was regenerated from the local synthetic snapshot.
- TypeScript, Vite and pip check passed. Vite flagged the size of the lazy Plotly bundle. Starlette raised an AnyIO deprecation warning. Other browsers, full mobile coverage, Excel formula parity, clean-machine setup, Docker, performance, training and final acceptance remain unverified.

## Historical results

### Local checks · 15 December 2026

Windows, Python 3.12.14, pandas 3.0.1, NumPy 2.3.5, xlrd 2.0.2. The Excel reader was installed in a temporary isolated directory from the official PyPI wheel. The source archives passed ZIP integrity checks.

| Check | Observed result |
|---|---|
| python -m scripts.audit | Pass on both raw UCI archives. Rerun verified the pinned file hashes. |
| python -m scripts.generate_data, twice with distinct destinations | Identical manifest SHA-256 38b20e382125a9b65f904c5b73c5c2d0a50855054cdc233f43729027805c8039 on this host. Each manifest includes SHA-256 for all 12 CSVs. |
| python -m unittest discover -s backend/tests -v | 9 passed. Archive selection, bad fixture, ledger, application links, seed reproducibility, rounding, spec coverage, unknown labels, web sequences. |
| python -m scripts.report | HTML generated and checked against aggregate results. No visual browser test. |
| python -m compileall -q backend scripts | Syntax passed. Does not verify imports. |
| pip install backend dependencies | Blocked. No available FastAPI distribution in the local environment. |
| npm install | Blocked by registry DNS failure. No build or browser test. |
| Docker and database integration | Not run. Docker CLI unavailable. |

These are preliminary component checks. All 40 application acceptance scenarios remain open. Run tests against a real isolated replica set before accepting migrations or transaction behavior. Do not substitute an existing personal MongoDB database.


Update 2026-12-16. Local Python 3.12 environment and npm packages installed. The React production build passed after correcting the createRoot import. pip check, all nine offline tests and a live loopback request to /api/v1/research/profiles passed. The API returned HTTP 200 and row counts 30000 and 45211. See docs/research-openapi.json for the research endpoint only. Full browser integration, Docker and WSL are unverified.

## 16 December 2026 · Superseding local results

The earlier package download failures were resolved. TypeScript and Vite built the application. pip check found no broken dependencies. The local demo runs with a project-private MongoDB 8.3.11 single-node replica set. No personal MongoDB database was reused.

- python -m pytest backend/tests -q ran nine component checks plus eleven integration cases in a fresh replica set. Twenty passed. One library deprecation warning concerned Starlette and AnyIO. These checks cover parts of T01 through T08. They do not represent 20 of the 40 acceptance scenarios.
- A duplicate loan test initially triggered schema rejection because the automatic ObjectId was the wrong type. Giving the copy a new UUID verified the intended unique index. Unauthenticated, unauthorized and CSRF checks, duplicate import, dirty fixture counts, approval and an injected transaction write error were tested.
- python -m scripts.smoke_demo checked the built assets and an HTTP sign-in, MongoDB-backed totals, reconciliation of monthly amounts, sign-out and subsequent 401. As of 2026-12-01 the simulated portfolio held 1,200 loans, including 1,153 active. Disbursed INR 298,891,000.00 and received INR 146,217,965.11.
- The UI was built but has not had a manual visual pass. No end-to-end browser, Docker, performance, full G1 or ML acceptance claim.
