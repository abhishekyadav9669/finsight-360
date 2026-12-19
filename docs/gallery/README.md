# FinSight 360 visual walkthrough

37 screenshots from the running application, captured using a disposable synthetic portfolio. Select any image to open it at full size. Role labels identify the account used for the capture. Shared screens can be available to several roles.

[Laptop setup and demo credentials](../../README.md#run-on-your-laptop) · [Architecture](../architecture.md) · [Feature tracker](../requirements.md)

- [Start and portfolio](#start-and-portfolio)
- [Import and explore](#import-and-explore)
- [Research and machine learning](#research-and-machine-learning)
- [SQL assistant and reports](#sql-assistant-and-reports)
- [Manager and marketing](#manager-and-marketing)
- [Administration and audit](#administration-and-audit)

## Start and portfolio

Start with the analyst account. On a fresh seed, the full portfolio contains 1,200 loans. Use the same dates across views when comparing totals.

### Sign in

**Screen shown for all roles.** Choose the email and generated password for one demo role. The eye button reveals or hides the password on your own screen.

[![Sign in](login.webp)](login.webp)

### Portfolio overview

**Screen shown for analyst.** Compare disbursement, approvals and collections for the selected date range.

[![Portfolio overview](01-overview.webp)](01-overview.webp)

### Loan breakdown

**Screen shown for analyst.** Group loans by category, lender, region, tenure or annual interest rate. Download the filtered breakdown.

[![Loan breakdown](02-loans.webp)](02-loans.webp)

### Loan tenure distribution

**Screen shown for analyst.** Inspect the contract term distribution and the INR disbursed in each group.

[![Loan tenure distribution](32-loans.webp)](32-loans.webp)

### Annual interest-rate distribution

**Screen shown for analyst.** Compare issued loans across annual interest-rate bands.

[![Annual interest-rate distribution](33-loans.webp)](33-loans.webp)

### Borrowers

**Screen shown for analyst.** Compare income and existing debt across groups of synthetic borrowers.

[![Borrowers](03-borrowers.webp)](03-borrowers.webp)

### Lenders

**Screen shown for analyst.** Inspect how funding is distributed and drill into a lenderâ€™s monthly activity.

[![Lenders](04-lenders.webp)](04-lenders.webp)

### Repayments

**Screen shown for analyst.** See which balances are current and which repayment bands contain overdue amounts.

[![Repayments](05-repayments.webp)](05-repayments.webp)

### EMI calculator

**Screen shown for analyst.** Change the loan amount, annual rate and term to compare instalments and export a schedule.

[![EMI calculator](06-emi-calculator.webp)](06-emi-calculator.webp)


## Import and explore

In Imports, choose Transactions or Customer payment receipts. Download the sample under Required fields and sample. With the transaction sample, the preview should show 14 accepted and six quarantined records. Correct rejected records in a copy of the file and upload it for a new review. Approved data becomes available in Explore data.

### Imports

**Screen shown for analyst.** Upload transactions or payment receipts, preview cleaning and download rejected record numbers before publishing.

[![Imports](08-imports.webp)](08-imports.webp)

### Cleaning preview and quarantine

**Screen shown for analyst.** Preview shows accepted and quarantined records; the download identifies each rejected row and rule.

[![Cleaning preview and quarantine](34-imports.webp)](34-imports.webp)

### Explore data

**Screen shown for analyst.** Switch datasets to inspect distributions, missing values and correlations.

[![Explore data](07-explore-data.webp)](07-explore-data.webp)


## Research and machine learning

Credit risk and bank marketing use separate UCI research datasets. The operational portfolio and its borrower patterns use synthetic data. Check the dataset and date range before interpreting a result.

### Credit risk

**Screen shown for risk.** Inspect model evaluation on public credit data and the restrictions on simulation.

[![Credit risk](17-credit-risk.webp)](17-credit-risk.webp)

### Advanced ML

**Screen shown for analyst.** Inspect borrower segments and the features used to group customers.

[![Advanced ML](09-advanced-ml.webp)](09-advanced-ml.webp)

### Loan forecast

**Screen shown for analyst.** Read the monthly forecast alongside historical loan activity and rolling backtest results.

[![Loan forecast](10-loan-forecast.webp)](10-loan-forecast.webp)

### Anomaly review

**Screen shown for analyst.** Inspect unusual observations and record a review decision.

[![Anomaly review](11-anomaly-review.webp)](11-anomaly-review.webp)

### Bank marketing

**Screen shown for analyst.** Compare classification results for the separate public UCI bank marketing study.

[![Bank marketing](12-bank-marketing.webp)](12-bank-marketing.webp)


## SQL assistant and reports

Use the SQL workspace for a snapshot query or ask the Assistant about a supported portfolio metric. In Reports, generate an executive PDF and check History for the download. Schedules use India time.

### SQL workspace

**Screen shown for analyst.** Run read-only example queries against snapshot tables and export the results.

[![SQL workspace](13-sql-workspace.webp)](13-sql-workspace.webp)

### Assistant

**Screen shown for analyst.** Ask portfolio questions and inspect the date range, calculation and source behind an answer.

[![Assistant](14-assistant.webp)](14-assistant.webp)

### Assistant answer and calculation

**Screen shown for analyst.** An answer records the selected period and how the metric was calculated.

[![Assistant answer and calculation](35-assistant.webp)](35-assistant.webp)

### Reports

**Screen shown for analyst.** Choose a report, date range and export format. Track generated files in History.

[![Reports](15-reports.webp)](15-reports.webp)

### Generated report in history

**Screen shown for analyst.** A generated report becomes available in its ownerâ€™s history for download.

[![Generated report in history](36-reports.webp)](36-reports.webp)

### Schedules

**Screen shown for analyst.** Inspect recurring report deliveries in India time.

[![Schedules](16-schedules.webp)](16-schedules.webp)


## Manager and marketing

Manager sees approved findings. Marketing can review acquisition and complaints, record observations and prepare findings. Compare the menus to see the different permissions.

### Manager portfolio overview

**Screen shown for manager.** Review aggregate portfolio performance with the managerâ€™s permitted navigation.

[![Manager portfolio overview](18-overview.webp)](18-overview.webp)

### Approved management findings

**Screen shown for manager.** Read research findings approved for management review.

[![Approved management findings](19-findings.webp)](19-findings.webp)

### Marketing analytics

**Screen shown for marketing.** Inspect campaign performance before opening acquisition, complaints or competitor research.

[![Marketing analytics](20-marketing-analytics.webp)](20-marketing-analytics.webp)

### Acquisition

**Screen shown for marketing.** Follow visitor progression through funnel stages and compare acquisition costs.

[![Acquisition](21-acquisition.webp)](21-acquisition.webp)

### Competitors

**Screen shown for marketing.** Record evidence-backed competitor observations and inspect revisions.

[![Competitors](22-competitors.webp)](22-competitors.webp)

### Marketing research findings

**Screen shown for marketing.** Prepare research findings for approval and management review.

[![Marketing research findings](23-findings.webp)](23-findings.webp)

### Complaints

**Screen shown for marketing.** Explore complaint trends and approved vocabulary from the controlled synthetic fixture.

[![Complaints](24-complaints.webp)](24-complaints.webp)


## Administration and audit

Use admin for user settings and job recovery. Sign in as auditor to inspect evidence and the audit trail. Account lets each user change their own password.

### Administration

**Screen shown for admin.** Manage demo users and roles and review account status.

[![Administration](25-administration.webp)](25-administration.webp)

### Settings

**Screen shown for admin.** Review session expiry, upload limits and role permissions.

[![Settings](26-settings.webp)](26-settings.webp)

### Jobs

**Screen shown for admin.** Inspect queued and failed jobs and their available recovery actions.

[![Jobs](27-jobs.webp)](27-jobs.webp)

### Audit and evidence

**Screen shown for auditor.** Inspect audit and evidence views using the auditorâ€™s read-only access.

[![Audit and evidence](28-audit-and-evidence.webp)](28-audit-and-evidence.webp)

### Evidence

**Screen shown for auditor.** Trace dataset versions and model evidence.

[![Evidence](29-evidence.webp)](29-evidence.webp)

### Audit

**Screen shown for auditor.** Filter the audit trail by action to investigate recorded changes.

[![Audit](30-audit.webp)](30-audit.webp)

### Account

**Screen shown for auditor.** Each account can change its own password from this form.

[![Account](31-account.webp)](31-account.webp)
