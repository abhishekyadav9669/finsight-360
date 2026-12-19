# FinSight 360

FinSight 360 is a runnable financial analytics project. An analyst can investigate a synthetic Indian loan portfolio, review a payment file, check which records were rejected, and generate a report. A manager can inspect aggregate results. Separate research screens demonstrate models trained on public UCI data.

**[Explore the complete visual walkthrough — 37 screenshots across six roles](docs/gallery/README.md)**

Jump to [loan analytics](docs/gallery/README.md#start-and-portfolio), [imports and cleaning](docs/gallery/README.md#import-and-explore), [research and ML](docs/gallery/README.md#research-and-machine-learning), [SQL, Assistant and reports](docs/gallery/README.md#sql-assistant-and-reports), [management and marketing](docs/gallery/README.md#manager-and-marketing), or [admin and audit](docs/gallery/README.md#administration-and-audit).

## Run on your laptop

You need Docker with the Compose plugin, a running Linux container engine, and an internet connection for the first build. Docker Desktop users on Windows should start Docker Desktop and wait for the engine to be ready. The container setup supplies MongoDB, Node and Python. The demo works without an AI API key.

1. On GitHub choose **Code → Download ZIP** and extract it. Alternatively, use `git clone https://github.com/abhishekyadav9669/finsight-360.git`.
2. Open a terminal in the extracted or cloned directory **containing `compose.yaml`**. On Windows, open that folder in File Explorer, type `powershell` into its address bar and press Enter.
3. Run these commands one at a time. Wait for each command to finish.

```sh
docker compose version
docker compose config --quiet
docker compose up --build -d --wait
docker compose run --rm --no-deps seed
docker compose ps
```

4. Display the generated demo sign-ins in your own terminal.

```sh
docker compose run --rm --no-deps seed python -m scripts.container_runtime credentials
```

5. Open **http://127.0.0.1:3000/** on the same computer. Choose **analyst@gmail.com** and use the password generated for that account. Start with the full portfolio and check for **1,200 loans**. Open **Reports**, request an executive overview PDF, wait for it to become ready, and download it.

**Restart later:** Run `docker compose down` to stop the app. From the same folder, run `docker compose up -d --wait` to reopen it with its saved data.

| If you see this | What to do |
|---|---|
| Docker cannot connect to the daemon | Start the Linux container engine and retry after `docker info` succeeds. |
| Compose cannot find its configuration | Open the folder containing `compose.yaml` and rerun the command. |
| Port 3000 is already in use | In PowerShell run `$env:FINSIGHT_PORT="3001"` before starting Compose. In macOS/Linux shells use `export FINSIGHT_PORT=3001`. Open http://127.0.0.1:3001/ instead. |
| Login fails on first setup | Wait for the seed command to finish and use the credentials from this installation. |
| Page is unavailable | Check `docker compose ps` and `docker compose logs --tail 60 api worker frontend`. See the [Compose guide](docs/compose.md). |

## Screenshot tour

**Portfolio.** Start here to see how much was disbursed and collected. Change the date range, then open Loans to group the results by region, lender, interest rate or tenure.

![FinSight portfolio dashboard](docs/portfolio.png)

**SQL workspace.** Analysts can run read-only queries on a snapshot and download the result as CSV. Use a saved example to compare a query result with a dashboard measure.

![FinSight SQL workspace](docs/sql.png)

**Credit research.** Inspect the results of the public-data credit study. The synthetic portfolio powers the operational dashboard. The research data and models have their own provenance and evaluation.

![FinSight credit research](docs/credit.png)

**Administration.** Use the admin account to inspect jobs and access controls. The auditor account provides a separate view for reviewing evidence.

![FinSight administration screen](docs/admin.png)

## How the application works

The browser runs a React and TypeScript frontend. FastAPI checks the user's session and permissions, then reads the selected MongoDB snapshot. A background worker processes uploaded files and report requests. For an import, the analyst checks the proposed cleaning rules, downloads the rejected record numbers and reasons, and approves publication. Published imports appear under **Explore data**. Portfolio reports continue to use the seeded loan data.

For a technical review, see the [architecture and data model](docs/architecture.md), [API guide](docs/API.md), [data sources](docs/Data_sources.md), [requirement tracker](docs/requirements.md), and [automated verification runs](https://github.com/abhishekyadav9669/finsight-360/actions/workflows/verify.yml).

## Three-minute demo for reviewers

1. Open **Overview** with the Analyst account. Explain how the date and category filters change disbursements, approvals and collections. Open **Loans** and group by product category or month. Download the same breakdown with its snapshot and date range.
2. Open **Imports**, upload the supplied sample and show its missing values and duplicate rules. Preview cleaning, then publish. The sample should have 14 accepted and six quarantined records. Open **Explore data → My published import** to show the accepted records in a monthly summary.
3. Open **Assistant**, choose **Full history** and ask **“Total kitane loans ha?”**. The expected count is 1,200 in the synthetic portfolio. Ask **“Aur pichle mahine?”** to show date context. Open **Reports** and generate an executive PDF as the final output.

The import demo uses a separate reviewed transaction dataset. The Assistant and executive report use the seeded portfolio. The public UCI studies are independent experiments. See the [portfolio screen](docs/portfolio.png), [credit research screen](docs/credit.png), [architecture](docs/architecture.md) and [test results](docs/test-report.md).

## Local demo sign-in

Setup generates separate local passwords for admin, analyst, risk, manager, marketing and auditor. Use the sign-in information shown by the local launcher. Each user can change their password in Account.

## Large transaction imports

Sign in as an analyst, open Imports and upload a transaction CSV, JSON array or single-sheet XLSX workbook. Map all six columns when the headers differ from the sample. The admin upload limit is 1–50 MiB. Each import allows up to 1,000,000 data rows. Use synthetic records and customer IDs from the selected demo.

For dates such as `31/01/2026`, select **Read DD/MM/YYYY dates as day first**. For amounts such as `1,25,000.50` or `125,000.50`, select **Convert grouped amounts**. Both options start off. Quote amounts containing commas in CSV. Preview the proposed changes and counts before approving. The downloadable issue CSV describes the initial scan. The preview shows up to 100 issues under the selected rules. Recreate any unpublished preview made with an earlier build before approving it.

The importer reads uploaded files in chunks, validates row structure, hashes the source and saves its original bytes. The worker updates the rows checked for every 10,000 records. Recent imports shows progress after you return to the page. Row validation uses temporary local disk tables. Keep free disk space for the source, temporary indexes and issue CSV. Excel's shared strings may use additional memory. Publication writes batches of 1,000 to MongoDB. The active version switches after all writes and the record count check.

Run `python -m scripts.import_check` to test two concurrent million-row CSV uploads, review, publication and repeat publication on an isolated replica. Use `--rows 2000` for a quicker check.

## Verification after setup

Start the demo and sign in once. From the project environment run `python -m scripts.check_logs` to screen local application logs. This check prints counts only. To repeat the isolated [native restore drill](docs/backup-restore.md), install MongoDB Database Tools and run `python -m scripts.native_drill`. The ordinary demo runs without these tools.

Version 0.14 updates Vite, FastAPI, Starlette, PyMongo, python-multipart and pytest. Existing Windows installs should run Start-FinSight.cmd once for the new packages and frontend build. Use Start-Offline.cmd for subsequent offline starts.

## Private reports and recovery

Open **Administration** and **Settings** as an admin to set how long newly generated report files are available, from 1 to 90 days. The default is 30 days. Each owner can use **Reports**, then **History** and **Delete file** to remove their stored copy after confirmation. This keeps the history entry, schedules, backups and any previous downloads. See [report lifecycle](docs/assistant-reports.md).

The portfolio and Explore data screens now offer a retry after a failed read. Imported source names are displayed as plain text next to transaction counts. The overview uses INR and rejects ambiguous funding records.

## Recheck the two research models

With the two original [UCI archives](docs/Data_sources.md) in data/raw and the training dependencies installed, run `python -m scripts.verify_training`. This trains in a temporary directory, compares the data splits, metrics, selection and artifact hashes, and leaves the packaged models and activation state unchanged. Use the original software versions for exact reproducibility. The demo and ordinary tests run without those raw archives.

## Borrowers and lenders

Sign in with the analyst, risk, manager or admin account. Open **Borrowers** to compare income, debt and category groups. Open **Lenders** and choose a lender to see monthly funding and repayment details. Use **Reset** to restore the whole portfolio. See [definitions and privacy limits](docs/cohorts.md).

## From CSV to a monthly report

1. Sign in as analyst@gmail.com. In **Imports**, choose the supplied frontend/public/sample.csv or a file with the same columns. Use fictional data for this demo.
2. Choose **Upload & check**, then **Preview cleaning**. Inspect the accepted rows and the quarantine count before choosing **Approve & publish**. Publishing replaces your current import.
3. Open **Explore data** and select **My published import**. Clear portfolio filters and set a date range that includes your rows. Under **Monthly transactions** choose **Download CSV** or **Download XLSX**. Only accepted rows contribute to the totals.

For automated tests and packaging, see [GitHub verification](docs/ci.md). Local Docker verification passed. Hosted GitHub Actions verification is pending.

## Docker Compose for local review

The [Compose guide](docs/compose.md) covers a separate authenticated database, a worker, the API, frontend and a local verification procedure. The local Compose test passed on Docker Desktop. The Windows launcher below is the tested route on the development PC.

## Restart an installed demo

Use **Start-Offline.cmd** in the project root after the initial setup. It starts the existing Python environment, MongoDB replica, local import and report worker and compiled UI without npm or pip. Open http://127.0.0.1:3000/ and refresh once. If the browser shows a sign-in screen, use the generated credentials on this PC. Stop a previous instance with Ctrl+C before restarting. The archive excludes local passwords, dependencies and database files. On a new computer follow the setup steps below first.

The offline launcher sets telemetry opt-outs for child processes before launch. The Python server and workers limit Python socket operations to numeric loopback addresses. MongoDB binds to 127.0.0.1. This configuration leaves system-wide network and telemetry settings unchanged. It cannot control the parent terminal or all native code.

## Local operations and recovery

- Sign in with admin@gmail.com and open Administration, then Evidence. Refresh to see the latest worker heartbeat, free storage, database availability and pending report count. Auditors can inspect the same evidence.
- To make an encrypted local snapshot, start the app and follow [the backup and isolated restore guide](docs/backup-restore.md). Keep the recovery key separate from the archive.
- For daily verified backups and five-minute local readiness checks, run `scripts/install_maintenance.ps1` on the native Windows installation. The [maintenance guide](docs/backup-restore.md) includes a terminal-based mode for computers without Task Scheduler access.
- For the 20-user synthetic workload and timings, see [performance measurements](docs/performance.md). This is an engineering test on one machine.
- Start-FinSight.cmd uses the Windows Python 3.12 constraints in backend/constraints-windows-py312.txt. The constraints capture the installed direct and transitive dependency versions on the test machine. A fresh install still requires package access.
- Maintainers can check a source ZIP generated with the finsight-360/ prefix by running `python -m scripts.check_release path/to/source.zip`. This checks required files, private paths, known local credentials and selected secret patterns. Keep local storage private even after a successful scan.

## Assistant and scheduled reports

Choose **Full history**, ask **Total kitane loans ha?** and follow up with **Aur pichle mahine?** or **Category wise**. Use **New question** to reset. See [examples and permissions](docs/assistant-reports.md).

Sign in as analyst@gmail.com with the locally generated password. Open **Assistant**, try "Pichle mahine overdue kitna tha?" and compare the returned dates with **Loans**. For a category chart, choose "Compare loan categories". The assistant recognizes a limited set of questions and computes answers locally without a model key.

Open **Reports** and select a report, format and filters. Generate one now or enable **Repeat on schedule**. The local worker must be running for scheduled delivery to the report history. There is no email delivery. See [supported questions, roles and schedule behavior](docs/assistant-reports.md).

## Advanced ML

Sign in with analyst@gmail.com or admin@gmail.com. Open **Advanced ML** to review borrower groups, monthly forecasts, anomaly flags and a historical bank marketing study. The bundled aggregate results work offline. Read [the methods and review workflow](docs/advanced.md) and [bank study](docs/bank-study.md). Explore the executed notebook in notebooks/03_bank_marketing.ipynb. Individual marketing predictions and automated lending decisions are outside the scope of this application.

## Marketing and research

Sign in as marketing@gmail.com with the locally generated password. Explore the 30-day visitor funnel, campaign costs, complaint trends and fictional competitor research. Save a finding for approval by another admin. The manager can view approved snapshots. Analyst and admin also have a Marketing button. See [the demo walkthrough and metric definitions](docs/marketing.md). All web and complaint data in these screens is synthetic. Q11 in the SQL workspace now summarizes complaint counts.

## Administration, account controls and audit

After setup, open http://127.0.0.1:3000/ with the local admin sign-in and choose **Administration**. Use **Account** to change your password and sign out other sessions.

- Users. Create a local demo account using a username, a role and an initial password of at least 12 characters. No email is sent. Review and confirm a role change or disable an account to revoke its sessions. Administrators cannot edit their own access.
- Jobs. Filter by status, retry a failed or cancelled import or cancel a queued or running one. Use Refresh to see the latest state. A retry reuses the original file. Job actions do not approve or publish records.
- Audit and Evidence. Filter events by action, export up to 5,000 matching entries, inspect snapshot details and see model status. The auditor@gmail.com role opens this read-only view directly.
- Settings. Review the six fixed roles, set future session lifetimes and limit the size of new uploads. The default limits are four hours and 50 MB.

![Administration example using a temporary database with one intentionally failed import](docs/admin.png)

## Manager report

With manager@gmail.com, select dates and region in Overview, then choose a category in Portfolio review. The collection evidence compares the current and preceding periods. Summary CSV and Summary XLSX contain eleven aggregate measures, definitions, denominators, period filters and the displayed snapshot. A stale version is rejected. This is an educational review of simulated data.

## SQL workspace

On an analyst or admin login open **SQL workspace**, select one of twelve examples and click **Run query** or press Ctrl+Enter. The catalog covers 16 tables for the full synthetic period and is independent of dashboard filters. Open a table to view its columns. Use a query name to save the current statement privately. Reusing a name updates that entry. CSV downloads rerun the statement with the same preview limits. Always use an ORDER BY clause for a consistent subset.

![Analyst SQL workspace](docs/sql.png)

## Run on Windows

Use a private development PC with Python 3.12 (py launcher), Node 22.12+ or Node 24, npm and MongoDB Community Server. The tested database binary was MongoDB 8.3.11 on Windows x64. MongoDB must be on PATH or in its normal Program Files directory. Set MONGOD_BIN to the full executable path if necessary. The first setup downloads Python and Node dependencies.

1. Extract the folder to a writable location. Run Start-FinSight.cmd as a normal Windows user. It builds missing components, then runs the server. No system MongoDB service or hosted account is needed.
2. When Uvicorn is ready, open http://127.0.0.1:3000 and use the analyst sign-in provided by your local launcher.
3. Check total disbursements and explore the monthly chart. Open Imports. Under Transaction review, download the sample and upload it. Check the issues, preview cleaning and approve publication. The expected split is 14 accepted and six quarantined. The blank source is a warning and becomes unknown with standardization enabled. Upload the same file to verify deduplication.
4. Sign out, then try manager@gmail.com. Portfolio totals remain available, imports are restricted. Research data is public and accessible without login.
5. Stop with Ctrl+C in the launcher window. The local replica data remains under artifacts/local. Use the same port, 27957, on restart. Avoid simultaneous instances. The web server binds only to loopback on port 3000.

Use only generated or properly authorized non-sensitive files. The demo stores unencrypted local files under the account's filesystem permissions. Keep artifacts, credentials, uploaded data and .env outside version control. This is an educational application with no lending authority.

## Credit risk and reporting

Open **Credit risk** with the analyst or risk account. A fresh installation requires a one-time review by the local demo admin. Sign in as admin@gmail.com with the generated local credential, inspect the comparison and limitations, tick the review box and activate the selected model. Sign out and return to the analyst login. No training or UCI download is required for this flow. All scoring stays local. Use only fictional values in the simulator.

[Research results and limitations](docs/credit-research.md) | [Power BI and Excel steps](powerbi/README.md)

To reproduce training, fetch the pinned raw archives as described below and run `python -m scripts.train_models` in the activated environment. This replaces the two local research files. Review the new card before use. Commit metadata can differ for a ZIP install. The training program uses seed 57 and limits numeric processing to one thread for repeatability.

Under Overview, use Portfolio reports for the complete Excel workbook and Power BI CSV bundle. Generate both for the same filter selection. Run `python -m scripts.verify_bi path/to/data.zip path/to/report.xlsx` to run nine fixed DuckDB queries and reconcile main KPIs. Filters apply to finance data. The funnel follows the selected dates across all website sessions. See [Power Query setup and Excel checks](powerbi/README.md) for the 14-table import, the category-by-region funding matrix and the optional native Excel test. Desktop verification is pending.

## Review the dashboard

![Local analyst dashboard](docs/portfolio.png)

The default range covers the final 365 days of the generated portfolio. Set From to 2024-12-01 and Through to 2026-12-01 to reconcile the full snapshot. Overview shows eleven measures. Open a prior value for the definition and ratio inputs. The Loans view separates applications by submission date from funding by issue date. Filtering by lender selects funded loans and their applications, so avoid interpreting this subset as the overall approval rate.

Repayments shows month-end movements, loan vintages and overdue amounts. Explore data works with loans, applications or the signed-in analyst's published transactions. Clear portfolio filters for imported rows. In EMI calculator try INR 12,000 at 0% for 12 months, then compare INR 100,000 at 12%. Expected monthly payments are INR 1,000.00 and INR 8,884.88. CSV and XLSX downloads use current parameters.

## Development and tests

From the project root with the environment activated, run these commands. The server automatically creates the synthetic data on first launch. No external research downloads are required for the dashboard.

```sh
python -m pip install -r backend/requirements.txt -r requirements-audit.txt
cd frontend
npm ci
npm run build
cd ..
python -m scripts.run_demo
```

In a separate terminal with that environment, use python -m scripts.smoke_demo for the live HTTP check. Run python -m pytest backend/tests -q for the isolated replica tests. The tests require a local mongod binary. The server never connects to a pre-existing database. For changed frontend source, rebuild explicitly.

After the first startup, run `python -m scripts.eda_notebook` to reproduce [the executed analysis](notebooks/02_eda.ipynb). For a browser check, keep the server running, open a second terminal in frontend and run `npx playwright test tests/finance.spec.ts tests/credit.spec.ts tests/sql.spec.ts tests/manager.spec.ts --workers=1`. These tests require installed Chrome, demo accounts and the reviewed local model to be active.

[Offline report](docs/FinSight_Data_Audit.html) | [Scope and gaps](STATUS.md) | [Tests](docs/test-report.md) | [Architecture](docs/architecture.md) | [Data attribution](docs/Data_sources.md)

## Reproduce the research

From the extracted root with Python 3.12, create an environment with `python -m venv .venv`. Activate it using `.venv\Scripts\Activate.ps1` on Windows or `source .venv/bin/activate` on macOS/Linux. Use the same shell for the following steps.

```sh
python -m pip install -r backend/requirements.txt -r requirements-audit.txt
python -m scripts.audit --download
python -m scripts.generate_data --profile demo --seed 57 --as-of 2026-12-01 --out data/synthetic/comparison
python -m unittest discover -s backend/tests -v
python -m scripts.report
```

The archives are excluded. Downloading them requires internet. Alternatively save the two official archives in data/raw with their original plus-separated filenames and run `python -m scripts.audit`. See [source decisions](docs/Data_sources.md) and data/manifests for the URLs, licenses and pinned hashes. The manual archive path was used in the initial run. Demo generation and tests do not use the internet or require the UCI files. To repeat generation choose a new directory using `--out data/synthetic/run2`. The checked-in demo manifest is the reference for regression tests.

## Additional verification

Run `python -m scripts.admin_browser_check` from the project root with the activated environment, a completed frontend build, Chrome and Node available. This starts a disposable authenticated replica and a separate test server on temporary loopback ports. It creates a local test account and simulates an import storage failure without modifying your development instance.

The independent BI verifier also checks the five formula references. On a Windows machine with local Excel automation available, `./scripts/verify_excel.ps1 -Path path/to/report.xlsx` opens a generated report read-only with macros disabled and requests recalculation. The native Excel check was blocked by Windows access permissions on the development host.
