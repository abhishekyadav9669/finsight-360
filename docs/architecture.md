# Architecture decision 001 · One offline portfolio application

The analyst needs a traceable path from an upload to a report. A manager needs a reconciled summary. The risk role needs separate evidence for historical research. Marketing sees campaign aggregates, auditors read immutable history and admins control activation. No live lending or external customer lookup.

## HLD

Browser → React/TypeScript → FastAPI modular monolith → PyMongo → authenticated MongoDB replica set. The local Python worker handles imports and reports with expiring leases. Model training is an explicit offline script. Versioned files use a local private directory. Docker Compose will start db, db-init, migrate, API, worker and proxy in dependency order. No cloud account required for core metrics.

## ERD

```mermaid
erDiagram
  CUSTOMER ||--o{ APPLICATION : submits
  PRODUCT ||--o{ APPLICATION : describes
  APPLICATION ||--o| LOAN : funds
  LENDER ||--o{ LOAN : issues
  LOAN ||--|{ INSTALLMENT : schedules
  INSTALLMENT ||--o{ PAYMENT : receives
  CAMPAIGN o|--o{ SESSION : attributes
  SESSION ||--o{ EVENT : records
  DATASET ||--o{ VERSION : tracks
  VERSION ||--o{ SNAPSHOT : publishes
```

## LLD and boundaries

Use version-scoped external IDs, UUID references and Decimal128 amounts. app owns users, sessions, permissions, file versions, jobs and audit. finance stores synthetic loans. marketing owns events. research holds public studies. analytics publishes approved facts. No joins between research and demo identities.

1. Verify session, permission and object scope before every handler. Generate a unique request ID.
2. Stream validated imports into private staging. Hash original bytes and enforce unique scope plus checksum. Preview recipe and quarantine rejected rows.
3. Validate cross-collection IDs, dates and payment allocations before switching an active pointer in a transaction. A failed job retains the previous pointer. Retry with an idempotency key and a worker lease token.
4. Dashboard metrics use one snapshot, cutoff and denominator. DuckDB reads only derived scoped snapshots. The isolated query process has no database credentials.
5. The local assistant uses approved aggregate metrics and is enabled by default. Administrators can pause it. No external provider is connected.
6. Reconcile with Python, SQL, exports and BI. T32 must restore into a separate database before final release.

## Build order

G0 design and executable research audit → G1 seed, validation, import and publish → G2 metrics and finance → G3 risk and BI → G4 V1 release → G5 V2 workflows → G6 advanced models and AI → G7 fresh install, recovery, performance and handoff.
