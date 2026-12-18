# Local dashboard performance

Measured on 16 December 2026. These are synthetic development workloads on Windows 11 with 12 logical CPUs, 7,832 MiB of RAM, MongoDB 8.3.11 and Python 3.12.14. See [the recorded observations](load-results.json) for snapshot IDs, source counts, query plans, indexes and machine details.

## Method

One disposable authenticated replica, one local Uvicorn process and twenty distinct analyst logins per profile. Each user had a separate HTTP connection pool and cookie jar. Login and seed times are excluded. First requests use cleared in-process application caches. They may still benefit from warm MongoDB and filesystem caches.

For each endpoint the harness runs one warm-up, then five synchronized batches of 20 requests on the same default filters. The timer covers the local HTTP round trip. The test compares every successful response's data to the corresponding first response. An HTTP failure or unequal payload is an error. Times use successful requests. The p95 is the nearest rank at the 95th percentile.

| Profile | Endpoint | First request ms | Warm median ms | Warm p95 ms | Errors / requests |
| --- | --- | ---: | ---: | ---: | ---: |
| Demo | Overview | 44.97 | 83.16 | 139.66 | 0 / 100 |
| Demo | Loans | 699.33 | 94.61 | 110.85 | 0 / 100 |
| Demo | Repayments | 707.68 | 97.63 | 200.80 | 0 / 100 |
| Full | Overview | 650.57 | 107.48 | 167.55 | 0 / 100 |
| Full | Loans | 25,505.44 | 145.11 | 192.12 | 0 / 100 |
| Full | Repayments | 25,172.70 | 163.05 | 200.75 | 0 / 100 |

The demo target is at most 2,000 ms for warm p95 on each endpoint. Both workloads use fixed filters. These runs do not establish performance for concurrent uploads, distinct filter combinations, remote clients, browser rendering or live deployments. Uncached full-profile calculations still take seconds. The local worker does not run in the timing harness.

## Repeatability

The table uses the most recent completed run for each profile. During the preceding full-profile run the workspace connection was interrupted and the recorded first repayment request took 165.38 seconds. The first loan request took 22.38 seconds. The connection loss coincided with that run and its impact on timings is unknown. The repeat used the same source snapshot and returned exactly the same eleven loan metrics. The repeated cold measurements are still substantially slower than warm responses. Each endpoint starts with an independently cleared cache for the first-request test. Navigation in a shared process can reuse the earlier aggregate.

## Scale and limits

- Demo used 99,963 generated rows and 1,200 loans. Seeding took 16.28 seconds. MongoDB reported 292 MiB resident at sampling time. Its data directory contained 242,956,863 bytes.
- Full used 1,589,799 generated rows and 30,000 loans. Seeding took 128.28 seconds. MongoDB reported 404 MiB resident at sampling time. Its data directory contained 711,644,360 bytes.

The four MongoDB explain samples measure version filters on each relevant collection. They do not time the complete join. The application streams records in batches and builds a joined portfolio in memory. The aggregate cache keeps 64 combinations of client, version, cutoff, role and requested filters. Loans and repayments share one response shape. The overview cache holds four snapshot entries. Authentication and current role checks run for every request. Cold dashboard builds serialize within a process. MongoDB memory is a point sample and excludes Python peak memory.

The separate interactive DuckDB preview worker has one thread, a 128 MB memory setting, disabled external access, no temporary spill space and a five-second parent timeout. The HTTP benchmark above does not exercise SQL.

## Repeat locally

From the repository root with the installed Python environment and MongoDB Server, run each command separately.

```sh
python -m scripts.load_check demo
python -m scripts.load_check full
```

The harness uses loopback, private temporary folders and generated accounts. It writes artifacts/load-demo.json or artifacts/load-full.json on success. The full run may take several minutes. Keep the PC awake. The harness does not target the normal demo database.
