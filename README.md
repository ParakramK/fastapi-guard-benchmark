# fastapi-guard 8.1.3 performance benchmark

Reproducible single-host benchmark of [`fastapi-guard`](https://github.com/rennf93/fastapi-guard)
v8.1.3 (which delegates the security work to `guard-core` 4.4.0) against plain
FastAPI. It measures what the security middleware costs under HTTP load for:

- minimal Guard setup,
- IP blacklist/ban checks,
- Redis-backed rate limiting,
- selective penetration detection,
- all of the above combined,
- the same combined config through `PureASGISecurityMiddleware`.

The brief technical summary is in [SUMMARY.md](SUMMARY.md); the full analysis,
numbers, charts, production recommendation and source findings are in
[REPORT.md](REPORT.md).

## Headline result

Read [SUMMARY.md](SUMMARY.md) or [REPORT.md](REPORT.md) for the measured tables.
In short: minimal Guard middleware already costs ~0.28 ms CPU and a large share
of single-worker throughput; Redis rate limiting adds two round trips per
request; penetration detection is expensive per request, scales with body size
and caps a DB-backed worker near 100 RPS; PostgreSQL latency masks part of the
relative cost at low concurrency and Guard amplifies queueing at saturation.
Details and caveats are in the report.

## Project layout

```
benchmark/
  apps/common.py     shared FastAPI app, identical endpoints for A-G
  apps/server.py     uvicorn entrypoint (BENCH_CONFIG selects the config)
  configs.py         explicit SecurityConfig definitions for B-G
  payloads.py        deterministic payloads (also written to k6/payloads/)
  monitoring.py      event-loop lag sampler (writes JSON lines to BENCH_LAG_FILE)
  runner.py          orchestrates isolated servers, k6, psutil, Redis stats per run
  analysis.py        isolated raw JSON -> results/aggregated/*.csv + summary.json
  charts.py          isolated results/charts/*.png
  tables.py          isolated Markdown tables -> results/aggregated/tables.md
  db/
    models.py        SQLAlchemy 2.x models: users, products, orders
    dataset.py       deterministic 2k users / 1k products / 50k orders seed
    database.py      async engine, pool settings, SQL/pool-wait metrics recorder
    app.py           PostgreSQL endpoints + internal metrics endpoints
    server.py        uvicorn entrypoint (BENCH_CONFIG selects the config)
  db_runner.py       PostgreSQL benchmark orchestration and PG/cgroup sampling
  db_analysis.py     DB raw JSON -> results/db/aggregated/*.csv + summary.json
  db_tables.py       DB Markdown tables -> results/db/aggregated/tables.md
  db_charts.py       DB charts -> results/charts/db_*.png
k6/
  workload.js        isolated-app scenario (MODE=normal|legit_text|malicious)
  db_workload.js     PostgreSQL endpoint scenarios (ENDPOINT=...)
  payloads/          JSON payload files opened by workload.js
scripts/
  launch.py          launch one config: --config A .. G [--app isolated|db]
  resilience.py      functional matrix, multi-worker state, Redis outage checks
  ablation.py        in-process penetration-detection diagnostic ablation
  init_db.py         reproducible PostgreSQL schema + dataset seed (--reset)
results/
  raw/               isolated runs: meta.json, k6_summary.json,
                     warmup_summary.json, lag.jsonl, server/k6 logs
  aggregated/        isolated CSVs and tables.md
  charts/            isolated and DB PNG charts referenced by REPORT.md
  checks.json        functional / outage check output (after resilience.py)
  ablation.json      diagnostic ablation output
  summary.json       aggregated JSON used by chart/table scripts
  db/
    raw/             DB runs per suite/config/endpoint/concurrency/repeat
    aggregated/      DB raw_runs.csv, aggregate.csv, comparison_vs_A.csv, tables.md
    summary.json     aggregated DB JSON used by chart/table scripts
```

## Environment used for the recorded results

| Component | Version / value |
|---|---|
| Hardware | Apple M5, 10 CPU cores, 16 GB RAM |
| OS | macOS 27.3.1 (build 26C91) |
| Python | CPython 3.13.12 via `uv` 0.11.31 |
| FastAPI / Starlette / Pydantic | 0.168.5 / 1.11.2 / 2.14.4 |
| Uvicorn / httptools | 0.58.0 / 0.9.0, `--loop asyncio`, `--http httptools` |
| fastapi-guard / guard-core | 8.1.3 / 4.4.0 |
| SQLAlchemy / asyncpg / greenlet | 2.1.10 / 0.32.0 / 3.5.6 |
| redis-py | 8.2.1 |
| Redis | 7.4.12 (`redis:7-alpine` in Docker 29.8.2), no persistence |
| PostgreSQL | 18.x (`postgres:18-alpine` in Docker 29.8.2), `pg_stat_statements`, port 6391 |
| k6 | v2.4.0 (pinned GitHub release binary) |
| Load host | Same machine as the app, Redis and PostgreSQL |

Redis runs in a Docker container published to `127.0.0.1:6390`. The
container uses `--save "" --appendonly no` so every run starts from an empty
dataset and the setup is deterministic. OrbStack/Docker port forwarding adds
roughly 0.17 ms to a blocking client round trip compared with a native
localhost socket; see the limitations section of the report. The benchmark
uses a single Uvicorn worker unless a check explicitly says otherwise.

For the PostgreSQL extension, `benchmark/db/database.py` builds one async
SQLAlchemy engine per process with `pool_size=10`, `max_overflow=10`,
`pool_timeout=30` and `pool_pre_ping=False` (identical for every variant).
PostgreSQL runs in `guard-bench-postgres` on `127.0.0.1:6391` with
`pg_stat_statements` preloaded and `max_connections=200`.

The app listens on `127.0.0.1:8090` (checks use `8091`). Port 8000 is avoided
because unrelated local dev proxies commonly occupy it.

## Setup

```bash
# 1. Python dependencies (creates .venv, installs from uv.lock)
uv sync

# 2. Generate k6 payload files from the same Python payloads
uv run python -m benchmark.payloads

# 3. Redis 7.4 local instance on 127.0.0.1:6390
docker rm -f guard-bench-redis >/dev/null 2>&1 || true
docker run -d --name guard-bench-redis -p 127.0.0.1:6390:6379 \
  redis:7-alpine redis-server --save "" --appendonly no --port 6379

# 4. PostgreSQL 18 local instance on 127.0.0.1:6391 (no volume, fresh data dir)
docker rm -f guard-bench-postgres >/dev/null 2>&1 || true
docker run -d --name guard-bench-postgres \
  -e POSTGRES_USER=bench -e POSTGRES_PASSWORD=bench -e POSTGRES_DB=bench \
  -p 127.0.0.1:6391:5432 postgres:18-alpine \
  postgres -c shared_preload_libraries=pg_stat_statements \
           -c pg_stat_statements.track=all -c max_connections=200
until docker exec guard-bench-postgres pg_isready -U bench -d bench >/dev/null 2>&1; do
  sleep 0.5
done

# 5. Create the schema and deterministic dataset (2,000 users, 1,000 products,
#    50,000 orders); --reset drops and reseeds
uv run python scripts/init_db.py --reset

# 6. k6 v2.4.0 (macOS arm64 binary used for the recorded run)
mkdir -p tools/bin
curl -sL -o /tmp/k6.zip \
  https://github.com/grafana/k6/releases/download/v2.4.0/k6-v2.4.0-macos-arm64.zip
unzip -o -q /tmp/k6.zip
cp k6-v2.4.0-macos-arm64/k6 tools/bin/k6
chmod +x tools/bin/k6
tools/bin/k6 version
```

For other platforms download the matching k6 v2.4.0 asset from the same
release. `tools/bin/k6` is git-ignored.

## Configurations A-G

All endpoints, payloads, Python/FastAPI/Uvicorn versions and worker counts are
identical across configs. Guard configs share this explicit baseline in
`benchmark/configs.py` instead of relying on defaults:

- `enable_agent=False`, `enable_dynamic_rules=False` (no hosted Guard agent or
  dynamic rules; telemetry/metrics event paths are no-ops),
- `log_request_level=None`, `log_suspicious_level=None` (no per-request or
  blocked-request log formatting inside measured runs; defaults are `None` and
  `"WARNING"`),
- `security_headers={"enabled": False}` (the default enables security response
  headers; disabled here to isolate request-screening cost),
- `auto_ban_threshold=1_000_000` (keeps a malicious load run from turning into a
  ban of the single client IP mid-run; the ban lookup still runs on every
  request).

Everything not listed remains at the upstream 8.1.3 / guard-core 4.4.0 default
(`fail_secure=True`, `passive_mode=False`, `lazy_init=True`, `enforce_https=False`,
`enable_cors=False`, `detection_scan_body=True`, detection budgets 262144 bytes /
512 values / 65536 chars / 10000 semantic chars, semantic threshold 0.7,
anomaly threshold 3.0, minimum 30 samples, and so on).

| ID | Middleware | Settings on top of the shared baseline |
|---|---|---|
| A | none | plain FastAPI |
| B | `SecurityMiddleware` | `enable_redis=False`, `enable_ip_banning=False`, `enable_rate_limiting=False`, `enable_penetration_detection=False` |
| C | `SecurityMiddleware` | B + `enable_ip_banning=True`, `blacklist=["203.0.113.0/24", "198.51.100.0/24"]` |
| D | `SecurityMiddleware` | B + `enable_redis=True`, `redis_url=env BENCH_REDIS_URL`, `redis_prefix="guard_bench:"`, `enable_rate_limiting=True`, `rate_limit=1_000_000`, `rate_limit_window=60`, `redis_fail_open=False` |
| E | `SecurityMiddleware` | B + `enable_ip_banning=True`, `enable_penetration_detection=True`, `enabled_detection_categories={sqli, xss, cmd_injection, path_traversal, dir_traversal, file_inclusion, ssrf}` (7 of 19 categories, 71 of 157 built-in patterns) |
| F | `SecurityMiddleware` | B + C's blacklist/ban settings + D's Redis rate limit settings + E's detection settings |
| G | `PureASGISecurityMiddleware` | exact same `SecurityConfig` as F |

Notes that matter for interpreting D/F/G:

- The rate limit is raised to 1,000,000 requests per 60 s for the normal
  throughput runs so that the limiter admits traffic; otherwise a 10/60 s
  default would return 429 after the first ten requests. The rejection suite
  sets `BENCH_RATE_LIMIT=5` instead.
- `enable_ip_banning` controls automatic banning; it does not gate the
  per-request banned-IP lookup. With Redis enabled, `IpSecurityCheck` calls
  `IPBanManager.is_ip_banned()` on every request, which performs
  `GET guard_bench:banned_ips:<ip>` in Redis even in D where
  `enable_ip_banning=False`. That is why D makes two Redis round trips per
  request (one `EVALSHA` for the limiter, one `GET` for the ban lookup). The
  measured `cmdstats` confirm this.
- `log_suspicious_level=None` is a benchmark baseline choice, not a Guard
  default. It removes log formatting and file I/O from rejection suites so
  that 400/403/429 runs measure screening cost; production deployments that
  want audit logs will pay additional logging cost on blocked requests.
- Rejection variants are enabled with environment overrides recorded in each
  run's `meta.json`: `BENCH_DENY_CLIENT=1` adds `127.0.0.0/8` to C's
  blacklist; `BENCH_RATE_LIMIT=5` for D; `BENCH_REDIS_FAIL_OPEN=1` for the
  fail-open checks.

## Workloads

`k6/workload.js` uses a constant-VU scenario (`VUS`, `DURATION`). Each
iteration sends exactly one request. Response bodies are discarded to keep
the load generator from dominating CPU. `MODE` selects:

- `normal`: repeating deterministic cycle of 10 requests:
  2 x `GET /health`, 3 x `GET /api/data` (6 KB JSON response),
  3 x `POST /api/data` (168 B JSON), 2 x `POST /api/large` (45,344 B JSON with
  240 line items). Weights: health 20%, GET data 30%, small POST 30%, large
  POST 20%.
- `legit_text`: `POST /api/data` with ordinary business prose (~386 B) that
  contains words such as "select", "update", "drop", "script", "template",
  "from" and "where" — no SQL, markup, shell syntax or traversal. It checks
  false-positive behaviour and cost on signature-adjacent legitimate text.
- `malicious`: `POST /api/data` with a short payload containing
  `' OR 1=1 --`, `<script>alert(1)</script>` and path traversal/command
  strings. Expected: 400 in E/F/G, 200 in A-D.

The mixed normal workload deliberately includes a moderately large JSON body
so that body inspection is exercised. Per-endpoint latency and counts are
recorded for all six request kinds.

## Benchmark protocol

For every run (`benchmark/runner.py`):

1. Flush Redis and reset Redis command/latency stats when the config uses
   Redis.
2. Start Uvicorn with `scripts/launch.py --workers 1 --no-access-log
   --no-proxy-headers --loop asyncio --http httptools`.
3. Warm-up: run k6 at the target concurrency for 4 s; discard results. Then
   flush Redis / reset stats again so the measured rate-limit bucket is empty.
4. Measured: run k6 at the same concurrency for 8 s. Record the k6 summary,
   app-process-tree CPU seconds and RSS (psutil, 10 Hz sampling), k6 CPU via
   `getrusage(RUSAGE_CHILDREN)`, event-loop lag from the in-app 20 ms sampler,
   and Redis command counts / latency percentiles / CPU / memory before and
   after the window.
5. Stop the app process tree and write `results/raw/<suite>/<config>/c<N>_r<R>/`.

Suites and coverage:

| Suite | Configs | Concurrency levels | Repeats | Purpose |
|---|---|---|---|---|
| `normal` | A-G | 1, 10, 50, 100, 250 | 3 | main throughput/latency/CPU/memory comparison |
| `rejected_ip` | C (`BENCH_DENY_CLIENT=1`) | all 5 | 3 | blacklisted client, expected 403 on every request |
| `rejected_ratelimit` | D (`BENCH_RATE_LIMIT=5`) | all 5 | 3 | Redis limiter, expected 5 x 200 then 429 |
| `rejected_malicious` | E, F, G (all 5 levels), A (10, 100) | 1-250 | 3 | malicious payload, expected 400 in Guard configs |
| `legit_text` | A, E, F, G | 10, 100 | 3 | legitimate prose with trigger-adjacent words |

Run order is shuffled deterministically within each suite and concurrency
level so slow thermal drift does not align with one config; every metric is
reported as the median of the three repeats with min/max spread retained in
`results/aggregated/aggregate.csv`.

### Metric definitions

- **RPS**: k6 `http_reqs.rate` = completed HTTP requests / active k6 test
  duration, including graceful-stop time for in-flight requests. This is
  total request throughput (not middleware-only throughput).
- **Latency**: k6 `http_req_duration` percentiles (avg, p50, p90, p95, p99,
  max) in milliseconds, measured client-side from the load generator. It is
  total request latency, including queueing when a config saturates the single
  worker.
- **Incremental CPU µs/request**: `(config app CPU seconds / requests) - (A
  app CPU seconds / requests)`, derived from the sum of user+system CPU of the
  app process tree divided by completed requests. App CPU % is normalized by
  the k6 active duration; 100% = one fully busy core (one Uvicorn worker).
- **Redis ops/request**: `(cmdstat_evalsha calls + cmdstat_get calls) /
  requests`. Redis latency percentiles are Redis's own `INFO latencystats`
  after `CONFIG RESETSTAT` immediately before the measured window; `usec` per
  call is from `INFO commandstats`. Redis CPU is Redis's own CPU-time delta
  over the measured window.
- **Event-loop lag**: in-app asyncio sampler waking every 20 ms; lag is
  `actual wake time - deadline`; reported mean/p95/max over the measured
  window's 1-second buckets.
- **Reliability flags** in `aggregate.csv`: `app_cpu_saturated_1core`
  (median app CPU >= 90% of one core), `repeat_variance_high` (RPS spread
  > 10% or p95 spread > 15% when p95 > 0.1 ms), `k6_using_gt_half_machine`
  (k6 CPU >= 500% of one core, i.e. > half of this 10-core machine),
  `event_loop_lag_high` (mean lag > 10 ms),
  `latency_right_censored_by_graceful_stop` (k6 dropped in-flight iterations
  at the 30 s graceful-stop limit; latency percentiles are lower bounds),
  `measured_window_extended_by_graceful_stop` (effective measured window
  exceeded the configured duration by > 5 s), `workload_kinds_censored` (a
  normal-workload repeat completed no requests of one of the four request
  kinds, e.g. large-body requests cancelled at graceful stop),
  `server_error_responses_observed` (median 500 count > 0),
  `non_http_requests_observed` (client connection resets/errors) and
  `no_requests`.
- **DB reliability flags** in `results/db/aggregated/aggregate.csv` add
  `pool_wait_high` (p95 pool wait > 5 ms), `postgres_cpu_high`
  (>= 600% of one core, i.e. >= 6 of 10 cores), `db_errors_observed`
  (in-app DB exceptions or pool timeouts), `rate_limited_requests_observed`
  (429s), `postgres_metric_collection_error`, plus the shared flags above.
  `shortcut: thresholds are heuristics for flagging, not pass/fail gates; revisit when running on a different core count or pool size.`

## Running

Launch one config for manual experiments (the launch script sets
`BENCH_CONFIG` and runs Uvicorn in the foreground):

```bash
uv run python scripts/launch.py --config F --port 8090
```

Run k6 directly in another shell:

```bash
cd k6
BASE_URL=http://127.0.0.1:8090 MODE=normal VUS=10 DURATION=8s ../tools/bin/k6 run workload.js
```

Run the benchmark suites (resumable; existing `meta.json` runs are skipped
unless `--force`):

```bash
# Everything (210 runs; ~1 hour on the recorded machine)
uv run python -m benchmark.runner --suite all --port 8090 --force

# One suite / subset
uv run python -m benchmark.runner --suite normal --configs A,F --concurrencies 10,100 --repeats 3 --force
```

Aggregate raw results and regenerate charts:

```bash
uv run python -m benchmark.analysis
uv run python -m benchmark.charts
```

Functional, multi-worker and Redis-outage checks (stops and restarts the
`guard-bench-redis` Docker container, leaves it running afterwards):

```bash
uv run python scripts/resilience.py
```

## PostgreSQL-backed benchmark

The extension uses the same Guard configurations A-G (the DB scenarios run
A, B, D, E, F and G; C is IP-filter-only and not part of the requested DB
matrix) on a realistic SQLAlchemy 2.x async app. Every variant shares the same
PostgreSQL instance, schema, indexes, deterministic dataset, async engine and
pool settings.

Endpoints (`benchmark/db/app.py`) use `AsyncSession` and bound parameters:

| Endpoint | SQL work per request |
|---|---|
| `GET /db/users/{id}` | 1 query: user by primary key |
| `GET /db/products?limit=20&offset=...` | 1 paginated query, `COUNT(*) OVER()` for total |
| `GET /db/orders/{id}` | 1 query joining orders → users and products |
| `POST /db/orders` | transaction: validate user, read product price, insert order |
| `GET /db/dashboard` | 3 queries: active-user count, revenue by category for June 2025 (the last 30 seeded days), 10 recent orders |

Schema: `users` (2,000; PK, unique email, index on `is_active`), `products`
(1,000; PK, unique sku, checks, index on `category`), `orders` (50,000
baseline; PK, FKs, checks, indexes on `user_id`, `product_id`, `created_at`).
Order dates span 2025-01-01..2025-06-30. Before every run, orders above the
baseline id and the sequence are reset, so each run starts from exactly 50,000
orders; `POST /db/orders` rows are inserted with id > 50,000 and cleaned up
after the run. Dataset generation is deterministic (`random.Random(20261226)`)
in `benchmark/db/dataset.py`.

Workloads: `k6/db_workload.js` sends one endpoint per run with deterministic
valid IDs/offsets derived from `__VU` and `__ITER` (users 1..2000, orders
1..50000, product offsets 0..980, order user/product/quantity combinations),
so every config receives the same query shapes and distributions.

Measurements added per run in `results/db/raw/.../meta.json`:

- k6 total request latency (avg/p50/p90/p95/p99/max), RPS, status mix, k6 CPU,
  app process-tree CPU/RSS, event-loop lag (same definitions as above);
- **SQLAlchemy-observed SQL time**: per-request total and per-statement
  duration around DBAPI cursor execution (`before_cursor_execute` /
  `after_cursor_execute`), including app↔PostgreSQL round-trip/asyncpg wait;
- **PostgreSQL execution time**: `pg_stat_statements` `total_exec_time` and
  calls for the benchmark statements, reset after warm-up, reported as total
  ms per request and mean ms per call (server-side execution, no network wait);
- **connection pool wait**: time inside `await engine.connect()` for each
  request, plus pool checked-out/size at the metrics snapshot;
- **active/idle connections**: 10 Hz samples of `pg_stat_activity` filtered to
  `application_name='bench_app'` (mean/max active, idle, idle-in-transaction,
  total);
- **PostgreSQL CPU/memory**: container cgroup CPU time delta and 5 Hz cgroup
  memory samples via one `docker exec` stream (CPU is % of one core; >100%
  means multiple PostgreSQL backends busy on different cores; memory is the
  container cgroup value, which includes page cache);
- **DB errors/timeouts**: k6 non-200 statuses, in-app SQLAlchemy/DBAPI
  exception counts and pool-checkout `TimeoutError` counts;
- **Redis**: same command counts, ops/request, latency percentiles, CPU,
  memory and connection metrics as the isolated benchmark for D/F/G.

Run it:

```bash
# Main DB suite: A, B, D, E, F, G x 5 endpoints x 3 concurrency levels x 3 repeats
uv run python -m benchmark.db_runner --suite db_main \
  --endpoints users,products,orders_get,orders_post,dashboard \
  --concurrencies 1,10,20 --repeats 3 --warmup 4 --duration 8 \
  --workers 1 --port 8090 --force

# Separate saturation test (same single worker, high concurrency, representative configs)
uv run python -m benchmark.db_runner --suite db_saturation \
  --configs A,E,F --endpoints users,dashboard --concurrencies 100 \
  --repeats 3 --warmup 4 --duration 8 --port 8090 --force

uv run python -m benchmark.db_analysis
uv run python -m benchmark.db_tables
uv run python -m benchmark.db_charts
```

`--suite db_main` is the isolated-middleware-overhead DB scenario; its chosen
concurrency levels (1, 10, 20 VUs) keep pool wait negligible and PostgreSQL
well below saturation (probed before the run), while still covering the point
where the single Uvicorn worker's event loop saturates for the fastest
endpoints. `--suite db_saturation` deliberately pushes the same app, pool and
database into resource pressure (100 VUs on `users` and `dashboard` for plain
FastAPI, penetration-only E and full F) and is reported separately and never
mixed into the main overhead comparison. DB runs use one Uvicorn worker because the SQL/pool/error recorder
is per-process; `--workers` other than 1 is rejected for DB runs.

Manual launch:

```bash
uv run python scripts/launch.py --config F --app db --port 8090
cd k6 && BASE_URL=http://127.0.0.1:8090 ENDPOINT=dashboard VUS=10 DURATION=8s ../tools/bin/k6 run db_workload.js
```

## Reproducibility notes and limitations

- Results are specific to the hardware/software listed above; do not compare
  them across machines.
- Redis is in a local Docker container. The app↔Redis round trip includes
  container port-forwarding overhead; Redis-side latency numbers are measured
  inside Redis and are not affected by that forwarding. A native Redis on the
  same host or a separate Redis host will change the size of D/F/G's Redis
  increment.
- All Guard configs measure the same Python 3.13 single-worker asyncio server.
  A single Uvicorn worker saturates one core well before the 10-core machine is
  busy, so high-concurrency latencies mostly express queueing in front of that
  core. The load generator's CPU is recorded to show it is not the bottleneck.
- k6 runs with a 30 s graceful stop. For penetration-detection configs at high
  concurrency the large-body requests can keep VUs busy long enough to hit
  that limit; those runs carry
  `latency_right_censored_by_graceful_stop` and their p99 values are lower
  bounds. Throughput is still computed over the full k6 run duration.
- `POST /api/large` is 45 KB of ordinary JSON. The normal workload puts 20% of
  requests on it; a production API with mostly small payloads and no
  large-body routes will see a smaller blended penalty, and per-endpoint
  numbers in `results/aggregated/per_endpoint.csv` show both cases.
- No Guard source code was modified. `uv.lock` pins Python dependencies and
  the k6 binary is pinned to v2.4.0 for the recorded run.
