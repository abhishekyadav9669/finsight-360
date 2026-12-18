# FinSight 360 · Delivery contract

Basis: MongoDB edition 1.1, 15 December 2026. Page numbers refer to the owner's original PDF.
One local application. Release progression is cumulative. The feature matrix identifies primary owners and tests. G4 verifies all V1 features including security. G5 expands FR-28. G7 requires T01–T40 and measured results.

| ID | Feature | PDF | Gate | Owner | Checks | Status |
|---|---|---:|---|---|---|---|
| FR-01 | Session and permissions | 5 | G4 | backend/app/admin.py | T01 T02 T03 T38 | partial |
| FR-02 | Dataset versions | 7 | G1 | backend/app/intake.py | T04 T08 | partial |
| FR-03 | Seeded generation | 8 | G1 | scripts/generate_data.py | T01 T06 T12 T15 | partial |
| FR-04 | Metrics and snapshots | 12 | G2 | backend/app/portfolio.py | T09 T14 | partial |
| FR-05 | Upload | 13 | G1 | backend/app/intake.py | T04 T05 | partial |
| FR-06 | Profile | 13 | G1 | backend/app/intake.py | T06 | partial |
| FR-07 | Clean and approve | 13 | G1 | backend/app/intake.py | T07 | partial |
| FR-08 | Atomic publish | 13 | G1 | backend/app/intake.py | T08 T31 | partial |
| FR-09 | EDA | 14 | G2 | backend/app/explore.py | T10 T34 | partial |
| FR-10 | Complaints | 14 | G5 | backend/app/complaints.py | T20 T37 | partial |
| FR-11 | Executive dashboard | 15 | G2 | backend/app/portfolio.py | T09 T36 | partial |
| FR-12 | Loan analytics | 16 | G2 | backend/app/portfolio.py | T11 | partial |
| FR-13 | Borrower analytics | 16 | G5 | backend/app/cohorts.py | T14 | tested-local |
| FR-14 | Lender analytics | 16 | G5 | backend/app/cohorts.py | T14 | tested-local |
| FR-15 | Repayments | 17 | G2 | backend/app/portfolio.py | T12 | partial |
| FR-16 | EMI schedule | 18 | G2 | backend/app/emi.py | T13 | partial |
| FR-17 | Credit risk | 19 | G3 | backend/app/risk.py | T21 T22 T23 T35 | partial |
| FR-18 | Segmentation | 20 | G6 | backend/app/advanced.py | T24 | tested-local |
| FR-19 | Forecasting | 20 | G6 | backend/app/advanced.py | T25 | tested-local |
| FR-20 | Anomalies | 20 | G6 | backend/app/advanced.py | T26 | tested-local |
| FR-21 | Bank marketing | 20 | G6 | scripts/train_bank.py | T21 T22 | tested-local |
| FR-22 | Web engagement | 21 | G5 | backend/app/marketing.py | T15 T37 | partial |
| FR-23 | Conversion and CAC | 21 | G5 | backend/app/marketing.py | T15 T16 | partial |
| FR-24 | Competitors | 22 | G5 | backend/app/evidence.py | T20 | partial |
| FR-25 | Insights | 22 | G5 | backend/app/evidence.py | T36 T37 | partial |
| FR-26 | Read-only SQL | 23 | G3 | sql | T17 | partial |
| FR-27 | Excel | 23 | G3 | backend/app/reporting.py | T18 | partial |
| FR-28 | Power BI | 24 | G3 | powerbi/README.md | T19 | partial |
| FR-29 | Scheduled reports | 24 | G5 | backend/app/report_jobs.py | T18 T31 T34 | partial |
| FR-30 | AI analyst | 25 | G6 | backend/app/assistant.py | T27 T28 | partial |
| FR-31 | Navigation | 26 | G5 | frontend/src | T34 T35 T36 T37 T38 T39 | partial |

## Controls and operating targets from the specification

- SEC-01 Password hashing Argon2id (or vetted bcrypt); never plaintext. Opaque random session token stored hashed; HttpOnly/SameSite cookies, Secure in HTTPS. Rotate on login, revoke logout/deactivation, configurable expiry. Dev-only seed credentials via env or explicit seed script; no default production password.
- SEC-02 Server-side RBAC and resource ownership for every request; deny by default. Test horizontal and vertical privilege escalation. Mask and aggregate sensitive fields; small-cell suppression for restricted roles.
- SEC-03 Typed PyMongo filters/pipelines; reject user‐supplied operators and code. Least‐privilege MongoDB roles; isolated read‐only DuckDB files. Prevent NoSQL/SQL injection, XSS, CSRF and unsafe redirects. Explicit CORS allowlist and deployed CSP.
- SEC-04 File validation, size limits, random internal filenames, storage outside web root, no path traversal, no macro execution. Authorized downloads only. Sanitize XLSX/CSV formula text.
- SEC-05 Secrets in env / deployment secret store; .env.example only placeholders. HTTPS deployment; DB not publicly exposed; restricted storage permissions; rotate leaked keys. No actual personal identifiers in demo.
- SEC-06 Privacy: data minimization, dataset provenance/license, purpose limitation, masking, deletion/retention policy. Public complaint text redacted; no unapproved external data transfer. Demo retention configurable (e.g. reports 30 days, logs 90 days); document limitations and access.
- SEC-07 Append-only audit log for login, denied requests, imports, recipe changes, publish, exports, model activation, user/role changes, AI queries and job actions. Redact secrets, raw personal data and tokens. Audit reader cannot mutate.
- SEC-08 AI prompt injection and memory poisoning defenses: typed allowlisted metrics, no instructions from records, no unrestricted tools/SQL, approved aggregate context only, output grounding, no sensitive persistent memory.
- SEC-09 Rate limit login and AI; request timeout, SQL timeout and upload limits. Dependency scan and secret scan; review vulnerabilities; never claim zero risk or compliance certification.
- SEC-10 Backups: encrypted/protected storage when deployed, mongodump plus artifact manifest; test restore in isolated environment. Recovery target demo: RPO 24h, RTO 2h, verify rather than claim achieved. Threat model Assets: credentials, raw datasets, curated facts, model artifacts, report exports, audit logs, AI credentials. Trust boundaries: browser/API, API/DB, file ingestion, worker/storage, external AI and BI. Threats: malicious CSV, injection, IDOR, privilege escalation, secret leak, data poisoning, duplicate jobs, unauthorized export, prompt injection, model artifact tampering. Record threat, impact, control, residual risk and test ID. This is an educational prototype, not a representation of regulatory compliance.
- NFR-01 Performance On documented local hardware with demo profile, p95 common overview/loan/repayment API <=2s after warm-up; 20 simulated concurrent users; report median/p95/error rate and cold start separately.
- NFR-02 Scale Full synthetic profile up to approximately 1m fact/event rows; ETL chunked and asynchronous; record run time, memory, disk, DB indexes and query plans. Do not claim unlimited scale.
- NFR-03 Reliability Job retries idempotent; DB transaction atomic; active snapshot preserved on failures. Run interrupted-job and duplicate submission tests.
- NFR-04 Maintainability Modular folders, typed APIs, migration history, lint/format, ADRs, data dictionary, README, dependency lock. New developer runs demo without manual undocumented edits.
- NFR-05 Usability Consistent responsive UI, readable labels and chart axes; keyboard/focus checks; 360px mobile and 1440px desktop smoke tests; empty/error/loading states.
- NFR-06 Reproducibility Fixed seed, dataset checksum/version, environment lock, model artifact metadata, query/metric definitions. Run notebooks end to end from clean setup.
- NFR-07 Availability API health/readiness checks and worker heartbeat; deployed demo monitored; AI outage must not affect core metrics. No promised SLA.
- NFR-08 Recoverability Document backup/restore; test database and artifacts restore; compare counts/checksums; log measured RPO/RTO and gaps.

## Acceptance checklist from pages 34–35

- [x] T01 Fresh DB migrations + seed, all six roles exist; repeat seed does not duplicate or reset user data
- [x] T02 Valid login, wrong password, logout, expiry and deactivation; proper status codes
- [x] T03 Each role denied unauthorized endpoints and cross-owner reports; no data leakage
- [x] T04 Valid import creates version/raw checksum and queued job; duplicate detection correct
- [x] T05 Wrong format, malicious filename, oversized file, malformed CSV -> safe rejection
- [x] T06 Dirty fixture expected null/duplicate/reference/invalid amount counts match quality profile
- [x] T07 Cleaning preview matches published recipe; original immutable; quarantined rows counted
- [x] T08 Failed publish preserves old version; retry same job produces no duplicate rows
- [x] T09 MongoDB, DuckDB and Pandas KPI reconciliation for fixture, filters, null denominators and currency
- [x] T10 EDA statistics mean, median, IQR, missing/constant columns and chart safe sampling
- [x] T11 Application approved/rejected/pending cohort logic; disbursement and borrower dedup
- [x] T12 DPD and partial/future/late payments using FR-15 fixture; no double-counting
- [x] T13 EMI zero-interest, 12% example, final balance, invalid input and date edge cases
- [x] T14 Lender share sum, HHI, repeat borrower distinct count, small-cell suppression
- [x] T15 Ordered funnel 10/8/6/4/3/2/1; duplicate/out-of-order/future events handled
- [x] T16 Campaign CAC and zero acquisition denominator; correct attribution window
- [x] T17 DuckDB read‐only SELECT works, writes/multi‐statement/catalog/functions rejected; timeout enforced
- [x] T18 Excel/CSV export matches registry; formula injection mitigated; workbook opens
- [x] T19 Power BI export numerators/denominators reconcile; .pbix manual verification unavailable on this PC
- [x] T20 Complaint category/text redaction and competitor source/date validation
- [x] T21 ML train/validation/test separation, no target/post-outcome leakage; pipeline fit train only
- [x] T22 Model artifact hash and schema verified; probability bounded; metrics real, reproducible
- [x] T23 No active model -> 503; unauthorized activation denied; invalid features -> 422
- [x] T24 Clustering insufficient rows and constant features handled; report silhouette/stability
- [x] T25 Forecast chronological backtest and insufficient history; no future data leakage
- [x] T26 Anomaly truth fixture detection and review audit; no automatic deletion
- [x] T27 AI metric response matches actual MongoDB/DuckDB values; ambiguity/no‐data handled
- [x] T28 AI prompt injection, cross-role request, poisoned uploaded content and provider outage; no leaks or changes
- [x] T29 CSRF, XSS, NoSQL/SQL injection, path traversal and malicious export input blocked/escaped
- [x] T30 Secret scan, dependency scan, no secret/raw identifier logs; authorized downloads only
- [x] T31 Worker crash/expired lease/retry/cancel; idempotent publish and report job
- [x] T32 Isolated restore with native MongoDB Database Tools and artifact checksums. The local BSON drill passed.
- [x] T33 Performance test with demo and full profile; record p95, error rate, hardware, limits
- [x] T34 Playwright J-01 analyst import, cleaning, EDA and monthly report verified against uploaded rows
- [x] T35 Playwright J-02 risk model/evidence/validation and role restriction
- [x] T36 Playwright J-03 manager filter/drill/export; consistent values and no raw data
- [x] T37 Playwright J-04 marketing funnel and research; source/date displayed
- [x] T38 Playwright J-05 admin deactivate/retry/audit; denied user access after deactivation
- [x] T39 Responsive, keyboard, chart labels, loading/empty/error states; no dead buttons
- [ ] T40 Fresh clone setup, CI build, migration/restart, core works without AI key. Local Compose passed on 17 December 2026. Hosted CI is pending.

Checked items have local verification within the documented test scope. T28 covers the local metric service. T39 is a navigation and workflow smoke test. Open items may have partial evidence in the test report. Separate smoke tests do not satisfy them.
