# Running application | 0.14

GET and PATCH /api/v1/admin/settings support report_days. Supply an integer from 1 to 90 to change the lifetime of future files. Omitting this field preserves the current policy. GET /api/v1/reports/catalog includes report_days. DELETE /api/v1/reports/{key}/file requires an owner session, its original role, report access and the CSRF token. Missing and foreign items return 404. An unavailable or expired job returns 409. Repeating a completed deletion succeeds without another audit entry.

GET /api/v1/analytics/eda returns ranked_categories with at most 20 source or category records, category_total before truncation, and a categories map for those entries. Complete numeric rows are sampled deterministically up to 5,000. The chart sample excludes identifiers.

GET /api/v1/analytics/customers and GET /api/v1/analytics/lenders support start, end, region, category, lender and an optional snapshot hash. A mismatched snapshot returns 409. The web client supplies the hash from its active dashboard. Responses include the effective dates, filters and dataset version. No funded loans yield an overall count of zero. Check hidden before reading totals, and check the loan count before reading the breakdowns. Manager results may omit small groups. See [cohort definitions](cohorts.md).

GET /api/v1/analytics/eda?dataset=reviewed returns import_version, start and end when accepted rows exist. Use those fields as version, start and end on GET /api/v1/analytics/reviewed/{kind}, where kind is csv or xlsx. The monthly summary includes count, sum, minimum, maximum, date bounds and version. Only an analyst or administrator with import access can download their own current version. An old or foreign version returns 409, an empty period returns 404 and active portfolio filters return 422. Successful exports write an audit entry.

GET /api/v1/health/live checks the API process. GET /api/v1/health/ready requires a successful database ping, an existing storage directory with at least 100 MiB of free space and a worker heartbeat no older than 180 seconds in the local launcher. A starting or stale worker returns 503. The separate test server has no shared heartbeat and reports the worker as unmonitored.

The admin and auditor summary at GET /api/v1/admin/summary includes services and reports_pending. The service checks run on request. A worker timestamp advances only after both local polling operations return without an exception. A long task may temporarily mark the worker stale. A recent heartbeat describes worker activity and does not guarantee that every job succeeded.

API responses carry a generated X-Request-ID. Operational logs in artifacts/local/requests.log and worker.log rotate at 2,000,000 bytes with up to three archives. Request events use route templates and exclude query strings, bodies, headers, account names and raw path parameters. Duration measures time until response headers are ready. The worker log describes poll cycles. For individual job outcomes use authenticated history and audit records.

All routes below use the /api/v1 prefix, session cookies and the existing CSRF header for writes. See [workflow details](assistant-reports.md) and research-openapi.json for exact request fields.

- GET /assistant/options returns eligible examples and the enabled state. POST /assistant/ask accepts question and optional context with period and category. A valid empty result has no rows. Unsupported input returns 422. Rate limiting returns 429.
- GET /reports/catalog returns current report versions for this role. POST /reports accepts type, format, version, filters and request_id. The response is 202. Reuse the same request_id only for an identical request.
- GET /reports?page=1 returns private job history. POST /reports/{key}/cancel and POST /reports/{key}/retry use the existing job ID. GET /reports/{key}/download requires a ready, unexpired, verified file.
- GET /reports/schedules?page=1 and POST /reports/schedules list and create schedules. PATCH /reports/schedules/{key} requires revision, enabled, first, clock and cadence. DELETE /reports/schedules/{key}?revision=1 retires the schedule. Stale revisions return 409.

Analyst and admin may read GET /api/v1/advanced/{kind} with segments, forecast, anomalies or bank. Anomalies accept page starting at 1, ten rows per page, and status of All, Open, Reviewed or False positive. GET /api/v1/advanced/{kind}/export?version=... returns CSV tables inside a ZIP. Export uses the current complete report, independent of pagination. Mismatched versions return 409.

POST /api/v1/anomalies/{key}/review requires session CSRF, the current revision, a reason between 3 and 350 characters and a status of Reviewed or False positive. Unknown alerts return 404. Earlier revisions return 409. Reviews never modify repayments. Unavailable bank files or inconsistent hashes return 503.

# Running application | 0.7

Under /api/v1/marketing, admin, analyst and marketing can read GET /overview and /export. Pass start, end, source (all, email, search, social) and mature. The active snapshot supplies as_of. The overview combines engagement, funnel and campaigns in one response. GET /complaints and /complaints/export take start, end and product. ZIP files contain aggregate CSVs.

GET /evidence and /evidence/export list research and provide source CSVs. Marketing and admin can POST /evidence or PUT and DELETE /evidence/{key}/{revision}. DELETE retires a record. A stale revision returns 409. POST /findings accepts version, filters, observed, limitation, hypothesis, recommendation and verification. GET /findings returns the author's submissions, all submissions for admins, and only approved items for managers. POST /findings/{key}/approve requires a different administrator from the author. Writes require the session CSRF token. See docs/marketing.md for semantics and docs/research-openapi.json for schemas.

# Running application | 0.6

All routes use /api/v1. GET /admin/summary, /admin/audit and /admin/audit.csv require audit permission. The event list accepts action, page and size. CSV contains at most the latest 5,000 matching events. There are no edit or delete endpoints for audit records. The local MongoDB runtime still has database write access. This is not tamper-proof archival storage.

Admin management permission is required for GET /admin/roles, GET or POST /admin/users, PATCH /admin/users/{address}, GET /admin/jobs, POST /admin/jobs/{job_id}/{action} and GET or PATCH /admin/settings. User and job lists accept page and size. Use q for user search or status for jobs. Access updates include the previous role and active state for conflict detection. The session and upload limits apply to new sign-ins and uploads. Changes require CSRF, as does POST /auth/change-password with current and new.

GET /analytics/brief/{kind} accepts csv or xlsx and the same date and category filters as the loan dashboard. Pass the displayed snapshot identifier as the snapshot query parameter. Access requires portfolio permission. The summary contains aggregates only. The machine-readable OpenAPI file is regenerated with these routes.

# Running application | 0.5

Under /api/v1/sql, GET /catalog returns schema, 12 examples and the active version. POST /execute and POST /export accept sql and version. GET /saved lists the signed-in user's queries. POST /saved adds name to the query body and validates by execution before saving. DELETE /saved/{key} removes only an owned entry. Writes require the session CSRF header. Current roles with import permission are admin and analyst.

The API materializes a synthetic snapshot in a temporary local DuckDB database. It includes approved portfolio tables, aggregated borrower counts by region and session conversions by channel. It excludes credentials, private uploads and raw credit research. Query workers receive a restricted environment with no MongoDB credentials. Each opens the file read-only. The API admits at most two concurrent workers. Each has a 15-second startup deadline to load Python and DuckDB. The parent sends SQL only after the worker signals readiness. Query execution and result delivery have a separate five-second deadline. Snapshot setup runs separately. Responses contain up to 1,000 rows, 40 columns and approximately 1 MiB. Audit events record hashes and status rather than query text. Explicitly saved queries include SQL text in the local application database.

The worker validates one supported SELECT or nonrecursive CTE using the DuckDB parser and allowlists. External access and extension auto-loading are disabled. The memory limit of 128 MB applies to DuckDB-managed memory. This is a local educational demo. Process controls do not constitute an OS sandbox. SQLGlot integration, a restricted OS identity, and host-level resource and network isolation remain open before use with untrusted users.

# Running application | 0.4

Under /api/v1 use GET /models for the local evaluation and activation state. GET /models/{version}/card downloads the model card. POST /models/{version}/activate requires a demo admin, reviewed=true and card_sha256. POST /risk/predict takes family UCI-CC, model_id, the 19 integer features and optional low/high cutoffs. A missing or inactive model gives 503. Both POST requests require a session and CSRF token.

GET /reports/portfolio/xlsx and /reports/portfolio/zip provide authorized finance workbook and CSV exports for import-enabled roles. They use the loan endpoint filters. Upload accepts a mapping field with six source names in canonical order.

# Running application | 0.3

See [generated OpenAPI](research-openapi.json) for the routes in this build. Use the session cookie and X-CSRF-Token from login for subsequent writes. Under /api/v1 the portfolio endpoint is GET /analytics/loans. GET /analytics/repayments returns the same snapshot. Filters are start, end, category, region and lender. GET /metrics/registry provides definitions. GET /analytics/export/{kind} uses the same filters for csv and xlsx. GET /analytics/eda adds dataset, column, bins and method. POST /tools/emi calculates the schedule and POST /tools/emi/{kind} downloads it.

# Application interface design

Prefix /api/v1. Dates use ISO 8601, money travels as decimal strings. Return data with meta.request_id and snapshot context, or error with code, message, field_errors and request_id. Reject unscoped access by default. Lists default to 25 rows and cap at 100. Accepted work returns a job ID with 202. The future business routes below are contract notes from pages 27–28, not running services.

- POST /auth/login email,password -> opaque session cookie; generic invalid credentials; rate limit
- POST /auth/logout revoke session; 204
- GET /auth/me current user, roles, permission codes
- POST /auth/change-password current,new -> revoke other sessions; authenticated
- GET /datasets scoped metadata; pagination, source, status filter
- POST /datasets/import multipart file + dataset type/mapping; analyst -> 202 job_id
- GET /datasets/{id}/versions authorized immutable versions and lineage
- GET /versions/{id}/profile stats, rule summary; analyst/risk scoped
- GET /versions/{id}/issues severity/rule/status filters; safe row previews
- POST /versions/{id}/recipes typed rules and options -> recipe_id; analyst
- POST /recipes/{id}/preview recipe -> 202 preview job; analyst
- POST /recipes/{id}/approve preview hash, reason -> approved; authorized reviewer
- POST /recipes/{id}/publish idempotency key -> 202; approved recipe only
- GET /jobs/{id} status, progress, safe_error; authorized owner/admin
- POST /jobs/{id}/retry retry eligible failed job; owner with permission/admin
- POST /jobs/{id}/cancel cooperative cancellation for queued/running job; owner/admin
- GET /health/live simple process liveness; no secrets
- GET /health/ready database and storage readiness; safe status; 503 on failure Example async result: {data:{job_id:"uuid",status:"queued"},meta:{request_id:"uuid"}}. Poll job endpoint every 2-5 seconds with backoff; stop at terminal state. Repeated import with same checksum/recipe returns existing job or 409 with reference; no duplicate rows. 
- GET /metrics/registry visible metric ids, definitions, allowed dimensions
- GET /analytics/overview version_id,start,end,category,region,lender -> cards/trends, scoped roles
- GET /analytics/loans filters -> applications, disbursal, decision latency
- GET /analytics/repayments filters,as_of -> DPD bands, dues/collection, vintage
- GET /analytics/customers filters -> aggregate segments; analyst/manager scoped
- GET /analytics/lenders filters -> funding shares/HHI; scoped
- POST /analytics/eda version,columns,plot,filters -> summary/chart; analyst/risk
- POST /tools/emi principal,annual_rate_pct,months,income?,existing_debt?,start_date -> schedule + summary
- GET /models use_case,status -> actual metrics, cards, provenance
- POST /models/{id}/activate approved model only; admin; audit
- POST /risk/predict model_id,validated features -> probability,band,explanation; risk/analyst scoped
- GET /advanced/{kind} forecast,segments,anomalies -> versioned outputs; permitted analyst
- POST /anomalies/{id}/review status,reason; analyst; audit
- GET /marketing/web cohort filters -> visitors,sessions,channels
- GET /marketing/funnel cohort dates,source,as_of -> ordered stage counts/rates
- GET /marketing/campaigns campaign/date filters -> counts,spend,CAC
- GET /research/complaints filters -> aggregate categories, safe terms
- GET,POST /competitors list / create (marketing writes)
- POST /competitors/{id}/observations source, date, metric, units, value; marketing
- GET,POST /insights list / create evidence-backed finding
- POST /sql/execute query,version -> columns,rows,truncated,duration; analyst scope
- GET,POST /sql/saved list / save user-scoped queries
- POST /assistant/ask question,context -> answer,evidence,limitations; permitted roles
- POST /reports type,version,filters,format -> 202 job_id
- GET /reports, GET authorized list and streamed artifact /reports/{id}/download
- GET,POST /reports/schedules list/create cadence; authorized owner PATCH/DELETE on owned saved queries/schedules and competitor retirement follow same access checks; preserve audit history. Admin endpoints /admin/users, /admin/roles, /admin/audit, /admin/jobs, /admin/settings support paginated lists and explicitly permitted mutations (deactivate user, assign role, toggle assistant, configure limits). All writes require CSRF protection for cookie auth and audit. No endpoint silently changes raw records. Add necessary typed subsidiary endpoints with documentation and tests, not undocumented direct DB actions.
