# Assistant and report center

Sign in with an existing local account. The first setup creates demo passwords under artifacts/local. Keep those credentials on the machine.

| Role | Assistant | Report center |
| --- | --- | --- |
| Analyst and admin | Finance and visitor conversion | All eight types |
| Manager | Finance | Executive, portfolio, repayment, customers and lenders |
| Marketing | Visitor conversion | Marketing funnel and competitor research |
| Risk | None | Credit model evaluation |
| Auditor | None | None |

Data quality is the eighth report. It checks the selected published application cohort for invalid amounts, early decisions, unapproved funding and nonpositive principal. Several failures can refer to the same record. Pending applications alone are legitimate. These checks do not validate unpublished imports.

## Asking a question

1. Open Assistant. Pick a suggestion or type "Pichle mahine overdue kitna tha?".
2. Inspect the selected dates, prior period, source version, calculation, chart and limitations. The demo cutoff is 1 December 2026, so the previous complete calendar month is November 2026.
3. Clear any category selection and try "Compare loan categories". By default this compares amounts disbursed in the last 365 days. Other examples include "Approval rate kya hai", "Collection rate", "Active loans" and "Average loan amount by category".
4. With full history selected, "Total disbursed" returns INR 298,891,000 on the bundled synthetic portfolio. Use the same dates and filters on the dashboard when comparing.
5. For conversion, try "Why is conversion lower?". Review the prior value before interpreting the direction. The answer uses visitors with complete follow-up and does not infer a cause. The marketing report includes incomplete visits, so the rates may differ.

## Follow-up questions

Choose Full history and ask "Total kitane loans ha?" to count issued contracts (L01). The bundled portfolio has 1,200. "Active loans kitne hain?" counts loans with outstanding principal at the cutoff (M11). These counts can differ even for the same period.

Choose **Custom dates** and enter a start and an end date, or ask "Loans issued from 2026-11-01 to 2026-11-30". A date range in the question updates the controls. The custom comparison uses the immediately preceding period of equal length. Ask "Disbursal growth" to see the dashboard's M10 growth calculation. Growth requires enough borrowers in both periods and a positive baseline for comparison.

- Ask "Aur pichle mahine?" to use the same metric for the previous complete month relative to the snapshot date.
- Ask "Aur vehicle mein?" to keep the metric and period and select vehicle loans. "Category wise" compares the metric across all three categories. A category comparison clears the category filter.
- Use New question to clear the last metric and restore the initial filters. The period and category controls show the values used by the last successful answer. For period comparisons, change is selected minus prior. Rates use percentage points.

The local parser accepts a fixed vocabulary for L01, M01 through M09, M11 and W01. It has no external model, API key, memory store or general query execution. The request can include period, category and the previous metric ID and snapshot. The server validates each request against the current role. A follow-up on an outdated snapshot requires a fresh question. Unsupported questions require a new selection. Aggregates require ten distinct eligible borrowers or visitors. Small groups are omitted. Previous results are skipped outside the two-year snapshot. The minimum group size alone cannot prevent inference across overlapping filters.

The server checks role, session, CSRF and the admin enable switch. It limits requests to 20 per account per fixed minute. Metric reads have an eight-second MongoDB deadline and a final elapsed-time check. CPU work is not preempted. Audit entries contain the account, provider label, time, metric ID when available, status and duration. The application does not persist the question or pass uploaded prose to the parser.

## Creating a report

Choose Reports, then a type, PDF, Excel or CSV, and the relevant filters. Generate the report once or select Repeat on schedule. Finance reports use dates and optionally a loan category. Quality accepts dates only. Marketing supports dates and channel. Credit uses the full historical UCI credit study. Competitor research uses the current register with access dates, units and freshness. Demo research entries are fictional. CSV contains the values used to draw the chart. PDF and Excel can display a chart when eligible values exist.

Each job records a fixed source version and filters. A changed source requires a new selection. A recurring report repeats the original window. Retire and recreate it to change the window or version. The original owner can download a completed report while their role remains unchanged and the file is available. The administrator can choose 1 to 90 days in Administration under Settings. The default is 30 days. Each file receives a fixed expiry at generation, including files from recurring schedules. Later settings changes apply only to newly generated files. At expiry the API rejects downloads even while the worker is paused. MongoDB removes expired bytes asynchronously using its expiry index.

The owner can choose Delete file on an available item and confirm removal. The service removes the private file and records deletion in one database transaction. History, schedules and audit events remain. Removing a file does not erase separate backups or downloaded copies. Replay of the original job ID cannot restore a deleted file. Generate another report for a fresh copy. Download verifies SHA-256 before sending chunks with a private no-store policy. Files are held as single MongoDB documents with a 12 MB application cap. Verification reads the file into memory.

## Scheduling and recovery

- Schedules use Asia/Kolkata time. Pick the first date and clock time. Weekly schedules repeat on the original weekday. Monthly schedules clamp to month end and resume the requested day when possible.
- The local worker runs alongside the app. Closing the browser is fine. Stopping the launcher pauses generation. On restart, multiple missed times produce one catch-up run. The next run advances to the future. A schedule can create at most one job per scheduled local date.
- Edit timing, pause, resume or retire a schedule. Refresh if another change has advanced the revision. Existing jobs keep their own lifecycle. Results appear in the owner's history. No email is sent.
- Cancel a queued or generating job. Retry a failed or cancelled job after fixing the cause. The two-minute lease permits recovery from a stopped worker. The completion token rejects stale results. A new report is required after expiry.
- Admin can disable local answers in Administration under Settings. Reports operate independently. Disabled or changed accounts lose access. If the worker finds a changed account when dispatching, it pauses the schedule.

## Verification scope

Backend integration coverage includes the full-history KPI, prior month, empty results, rate limiting, rejected instructions, disabled answers, role restrictions, all 24 report combinations, stale worker completion, corruption detection, retry, deduplication and calendar boundaries. A disposable browser run exercises the manager and admin flows including a 390-pixel viewport. Broader privacy review, independent load tests, backup recovery and fresh-machine acceptance remain open.
