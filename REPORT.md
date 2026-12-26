# fastapi-guard v8.1.3: performance benchmark report

**Scope:** measure the real cost of `fastapi-guard` 8.1.3 on a FastAPI JSON
service and on a realistic PostgreSQL-backed FastAPI service, using its
installed `guard-core` 4.4.0 internals rather than README claims. Configs
A-G, mixed normal traffic, malicious and legitimate-text payloads, all
concurrency levels, Redis outage and multi-worker behaviour, SQLAlchemy 2.x
async/asyncpg endpoints with identical SQL workloads, DB pool/PG utilisation,
and an evidence-based production recommendation.

Machine-readable results are in `results/` (isolated `raw/`, `aggregated/`
CSVs, `summary.json`, `ablation.json`, `checks.json`; PostgreSQL extension in
`results/db/`); charts are in `results/charts/`. Setup and commands are in
[README.md](README.md).

---

## 1. Executive summary

Two benchmarks were run on the same host (Apple M5, 10 cores, 16 GB, single
Uvicorn worker, asyncio loop): an isolated JSON API (210 runs) and an identical
PostgreSQL-backed FastAPI app using SQLAlchemy 2.x async + asyncpg (270 main
runs + 18 saturation runs). No Guard source was modified.

**A. Isolated middleware overhead (section 6)**

- **Minimal Guard is not free.** B and C cut mixed-workload throughput by
  55.8-56.6% at 1 VU and 66.4-67.4% at 10 VUs versus plain FastAPI, at about
  +276 us CPU per request (B 440 us vs A 163 us at 1 VU). C is within noise of
  B.
- **Redis rate limiting adds two Redis round trips per request.** D issues
  `GET` + `EVALSHA` (2.00 ops/request measured in Redis), dropping to
  827 RPS at 1 VU (-79.4%) and ~2.0-2.1k RPS once one core saturates
  (-76.6% vs A at 50 VUs). Redis-side CPU is small (6-15% of one core).
  At 250 VUs D/F/G also return 500s because Guard does not raise redis-py's
  default 100-connection pool limit (`MaxConnectionsError` becomes fail-secure
  500).
- **Selective penetration detection dominates.** E/F/G reach only 5.9 RPS at
  1 VU (169.8 ms avg), ~10 RPS at 10 VUs (avg ~1.0 s), and cost ~170 ms CPU
  per mixed request; the 45 KB POST alone costs ~782 ms CPU vs ~9-29 ms for
  small requests. Pure ASGI (G) is statistically indistinguishable from F.
  At 50+ VUs the slow large-body requests are censored by k6's graceful stop;
  `workload_kinds_censored` flags rows whose completed request mix is no
  longer the full workload (notably absent `post_large` at 100/250 VUs).
- **Rejection paths and false positives.** Blacklisted clients get fast 403s
  (~6.0-6.3k RPS at high VUs); rate-limited clients get exactly 5x200 then
  429s; E/F/G block the malicious payload with 400 at ~52 RPS (~19-20 ms CPU
  each) while accepting legitimate business prose with 0 false positives.
  Ablation shows detection cost scales with enabled pattern categories and
  body size; semantic analysis and the per-pattern monitor have no off switch.
  All 18 resilience checks passed (fail-open/fail-closed, shared Redis state,
  multi-worker fallback).

**B. Realistic PostgreSQL application overhead (section 7)**

- **The SQL workload is invariant.** All 288 DB runs returned 200 with no DB
  errors, pool timeouts or 500s. Queries/request were 1/1/1/3/3 and
  `pg_stat_statements` calls/request matched across all configs; PostgreSQL
  execution time per request was unchanged within DB noise.
- **DB latency masks relative Guard cost at low load.** At 1 VU, B cuts
  throughput by 6.5-52.8% depending on endpoint (products -8.2%, dashboard
  -6.5%, users -24.6%, orders_post -52.8%) versus -55.8% on the isolated JSON
  mix; D is -17.6% to -47.5%. The absolute Guard increment is similar, but a
  2-5 ms DB request hides its share. E/F/G are still 71-91% slower at 1 VU.
- **Under CPU saturation, Guard amplifies queueing rather than DB work.** At
  10/20 VUs B is 14.5-38.8% below A, D 29.9-56.1% below, E/F/G 90-97% below.
  At 100 VUs saturation runs, A users/dashboard averages are 41 ms/96 ms, while
  E/F average ~960-987 ms (p95 1.2-1.7 s) with event-loop lag and pool wait up
  to 346 ms avg / 1.1 s p95, even though PG CPU is lower than A (dashboard
  58-63% vs 369% of one core). Client-observed SQL time grows with queueing
  (`users` E c20: 20.1 ms vs 0.048 ms PG exec) and must not be mistaken for
  PostgreSQL execution latency.
- **Recommendation (section 8).** Use Guard selectively: B/C if only IP
  protection is needed; D if Redis rate limiting is required; treat E/F/G as
  an opt-in expensive scanner for high-risk, small-payload routes, not as a
  global middleware default. Set an adequate Redis connection pool and size
  workers/DB pools together.

---

## 2. Questions and scope

The benchmark answers:

1. What do minimal Guard, IP filtering, Redis-backed rate limiting, selective
   penetration detection, the full combination, and the pure-ASGI middleware
   cost relative to plain FastAPI in throughput, latency, app CPU, memory and
   event-loop lag?
2. How do accepted and rejected requests behave (status mix, throughput,
   latency) for blacklisted clients, rate-limited clients and malicious
   payloads, and does legitimate business prose with trigger-adjacent words
   stay accepted?
3. What is Redis's contribution (operations per request, Redis-side latency,
   CPU, memory, connections), and how do fail-open/fail-closed and multiple
   workers behave?
4. Which parts of penetration detection drive its cost, and can semantic or
   behavioural analysis be turned off?
5. For a service that wants Redis rate limiting, basic IP protection and
   selective penetration detection, without a hosted Guard engine and without
   unnecessary behavioural/semantic analysis, is Guard worthwhile?
6. When the same Guard configurations sit in front of an identical
   PostgreSQL-backed application, how much of the user-visible latency is
   Guard versus the database, and does DB latency mask or amplify Guard's
   relative cost?

Configs A-G, workloads, suites, metric definitions and the exact setup
commands are in [README.md](README.md). No Guard source was modified.

---

## 3. Environment and reproducibility

| Component | Value |
|---|---|
| Hardware | Apple M5, 10 CPU cores, 16 GB RAM |
| OS | macOS 27.3.1 (26C91) |
| Python / package manager | CPython 3.13.12 via `uv` 0.11.31 |
| FastAPI / Starlette / Pydantic | 0.168.5 / 1.11.2 / 2.14.4 |
| Uvicorn / httptools | 0.58.0 / 0.9.0 |
| fastapi-guard / guard-core / redis-py | 8.1.3 / 4.4.0 / 8.2.1 |
| Redis | 7.4.12, `redis:7-alpine`, Docker 29.8.2, no persistence, `127.0.0.1:6390` |
| Load generator | k6 v2.4.0, same machine |
| Server runtime | `--workers 1 --loop asyncio --http httptools --no-access-log --no-proxy-headers` |
| Run design | 4 s warm-up + 8 s measured, 3 repeats, concurrency 1/10/50/100/250, deterministic interleaving |

Only one Uvicorn worker is used in the main suites so that Guard's per-request
cost is not averaged with multi-core scaling. k6 CPU and app CPU are both
recorded; see "Reliability" in the results sections for where the single
worker (or graceful stop) limits interpretation.

---

## 4. What the source actually does (findings that shaped the benchmark)

### 4.1 Upstream vs installed

- `fastapi-guard` 8.1.3 is a thin adapter. A recursive diff between the
  installed `guard/` package and the upstream repository at tag `v8.1.3`
  (commit `bdab7de8b3c7f9dcc084e8ac625353ce5a81eed8`, 2026-12-26) showed no
  differences. All security work happens in the separate `guard-core`
  dependency, resolved here to **4.4.0**; that installed package is the source
  inspected below.
- `guard_core` is not part of the `fastapi-guard` repository, so its version
  is the authoritative behaviour for this benchmark. `uv.lock` pins it.

### 4.2 Request path: `SecurityMiddleware` vs `PureASGISecurityMiddleware`

`SecurityMiddleware` (classic Starlette/BaseHTTPMiddleware style) does, per
request: lazy initialisation if needed (default `lazy_init=True`), adapt the
Starlette request into a `StarletteGuardRequest`, populate route state,
preflight/passthrough checks, resolve the client IP, resolve per-route config,
apply security bypass rules, execute the `SecurityPipeline`, call the
downstream app through `call_next` (which creates an AnyIO task group in
Starlette's `BaseHTTPMiddleware`), then process the response (metrics are a
no-op without an agent, security headers are served from a TTL cache, CORS and
an optional response modifier run if configured).

`PureASGISecurityMiddleware` keeps an internal `SecurityMiddleware` instance as
the policy engine (with a null downstream app) and runs the same helper steps
inline in its ASGI `__call__`. It wraps the ASGI `receive` callable to cache
and replay the request body, wraps `send` to inject response headers, and calls
the downstream app inline when no custom response modifier is configured,
avoiding the `BaseHTTPMiddleware` task-group hop. Config G is the exact same
config as F through this middleware, so the difference isolates that wrapper
overhead; the penetration/Redis pipeline itself is identical.

### 4.3 Which checks actually run

`guard-core` 4.4.0 has 17 default check classes
(`core/checks/factory.py::DEFAULT_CHECK_CLASSES`). For the configs in this
benchmark the pipeline registers 14 of them (emergency mode, request logging
and custom request checks are excluded); most registered checks return
immediately when their config/route config is absent:

| Check | What it does in configs B-G |
|---|---|
| `route_config` | resolves the route and route-level decorator config; with no decorators and `route_resolution_strict=False` it is cheap |
| `https_enforcement` | returns immediately: `enforce_https=False` |
| `request_size_content`, `required_headers`, `authentication`, `referrer`, `custom_validators`, `time_window` | return immediately: no per-route decorator configs |
| `cloud_ip_refresh`, `cloud_provider`, `user_agent` | return immediately: no cloud providers, geo/cloud blocking, or blocked user agents configured |
| `ip_security` | **always active**: checks the ban manager, then whitelist/blacklist/countries. With Redis configured this includes a Redis lookup; `enable_ip_banning` only gates automatic bans, not this lookup |
| `rate_limit` | active only when `enable_rate_limiting=True` (D, F, G): the per-IP global limit executes one Redis `EVALSHA` |
| `suspicious_activity` | active only when `enable_penetration_detection=True` (E, F, G): scans the request surfaces described below |

This explains why B and C are not "free" versions of A even with features
off: the classic middleware always runs adapters, client IP extraction, route
resolution, the 14-check pipeline skeleton and response processing.

### 4.4 Redis rate limiting and the second Redis round trip

- `RateLimitCheck` for the global per-IP limit calls
  `ratelimit_handler.check_rate_limit`, which computes the key
  `{redis_prefix}rate_limit:rate:{ip}` and runs a Lua sliding-window script via
  `EVALSHA`: `ZADD` member `now` with score `now`, `ZREMRANGEBYSCORE` older
  than `now - window`, `ZCARD`, `EXPIRE key window*2`, return count. The script
  is loaded once with `SCRIPT LOAD` and reloaded on `NOSCRIPT`; the timestamp
  is the member, so the sorted set accumulates one entry per admitted request
  for the lifetime of the key (here every 60 s window key lives 120 s).
- `RedisManager` uses an asyncio redis-py client with defaults
  `redis_socket_connect_timeout=2.0`, `redis_socket_timeout=2.0`,
  `redis_retries=1` (exponential backoff), `redis_health_check_interval=30`,
  no explicit `max_connections`. Our 60 s window key therefore grows with the
  admitted request count; the benchmark's 1,000,000 limit avoids 429s during
  throughput runs but does not bound key size, so memory growth in the raw
  data is a property of this measurement setup, not a recommendation to run a
  million-request window in production.
- `IpSecurityCheck` runs before `RateLimitCheck`. Its
  `IPBanManager.is_ip_banned()` checks a local positive cache, then the
  in-memory banned-network list, then (if a Redis handler exists)
  `GET guard_bench:banned_ips:<ip>` every time the IP is not positively
  cached. There is no negative cache, and this happens even in config D where
  `enable_ip_banning=False`. **Every request in D/F/G therefore makes two
  Redis round trips: one `GET` for the ban lookup and one `EVALSHA` for the
  limiter**; the measured `cmdstats` in every D/F/G run confirm 2.0 ops/request.
- Failure policy: on a Redis error the limiter either raises
  `GuardRedisError(503, "Redis rate limiting unavailable")` (default
  `redis_fail_open=False`) or warns once and falls back to the in-process
  per-IP window (`redis_fail_open=True`), which makes the effective limit
  `workers x rate_limit`. With `fail_secure=True` (default) an unhandled
  pipeline exception becomes a 500 when configured fail-secure; exact observed
  statuses for cold/warm outages are recorded in `results/checks.json` and
  summarised in section 8.
- No in-memory limiter is used as a substitute in the main suites: D/F/G all
  have `enable_redis=True`.

### 4.5 Penetration detection: what is always on and why size matters

- `detect_penetration_attempt` scans the URL path, query parameters, request
  headers (with hard-coded exclusions merged with
  `excluded_detection_headers`), and — when `detection_scan_body=True` (default)
  — the request body up to `detection_max_body_inspect_bytes=262144`. It is a
  pure request-screening check; it does not inspect responses here.
- Per detection call, context-local budgets apply: up to 512 scanned values
  (`detection_max_scan_values`), 65,536 chars (`detection_max_scan_chars`),
  JSON depth 10 (default), and 10 s CPU (`detection_max_scan_seconds`). Once a
  value budget is reached, remaining values are skipped with a warning; when
  the time budget is reached a synthetic `pattern_timeout` threat is emitted.
  The 45 KB `/api/large` payload contains well over 512 JSON scalar values, so
  it hits the value cap rather than scanning the entire body.
- `sus_patterns_handler` holds **157 built-in patterns across 19 categories**,
  compiled once at startup (in-memory `re` objects; no per-request
  recompilation). Config E/F/G selects 7 categories (`sqli`, `xss`,
  `cmd_injection`, `path_traversal`, `dir_traversal`, `file_inclusion`,
  `ssrf`) covering **71 of the 157 patterns**. The scan loop still iterates
  the full pattern list for every scanned component and checks context/view
  filters and the enabled-category filter per pattern; the selected subsets
  are then matched against several views of each component (preprocessed,
  raw-view, URL-decoded view, short-base64 variant).
- **Semantic analysis is not an optional add-on.** The enhanced detection
  state always builds a `ContentPreprocessor`, a `SemanticAnalyzer` and a
  `PerformanceMonitor` for a normal `SecurityConfig`. `detect()` invokes
  `_check_semantic_threats()` on every scanned component unless the content
  looks binary or the header is in the opt-in
  `excluded_semantic_detection_headers` set (default empty). The analyzer is
  local heuristic scoring (keyword/structure/entropy token logic, no hosted
  service or ML model); `enabled_detection_categories` does not gate it, and
  there is no config flag that disables it while penetration detection is on.
- **The performance monitor runs for every pattern test.** Inside
  `_check_regex_patterns`, after each non-skipped pattern the handler awaits
  `performance_monitor.record_metric(pattern=..., execution_time=...,
  content_length=..., matched=..., ...)`. Each call appends to that pattern's
  timing deque, computes `math.fsum(stats.recent_times)` for the running
  average, and, once at least `detection_min_samples_for_anomaly` samples
  exist (default 30, clamped to 10-1000), computes the mean and variance with
  two more `math.fsum` passes over the window to derive a z-score. There is no
  switch to disable this monitor. `detection_min_samples_for_anomaly=1000`
  delays the variance passes; `detection_monitor_history_size` only bounds the
  separate recent-metrics deque. Profiling a legitimate-text request showed
  the regex pattern loop and this per-pattern monitor together dominated CPU,
  with the monitor's `record_metric` accounting for roughly half of the
  profiled time; the ablation in section 9 isolates the effect.
- The practical consequence is that the cost scales with the **number of
  scanned components/values**, not only with pattern count: every header
  name/value, query parameter, JSON scalar and the overall components each go
  through preprocessing, pattern matching across views, semantic analysis and
  summary metric recording. Small bodies cost milliseconds; a 45 KB JSON body
  with hundreds of values costs hundreds of milliseconds per request.

### 4.6 Defaults and expensive features that are off in this benchmark

The reported configs explicitly disable or avoid the following; production
costs not measured here would be added if enabled:

- hosted Guard agent / telemetry (`enable_agent=False` default; event bus and
  metrics collection are no-ops without an agent), dynamic rules
  (`enable_dynamic_rules=False`);
- behavioural/protocol analysis, response-body scanning, return-pattern
  inspection and on-block response modification (not configured);
- security response headers (default enabled; baseline sets
  `security_headers={"enabled": False}` to isolate request screening);
- per-request and suspicious-request log formatting
  (`log_request_level=None`, `log_suspicious_level=None` instead of the
  `"WARNING"` default);
- HTTPS enforcement, CORS, IP/geo/cloud list blocking, user-agent blocking,
  authentication, required headers, referrers, time windows, custom validators
  and per-route decorator rules (all left at defaults or explicitly off);
- automatic IP banning during malicious load runs (`auto_ban_threshold` raised
  to 1,000,000; the per-request ban lookup still runs). Default threshold is
  10 suspicious requests / 3600 s ban.

---

## 5. Configurations and protocol

See README.md for the full table and exact keys. In short: A is plain FastAPI;
B is Guard with all optional protections off; C adds IP blacklist/ban checks;
D adds Redis rate limiting; E adds selective penetration detection; F combines
C+D+E; G runs F through the pure-ASGI middleware. All Guard configs share the
baseline above; differences between them are only the listed features.

Normal workload: 20% `GET /health`, 30% `GET /api/data` (6 KB response), 30%
`POST /api/data` (168 B JSON), 20% `POST /api/large` (45 KB JSON). Separate
suites: blacklisted client (C, expected 403 every request), Redis rate limit
of 5 per 60 s (D, expected 5 x 200 then 429), malicious payload (E/F/G, 400
expected; A baseline 200), and legitimate business prose containing words
such as "select/update/drop/script/template" (A/E/F/G at 10 and 100 VUs, 200
expected).

Metrics are client-side k6 latency (total request latency including queueing),
k6 throughput, process-tree app CPU and RSS, in-app 20 ms event-loop lag
sampling, and Redis command/latency/CPU/memory statistics from Redis itself.
Incremental CPU per request isolates the intrinsic middleware cost; latency
differences at high concurrency include queueing caused by a slower config.

---

## 6. Results A: Isolated middleware overhead (no database)

All numbers in this section come from the isolated FastAPI JSON app
(`benchmark/apps/common.py`); no PostgreSQL is involved. Full per-run data and
all concurrency levels are in `results/aggregated/tables.md` and
`results/aggregated/*.csv`, with raw logs in `results/raw/`.

### 6.1 Normal mixed workload

The normal workload mixes 20% `/health`, 30% `GET /api/data` (6 KB response),
30% `POST /api/data` (168 B), and 20% `POST /api/large` (45 KB JSON). Medians of
3 repeats; RPS is k6 `http_reqs.rate`; CPU is app process-tree CPU per completed
request.

| VUs | Cfg | RPS | RPS vs A | avg ms | p95 ms | p99 ms | app CPU us/req | flags |
|---|---|---|---|---|---|---|---|---|
| 1 | A | 4016.9 | +0.0% | 0.225 | 0.407 | 0.444 | 163.5 | repeat_variance_high |
| 1 | B | 1774.6 | -55.8% | 0.539 | 0.770 | 1.050 | 439.9 | - |
| 1 | C | 1744.1 | -56.6% | 0.549 | 0.781 | 1.061 | 450.3 | - |
| 1 | D | 827.1 | -79.4% | 1.179 | 1.588 | 1.870 | 656.5 | - |
| 1 | E | 5.9 | -99.9% | 169.838 | 781.846 | 789.081 | 171002.5 | app_cpu_saturated_1core |
| 1 | F | 5.9 | -99.9% | 170.451 | 781.789 | 783.628 | 170817.1 | app_cpu_saturated_1core |
| 1 | G | 5.9 | -99.9% | 170.100 | 781.680 | 790.240 | 169790.9 | app_cpu_saturated_1core |
| 10 | A | 8237.6 | +0.0% | 1.187 | 2.532 | 2.779 | 120.9 | app_cpu_saturated_1core |
| 10 | B | 2772.0 | -66.4% | 3.575 | 5.769 | 6.622 | 356.9 | app_cpu_saturated_1core |
| 10 | C | 2706.0 | -67.2% | 3.666 | 5.794 | 6.512 | 366.5 | app_cpu_saturated_1core |
| 10 | D | 1872.8 | -77.3% | 5.308 | 7.415 | 8.165 | 530.6 | app_cpu_saturated_1core |
| 10 | E | 9.9 | -99.9% | 1001.536 | 7735.768 | 7787.975 | 104217.7 | app_cpu_saturated_1core |
| 10 | F | 9.9 | -99.9% | 999.895 | 7702.324 | 7736.368 | 103735.6 | app_cpu_saturated_1core |
| 10 | G | 9.9 | -99.9% | 994.305 | 7684.716 | 7762.817 | 103841.7 | app_cpu_saturated_1core |
| 50 | A | 8769.5 | +0.0% | 5.670 | 12.369 | 13.105 | 113.5 | app_cpu_saturated_1core |
| 50 | B | 2949.1 | -66.4% | 16.902 | 27.725 | 47.098 | 337.1 | app_cpu_saturated_1core |
| 50 | C | 2860.7 | -67.4% | 17.419 | 28.693 | 47.835 | 348.7 | app_cpu_saturated_1core |
| 50 | D | 2049.8 | -76.6% | 24.325 | 34.567 | 56.578 | 487.4 | app_cpu_saturated_1core |
| 50 | E | 10.5 | -99.9% | 801.188 | 1435.508 | 1465.809 | 98974.6 | app_cpu_saturated_1core,event_loop_lag_high,measured_window_extended_by_graceful_stop,workload_kinds_censored |
| 50 | F | 10.5 | -99.9% | 803.625 | 1428.147 | 1441.376 | 99115.3 | same as E |
| 50 | G | 10.5 | -99.9% | 794.902 | 1404.709 | 1415.126 | 99094.5 | same as E |

Higher-concurrency summary (full table in `results/aggregated/tables.md`):

| VUs | A RPS | B RPS | C RPS | D RPS | E RPS | F RPS | G RPS | notes |
|---|---|---|---|---|---|---|---|---|
| 100 | 8867.9 | 2856.2 | 2794.2 | 2030.2 | 70.5 | 68.8 | 69.5 | E/F/G completed only health/get/small POST (no `post_large`); k6 graceful stop cancelled in-flight large requests, so their RPS/latency are not full-workload values |
| 250 | 8351.9 | 2467.2 | 2455.4 | 2011.3 | 108.0 | 111.2 | 79.0 | D/F/G have Redis `MaxConnectionsError` 500s; E/F/G are partial-workload/right-censored; E has connection resets (110/33 in two repeats); F/G also have connection resets |

![Normal throughput](results/charts/throughput_normal.png)
![Normal latency](results/charts/latency_normal.png)
![CPU overhead vs A](results/charts/cpu_overhead_vs_A.png)
![Lag and memory](results/charts/lag_and_memory.png)

What the isolated results show:

- **Minimal middleware is not free.** B and C cut throughput by 56% at 1 VU
  and 66-67% at 10-250 VUs versus plain FastAPI, with about +276 us
  incremental CPU/request at 1 VU (B 440 us/request total vs A 163
  us/request). C is within noise of B: the blacklist/ban path is cheap. With
  all optional protections disabled, the classic Starlette middleware still
  pays for request adaptation, client-IP/route resolution, the 14-check
  pipeline skeleton, and response processing (plus the `BaseHTTPMiddleware`
  task-group hop).
- **Redis rate limiting adds two Redis round trips per request.** D (and F/G)
  issues `GET banned_ips:<ip>` in `ip_security` even when `enable_ip_banning`
  is off, plus one `EVALSHA` in `rate_limit`. D's measured Redis ops are 2.00
  per request at 1-100 VUs (confirmed by Redis `cmdstats`); at 1 VU D reaches
  827 RPS, -79% vs A and -53% vs B, with avg latency 1.18 ms vs 0.54 ms for B.
  The incremental CPU of D over B is about +217 us/request at 1 VU and +174
  us/request at 10 VUs, consistent with two local Docker-forwarded Redis
  operations. After the single worker saturates, D tops out near 2.0-2.1k RPS.
- **Penetration detection dominates everything.** E, F and G are 99.9% slower
  than A at 1-50 VUs: at 1 VU throughput is 5.9 RPS, average latency 170 ms,
  and CPU is ~170 ms/request. The mixed average hides the body-size effect:
  at 1 VU per-endpoint medians are ~9.5 ms for `/health`, ~9.0 ms for
  `GET /api/data`, ~29 ms for the 168 B POST, and ~781 ms for the 45 KB POST.
  At 10 VUs the 45 KB path queues to a p95 of ~7.7 s while the small paths
  remain ~90-300 ms. The cost scales with scanned values/bytes, not just
  request count.
- **Pure ASGI does not rescue the cost.** G (same config as F through
  `PureASGISecurityMiddleware`) is statistically indistinguishable from F at
  1-100 VUs and sometimes slightly faster on small requests, but the security
  pipeline inside both middlewares dominates; removing the task-group hop is
  noise next to the scan cost.
- **Redis server cost is small; client-side Redis connection limits are not.**
  Redis CPU stayed at 6-15% of one core for D and under 2% for F/G because
  their throughput is CPU-bound in the app. `EVALSHA` p50 was 13-23 us and p99
  ~90-120 us for D; `GET` averaged ~1 us. The rate-limit sorted set keeps one
  member per admitted request (D rate key reached 0.6-1.8 MiB, zcard ~16k in
  these short runs). At 250 VUs D/F/G return 500s: Guard does not set
  `redis_max_connections`, redis-py's `ConnectionPool` defaults to 100
  connections per process, and Guard's fail-secure path turns the resulting
  `MaxConnectionsError` into HTTP 500. This is a real operational limit of the
  tested configuration, not a benchmark artifact.
- **High-concurrency E/F/G numbers are right-censored and must not be read as
  full-workload throughput.** With slow penetration scanning, large-body
  requests remain in flight at the k6 graceful-stop deadline. The analysis
  flags `measured_window_extended_by_graceful_stop` and
  `workload_kinds_censored`; at 100/250 VUs the completed requests omit the
  large-body (and at 250 VUs, most or all POST) requests. Those rows are
  useful for showing queueing and failure behaviour but their RPS/latency are
  not comparable to complete-workload rows. All rows where the single worker
  reached >=90% CPU are flagged `app_cpu_saturated_1core`; latency tails then
  include queueing in front of that one core.

### 6.2 Rejection and false-positive scenarios

Additional suites use the same app and configs with dedicated payloads
(`results/aggregated/tables.md` → `special_suites`):

| Suite | Cfg | VUs | RPS | avg ms | p95 ms | p99 ms | status mix (median/run) | notes |
|---|---|---|---|---|---|---|---|---|
| rejected_ip | C | 1 | 3923.5 | 0.23 | 0.28 | 0.55 | all 403 | `BENCH_DENY_CLIENT=1`; blacklist rejection is fast and cheap |
| rejected_ip | C | 10 | 6331.1 | 1.55 | 2.05 | 2.76 | all 403 | saturates one core at ~6.3k RPS |
| rejected_ip | C | 250 | 6075.2 | 40.97 | 76.54 | 85.92 | all 403 | no server errors |
| rejected_ratelimit | D | 1 | 1266.8 | 0.75 | 1.01 | 1.36 | 5×200 then all 429 | `BENCH_RATE_LIMIT=5`; limit shared in Redis |
| rejected_ratelimit | D | 10 | 3533.5 | 2.80 | 3.24 | 3.90 | 5×200 then all 429 | repeat variance flagged |
| rejected_ratelimit | D | 100 | 3544.1 | 28.15 | 32.17 | 46.93 | 5×200 then all 429 | no 500s |
| rejected_ratelimit | D | 250 | 3597.8 | 69.25 | 131.42 | 148.49 | 5/0/0/9308/19645 + other | Redis pool exhaustion 500s, connection resets |
| rejected_malicious | A | 10 | 13641.3 | 0.71 | 0.86 | 1.00 | all 200 | baseline accepts payload |
| rejected_malicious | E/F/G | 1 | 52.2/48.8/48.8 | 19.08/20.44/20.42 | 21.4/22.6/22.6 | 23.3/24.6/24.4 | all 400 | Guard blocks; ~19-20 ms CPU/req |
| rejected_malicious | E/F/G | 10 | 52.6/51.9/51.8 | 189.3/192.2/192.6 | 199.6/202.3/201.2 | 204.9/207.1/205.2 | all 400 | queueing as VUs rise; throughput fixed by one busy core |
| rejected_malicious | E/F/G | 100 | 51.7/51.2/51.5 | 1927/1925/1927 | 1977/2046/2040 | 2002/2059/2048 | all 400 | all three configs block at ~52 RPS |
| rejected_malicious | E/F/G | 250 | 52.3/79.4/114.4 | 4727/3089/2137 | 5492/5417/5546 | 5566/5442/5651 | E 400+resets; F/G include 354/735 500s | F/G 500s from Redis pool; repeat variance high |
| legit_text | A | 10/100 | 13421/15106 | 0.72/6.59 | 0.89/7.32 | 1.04/7.86 | all 200 | ordinary business prose |
| legit_text | E/F/G | 10 | 38.8/38.5/39.0 | 256.2/259.7/255.8 | 266.4/267.7/264.8 | 269.4/273.0/268.3 | all 200 | **no false positives** |
| legit_text | E/F/G | 100 | 38.4/38.0/38.2 | 2596.5/2525.6/2568.5 | 2654.8/2727.4/2723.1 | 2693.3/2728.4/2728.0 | all 200 | 0 false positives; CPU ~26.5-27.0 ms/req |

![Special suites](results/charts/special_suites.png)

Key points:

- Blacklisted clients are rejected with 403 on every request; C sustains
  ~6.0-6.3k RPS once the single worker is busy, at ~157-201 us CPU per
  rejected request. No 500s were observed in this suite.
- Rate limiting enforces exactly 5 accepted requests per 60 s window across a
  run, then returns 429 for every subsequent request. At 250 VUs it also
  exposes the same Redis connection-pool exhaustion as the normal D run.
- Malicious payloads are rejected with 400 by E/F/G and accepted with 200 by
  A. Even rejection is expensive: the detector scans the payload before
  deciding, so E/F/G top out at ~52 RPS single-worker and each blocked request
  costs ~19-20 ms CPU. At 250 VUs F/G hit the Redis pool limit (500s) while E
  (no Redis) stays at 400s with client connection resets.
- Legitimate business prose containing words such as `select`, `update`,
  `drop`, `script`, `template`, `from`, `where` is accepted with 200 in every
  E/F/G run (0 false positives across all repeats), but each request costs
  ~256 ms at 10 VUs (38-39 RPS) because the semantic/pattern pipeline still
  inspects it.

### 6.3 Redis outage, fail-open/fail-closed and multi-worker checks

`scripts/resilience.py` ran 18/18 checks (19.0 s total; `results/checks/checks.json`):

- Functional A-G endpoints return expected statuses: A-D accept malicious
  payload with 200; E/F/G return 400 `Suspicious activity detected`; all
  configs return 200 for health, GET data, small POST, large POST and
  legitimate text.
- IP blacklist deny returns 403 `Forbidden`.
- Redis rate limit (3 per 60 s) returns exactly `200,200,200,429,429,429`; the
  429 response body is `Too many requests`.
- Two Uvicorn workers sharing one Redis limiter accept exactly 5 requests and
  reject 25 with 429 (`200: 5, 429: 25`): the sliding window is shared across
  processes through Redis.
- With `redis_fail_open=True` and two workers, accepted requests are 10 (2
  workers × 5, no 5xx), remaining 30 are 429: each process falls back to its
  own in-memory window, so the effective limit is multiplied by worker count.
- Cold start with Redis down and fail-closed returns 503 for all three
  requests; cold start with fail-open returns `200,200,200,429,429` from the
  in-memory window.
- Warm outage with fail-closed (D and F): the pre-outage request returns 200,
  the next three requests return 500 in ~18-21 ms while Redis is stopped, and
  the first request after Redis returns is 200 again. With fail-open during a
  warm outage there are no 5xx: `200,200,200,429,429` (in-memory fallback
  rejects after 3 requests).

These checks used the same no-source-edit Guard packages and a real stopped
Redis container (`guard-bench-redis`), restarted by the script.

### 6.4 Penetration-detection diagnostic ablation

`scripts/ablation.py` runs requests in-process through `httpx.ASGITransport`
with config E and varies one setting at a time. Values are median process CPU
time per request from `results/ablation.json` (ASGI transport overhead
included, so absolute values are larger than the k6/server numbers; use for
relative attribution only):

| Variant | health | get_data | post_small | post_legit_text | post_malicious | post_large |
|---|---|---|---|---|---|---|
| E_selected_7cat (baseline E) | 17.8 ms (200) | 18.0 ms (200) | 37.8 ms (200) | 35.0 ms (200) | 31.2 ms (400) | 791.7 ms (200) |
| E_all_19cat | 30.1 ms (200) | 31.3 ms (200) | 69.4 ms (200) | 63.5 ms (200) | 55.4 ms (400) | 1656.4 ms (200) |
| E_min_samples_1000 | 13.9 ms (200) | 15.8 ms (200) | 132.5 ms (200) | 83.1 ms (200) | 52.8 ms (400) | 1827.0 ms (200) |
| E_body_off | 16.4 ms (200) | 16.4 ms (200) | 22.9 ms (200) | 22.4 ms (200) | **22.5 ms (200)** | 23.2 ms (200) |
| E_body_off_min_samples_1000 | 12.9 ms (200) | 14.3 ms (200) | 21.3 ms (200) | 98.6 ms (200) | **62.0 ms (200)** | 49.8 ms (200) |

Readings:

- Scanning 19 categories instead of 7 roughly doubles CPU on small requests
  and on the 45 KB body, confirming that the loop cost scales with enabled
  categories even though only 71 of 157 patterns are selected.
- Turning off body scanning removes the large-body penalty (792 ms → ~23 ms)
  and lowers legit-text cost, but the malicious payload is then accepted (200)
  because the payload is in the body. Body scanning is doing real detection
  work, not only wasting time.
- Raising `detection_min_samples_for_anomaly` to 1000 does not make detection
  cheap; it increases the per-pattern recent-times deque length and `fsum`
  work, and small/legit/large medians get no better (they were substantially
  worse in this run). The monitor has no off switch.
- The semantic analyzer/preprocessor and per-pattern performance monitor are
  always active while penetration detection is enabled, so there is no
  configuration-level way to keep selective pattern detection and remove
  these costs.

---

## 7. Results B: Realistic application overhead (PostgreSQL)

This section uses a separate FastAPI app with SQLAlchemy 2.x async, asyncpg and
a connection pool, backed by the same local PostgreSQL 18.7 container for every
config. The five endpoints and their fixed SQL workloads are:

| Endpoint | SQL work per request | Queries/req | PG calls/req |
|---|---|---|---|
| `GET /db/users/{id}` | point read by primary key | 1 | 1 |
| `GET /db/products` | keyset/offset-paginated list with index | 1 | 1 |
| `GET /db/orders/{id}` | order plus related user/product data | 1 | 1 |
| `POST /db/orders` | insert order in one transaction with checks | 3 | 3 |
| `GET /db/dashboard` | multiple aggregates in one request | 3 | 3 |

Every run used the same schema, indexes, seeded data (2,000 users, 1,000
products, 50,000 baseline orders), SQL text, parameterised query paths,
transaction boundaries and pool settings (`pool_size=10`, `max_overflow=10`,
`pool_timeout=30 s`). `POST /db/orders` rows are reset to the 50,000 baseline
before and after runs. Main results cover A, B, D, E, F, G at 1, 10 and 20 VUs
(3 repeats each, 4 s warm-up + 8 s measured); saturation covers A, E, F at 100
VUs on `users` and `dashboard` in a separate suite. Full tables are in
`results/db/aggregated/tables.md` and `results/db/aggregated/*.csv`.

### 7.1 Workload invariance and errors

All 288 DB runs returned HTTP 200 for every completed request; there were no
500s, non-HTTP failures, in-app DB exceptions or pool-checkout timeouts in
either main or saturation suites. The SQL workload stayed identical across
configs and concurrency:

| Endpoint | queries/req | PG calls/req | PG exec ms/req c1 (min-max) | c10 (min-max) | c20 (min-max) |
|---|---|---|---|---|---|
| users | 1.00 | 1.00 | 0.015-0.031 | 0.013-0.043 | 0.014-0.048 |
| products | 1.00 | 1.00 | 0.616-0.911 | 0.294-0.719 | 0.303-0.601 |
| orders_get | 1.00 | 1.00 | 0.041-0.072 | 0.028-0.071 | 0.032-0.078 |
| orders_post | 3.00 | 3.00 | 0.090-0.284 | 0.098-0.320 | 0.136-0.413 |
| dashboard | 3.00 | 3.00 | 2.506-4.818 | 2.791-5.396 | 3.264-5.368 |

`queries/req` is the in-app SQLAlchemy query count; `PG calls/req` is
`pg_stat_statements.calls / completed requests`. The two independent measures
agree everywhere. PostgreSQL execution time per call varies somewhat with
concurrency and buffer/page-cache state (for example `products` 0.29-0.91 ms,
`dashboard` 2.5-5.4 ms per request), but that variation is the database's own
work and is not attributed to Guard.

Two separate SQL timings are reported below: **SQL client ms** is the app-side
`await session.execute()` duration (includes asyncpg round trip, event-loop
scheduling and result handling), while **PG exec ms** is server execution time
from `pg_stat_statements` divided by requests. Total request latency is k6's
end-to-end `http_req_duration` (client→server→response); handler ms is the
in-app endpoint duration including SQL client time and Guard is outside it.
Pool wait is time inside `await engine.connect()`.

### 7.2 1 VU: DB latency masks part of the relative Guard cost

At 1 VU there is no CPU saturation, so this is the cleanest view of how Guard
changes request time on a DB-backed endpoint.

| Endpoint | Cfg | RPS | vs A | avg ms | handler ms | SQL client ms | PG exec ms | pool avg ms | app CPU % | PG CPU % |
|---|---|---|---|---|---|---|---|---|---|---|
| users | A | 717.0 | +0.0% | 1.37 | 1.178 | 0.636 | 0.019 | 0.026 | 33.4 | 12.3 |
| users | B | 540.8 | -24.6% | 1.82 | 1.376 | 0.751 | 0.022 | 0.027 | 40.3 | 11.6 |
| users | D | 489.5 | -31.7% | 2.02 | 1.054 | 0.552 | 0.015 | 0.028 | 45.7 | 7.5 |
| users | E | 94.5 | -86.8% | 10.55 | 1.563 | 0.900 | 0.030 | 0.031 | 89.4 | 4.1 |
| users | F | 87.5 | -87.8% | 11.40 | 1.654 | 0.931 | 0.031 | 0.031 | 84.6 | 4.0 |
| users | G | 88.2 | -87.7% | 11.30 | 1.625 | 0.920 | 0.031 | 0.031 | 84.1 | 3.6 |
| products | A | 409.7 | +0.0% | 2.42 | 2.146 | 1.472 | 0.712 | 0.026 | 24.5 | 37.4 |
| products | B | 376.0 | -8.2% | 2.64 | 2.173 | 1.468 | 0.704 | 0.027 | 31.9 | 34.2 |
| products | D | 322.2 | -21.4% | 3.08 | 1.940 | 1.294 | 0.616 | 0.029 | 33.9 | 25.5 |
| products | E | 56.9 | -86.1% | 17.53 | 2.512 | 1.775 | 0.871 | 0.034 | 88.7 | 8.2 |
| products | F | 54.9 | -86.6% | 18.18 | 2.589 | 1.837 | 0.911 | 0.031 | 85.6 | 8.3 |
| products | G | 54.7 | -86.6% | 18.24 | 2.657 | 1.889 | 0.903 | 0.033 | 84.4 | 8.5 |
| orders_get | A | 690.3 | +0.0% | 1.42 | 1.220 | 0.668 | 0.041 | 0.026 | 32.9 | 14.6 |
| orders_get | B | 513.2 | -25.7% | 1.92 | 1.472 | 0.827 | 0.052 | 0.026 | 38.6 | 14.0 |
| orders_get | D | 426.2 | -38.3% | 2.32 | 1.246 | 0.680 | 0.043 | 0.028 | 40.2 | 9.4 |
| orders_get | E | 93.2 | -86.5% | 10.70 | 1.637 | 0.929 | 0.065 | 0.030 | 88.8 | 4.7 |
| orders_get | F | 86.4 | -87.5% | 11.54 | 1.683 | 0.992 | 0.072 | 0.030 | 84.1 | 4.8 |
| orders_get | G | 87.5 | -87.3% | 11.40 | 1.707 | 0.982 | 0.065 | 0.029 | 83.1 | 4.9 |
| orders_post | A | 384.8 | +0.0% | 2.57 | 2.367 | 0.968 | 0.090 | 0.027 | 28.3 | 14.8 |
| orders_post | B | 181.8 | -52.8% | 5.36 | 4.240 | 1.661 | 0.217 | 0.072 | 43.8 | 17.0 |
| orders_post | D | 202.1 | -47.5% | 4.92 | 3.550 | 1.422 | 0.170 | 0.029 | 27.4 | 16.2 |
| orders_post | E | 35.7 | -90.7% | 27.92 | 5.107 | 2.307 | 0.277 | 0.066 | 84.6 | 6.1 |
| orders_post | F | 35.2 | -90.9% | 28.38 | 4.836 | 2.008 | 0.247 | 0.036 | 83.4 | 5.8 |
| orders_post | G | 34.2 | -91.1% | 29.13 | 5.218 | 2.289 | 0.284 | 0.034 | 83.1 | 6.4 |
| dashboard | A | 200.9 | +0.0% | 4.93 | 4.615 | 3.828 | 2.506 | 0.038 | 21.0 | 55.5 |
| dashboard | B | 188.0 | -6.5% | 5.27 | 4.687 | 3.925 | 2.564 | 0.038 | 26.0 | 53.2 |
| dashboard | D | 165.5 | -17.6% | 5.99 | 4.792 | 3.980 | 2.617 | 0.041 | 27.5 | 47.9 |
| dashboard | E | 58.1 | -71.1% | 17.15 | 7.594 | 6.724 | 4.739 | 0.050 | 61.6 | 32.2 |
| dashboard | F | 55.8 | -72.2% | 17.83 | 7.616 | 6.756 | 4.818 | 0.052 | 60.8 | 31.1 |
| dashboard | G | 56.7 | -71.8% | 17.56 | 7.485 | 6.631 | 4.667 | 0.053 | 60.5 | 30.5 |

Reading the table:

- **B and D remain measurable but smaller in relative terms on DB-heavy
  endpoints.** Plain FastAPI users is 717 RPS / 1.37 ms; B is 540.8 RPS
  (-24.6%) and D 489.5 (-31.7%). On `products` (A 2.42 ms, 0.7 ms PG execution)
  B is only -8.2% and D -21.4%; on `dashboard` (A 4.93 ms) B is -6.5% and D
  -17.6%. The Guard increment is roughly 0.3-1 ms for B/D, so a 2-5 ms
  baseline hides much of it in percent-throughput terms. It does not remove
  the cost: CPU per request still rises (users: A 466 us vs B 747 us and D
  934 us; dashboard: A 1045 us vs B 1384 us and D 1667 us).
- **E/F/G stay expensive on every DB endpoint.** At 1 VU they cut throughput
  71-72% on `dashboard`, 86-88% on `users`/`products`/`orders_get` and 91% on
  `orders_post`. Average latency rises from 4.93 to 17.15 ms on dashboard and
  from 1.37 to 10.55-11.40 ms on users. The added cost is CPU scanning, not
  database work: PG execution per request stays 0.03-0.05 ms on users and
  4.7-4.8 ms on dashboard, while PG CPU actually falls because E/F/G send
  fewer requests per second.
- **G gives no consistent gain over F** at 1 VU even with the pure-ASGI
  middleware; differences are within a few percent and do not offset the
  detection cost.
- **SQL client time tracks total latency only on fast endpoints.** On dashboard
  at 1 VU the request is dominated by SQL (A 3.83 ms SQL client, 2.51 ms PG
  exec, 4.93 ms total); on users SQL is ~0.6 ms of 1.37 ms. On E users, handler
  time is 1.56 ms while total is 10.55 ms: the ~9 ms Guard/penetration work
  sits outside the handler and is not PostgreSQL latency.

### 7.3 10 VUs: single worker saturates, relative gaps persist

Cells are `RPS / avg ms`; the relative column is RPS vs A.

| Endpoint | A | B | D | E | F | G |
|---|---|---|---|---|---|---|
| users | 2584.2 / 3.84 | 1665.8 / 5.97 | 1284.2 / 7.75 | 107.0 / 93.36 | 106.3 / 94.02 | 106.9 / 93.44 |
| products | 2139.7 / 4.64 | 1411.4 / 7.06 | 1140.5 / 8.73 | 66.1 / 151.01 | 65.2 / 153.05 | 65.6 / 152.01 |
| orders_get | 2556.0 / 3.87 | 1606.7 / 6.19 | 1209.2 / 8.23 | 104.3 / 95.78 | 107.0 / 93.38 | 107.1 / 93.14 |
| orders_post | 1338.9 / 7.42 | 913.8 / 10.89 | 778.2 / 12.80 | 43.3 / 230.16 | 43.5 / 229.42 | 43.9 / 226.78 |
| dashboard | 1061.9 / 9.38 | 907.5 / 10.98 | 743.9 / 13.39 | 104.3 / 95.78 | 102.5 / 97.31 | 104.4 / 95.69 |

| Endpoint | B | D | E | F | G |
|---|---|---|---|---|---|
| users | -35.5% | -50.3% | -95.9% | -95.9% | -95.9% |
| products | -34.0% | -46.7% | -96.9% | -97.0% | -96.9% |
| orders_get | -37.1% | -52.7% | -95.9% | -95.8% | -95.8% |
| orders_post | -31.8% | -41.9% | -96.8% | -96.8% | -96.7% |
| dashboard | -14.5% | -29.9% | -90.2% | -90.3% | -90.2% |

At 10 VUs the single Uvicorn worker is at 90-103% of one core for every config
(`app_cpu_saturated_1core`), so throughput measures how much work one core
completes. B is 14.5-37.1% below A, D 29.9-52.7% below A, and E/F/G 90-97%
below A depending on endpoint. Dashboard is again the mildest for B/D because
its per-request DB work lowers the arrival rate; E/F/G are still capped near
102-104 RPS on dashboard and products, 43-44 RPS on the transactional
`orders_post`, and 104-107 RPS on the small single-query endpoints. SQL client
time grows under saturation (E users 8.94 ms vs A 1.57 ms) while PG execution
per request stays ~0.01-0.07 ms on single-query endpoints, so the extra
client-observed SQL time is event-loop/scheduling wait in front of the shared
asyncpg result handling, not extra PostgreSQL execution.

### 7.4 20 VUs: latency breakdown at the top of the main range

| Endpoint | Cfg | RPS | vs A | avg ms | p50 ms | p95 ms | p99 ms | handler ms | SQL client ms | PG exec ms | pool avg/p95 ms | PG CPU % | flags |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| users | A | 2728.7 | +0.0% | 7.30 | 7.19 | 8.24 | 9.00 | 5.826 | 2.939 | 0.014 | 0.032/0.031 | 30.0 | repeat_variance_high, app_cpu_saturated_1core |
| users | B | 1712.6 | -37.2% | 11.64 | 11.27 | 13.34 | 17.52 | 7.349 | 3.591 | 0.014 | 0.041/0.030 | 18.9 | app_cpu_saturated_1core |
| users | D | 1317.3 | -51.7% | 15.13 | 14.46 | 18.40 | 29.79 | 7.541 | 3.568 | 0.018 | 0.059/0.037 | 17.8 | repeat_variance_high, app_cpu_saturated_1core |
| users | E | 105.7 | -96.1% | 188.85 | 188.64 | 200.27 | 257.75 | 41.106 | 20.128 | 0.048 | 0.577/0.062 | 6.1 | repeat_variance_high, app_cpu_saturated_1core |
| users | F | 103.6 | -96.2% | 192.65 | 192.18 | 202.94 | 228.49 | 37.897 | 19.200 | 0.044 | 0.279/0.059 | 5.8 | repeat_variance_high, app_cpu_saturated_1core |
| users | G | 106.9 | -96.1% | 186.64 | 186.59 | 195.74 | 227.67 | 36.900 | 18.902 | 0.042 | 0.321/0.066 | 5.7 | app_cpu_saturated_1core |
| products | A | 1890.2 | +0.0% | 10.54 | 9.71 | 15.17 | 23.63 | 8.578 | 4.488 | 0.339 | 0.130/0.055 | 90.7 | repeat_variance_high, app_cpu_saturated_1core |
| products | B | 1372.2 | -27.4% | 14.53 | 13.96 | 17.10 | 20.92 | 9.117 | 4.821 | 0.303 | 0.060/0.035 | 57.0 | app_cpu_saturated_1core |
| products | D | 992.6 | -47.5% | 20.09 | 18.35 | 28.21 | 41.53 | 9.780 | 5.013 | 0.335 | 0.073/0.053 | 47.7 | repeat_variance_high, app_cpu_saturated_1core |
| products | E | 65.5 | -96.5% | 305.30 | 304.58 | 326.25 | 359.51 | 36.824 | 18.418 | 0.594 | 0.518/0.064 | 8.2 | app_cpu_saturated_1core |
| products | F | 64.9 | -96.6% | 306.01 | 305.68 | 327.44 | 371.63 | 35.325 | 17.774 | 0.601 | 0.488/0.066 | 7.9 | app_cpu_saturated_1core |
| products | G | 65.3 | -96.5% | 304.68 | 304.00 | 323.36 | 357.97 | 38.182 | 19.018 | 0.589 | 0.504/0.065 | 8.0 | app_cpu_saturated_1core |
| orders_get | A | 2594.3 | +0.0% | 7.66 | 7.43 | 9.02 | 11.63 | 6.149 | 3.128 | 0.032 | 0.057/0.032 | 40.2 | app_cpu_saturated_1core |
| orders_get | B | 1625.8 | -37.3% | 12.25 | 11.66 | 14.42 | 24.93 | 7.780 | 3.840 | 0.033 | 0.067/0.032 | 28.1 | app_cpu_saturated_1core |
| orders_get | D | 1139.3 | -56.1% | 17.49 | 15.77 | 28.52 | 42.99 | 8.648 | 4.208 | 0.039 | 0.072/0.051 | 23.8 | repeat_variance_high, app_cpu_saturated_1core |
| orders_get | E | 106.5 | -95.9% | 187.32 | 186.69 | 197.63 | 266.95 | 41.510 | 20.069 | 0.078 | 0.529/0.061 | 8.3 | app_cpu_saturated_1core |
| orders_get | F | 105.1 | -95.9% | 189.85 | 189.13 | 201.76 | 228.30 | 37.370 | 18.894 | 0.074 | 0.410/0.053 | 7.5 | app_cpu_saturated_1core |
| orders_get | G | 107.0 | -95.9% | 186.52 | 185.86 | 203.75 | 231.74 | 36.466 | 18.922 | 0.069 | 0.342/0.062 | 6.8 | app_cpu_saturated_1core |
| orders_post | A | 1318.3 | +0.0% | 15.10 | 14.15 | 20.60 | 40.64 | 13.106 | 7.825 | 0.136 | 0.116/0.048 | 59.8 | repeat_variance_high, app_cpu_saturated_1core |
| orders_post | B | 806.5 | -38.8% | 24.70 | 22.57 | 38.64 | 54.65 | 16.031 | 9.618 | 0.145 | 0.344/0.083 | 47.2 | repeat_variance_high, app_cpu_saturated_1core |
| orders_post | D | 644.8 | -51.1% | 30.90 | 28.28 | 55.94 | 81.34 | 17.700 | 10.061 | 0.182 | 1.091/12.928 | 58.3 | repeat_variance_high, app_cpu_saturated_1core, pool_wait_high |
| orders_post | E | 43.6 | -96.7% | 457.76 | 458.68 | 476.87 | 559.10 | 57.563 | 36.407 | 0.413 | 0.725/0.089 | 9.7 | repeat_variance_high, app_cpu_saturated_1core |
| orders_post | F | 42.5 | -96.8% | 466.36 | 461.58 | 556.16 | 591.32 | 56.319 | 36.722 | 0.397 | 0.929/0.189 | 10.2 | app_cpu_saturated_1core |
| orders_post | G | 42.9 | -96.7% | 461.76 | 464.26 | 500.92 | 547.87 | 59.942 | 38.960 | 0.341 | 0.780/0.083 | 8.7 | app_cpu_saturated_1core |
| dashboard | A | 1073.0 | +0.0% | 18.57 | 18.19 | 23.11 | 28.90 | 16.956 | 12.897 | 3.853 | 0.073/0.068 | 407.1 | repeat_variance_high, app_cpu_saturated_1core |
| dashboard | B | 861.5 | -19.7% | 23.14 | 22.61 | 27.47 | 50.10 | 18.227 | 13.576 | 3.264 | 0.269/0.064 | 304.4 | repeat_variance_high, app_cpu_saturated_1core |
| dashboard | D | 691.7 | -35.5% | 28.81 | 27.50 | 37.77 | 59.32 | 19.017 | 13.947 | 3.444 | 0.451/0.081 | 264.3 | repeat_variance_high, app_cpu_saturated_1core |
| dashboard | E | 104.8 | -90.2% | 190.42 | 189.35 | 205.37 | 278.77 | 62.427 | 42.239 | 4.998 | 0.680/0.052 | 61.9 | app_cpu_saturated_1core |
| dashboard | F | 103.2 | -90.4% | 193.37 | 192.79 | 206.74 | 268.50 | 58.166 | 40.545 | 5.368 | 0.520/0.048 | 63.7 | app_cpu_saturated_1core |
| dashboard | G | 102.6 | -90.4% | 194.42 | 190.02 | 227.94 | 279.60 | 60.468 | 41.322 | 4.879 | 0.776/0.068 | 58.6 | app_cpu_saturated_1core |

Key points:

- B is 19.7-38.8% below A, D 35.5-56.1% below A, and E/F/G 90.2-96.8% below
  A. At 20 VUs the latency penalty is mostly queueing: for example users avg
  latency is A 7.30 ms, B 11.64 ms, D 15.13 ms, E/F/G 186-193 ms; p95 for
  E/F/G is 196-203 ms against 8.24 ms for A.
- The SQL split is explicit: on users E has SQL client 20.13 ms and handler
  41.11 ms, but PG exec only 0.048 ms/req. On dashboard E has SQL client
  42.24 ms, PG exec 5.00 ms/req, handler 62.43 ms, total 190.42 ms. Most
  wall time is Guard scanning plus queueing; PostgreSQL server execution is
  unchanged.
- Pool wait is mostly small at 20 VUs (p50/p95 well under 0.2 ms), with one
  flagged point: D `orders_post` at 20 VUs has average pool wait 1.09 ms and
  p95 12.93 ms (`pool_wait_high`). E/F/G `orders_post` also show average pool
  wait 0.73-0.93 ms while their p95 is under 0.2 ms; these are scheduling
  effects at the saturated event loop and did not cause timeouts. The DB
  pool has 20 connections per worker; at 20 VUs no timeouts occurred.
- Redis in the DB suite behaves exactly as in the isolated suite: D/F/G issue
  2.00 Redis operations per request (1 `GET` + 1 `EVALSHA`), with EVALSHA p50
  12-55 us and p99 70-279 us, `GET` p50 ~1 us, Redis CPU 2-8% of one core and
  2-21 connected clients in main runs. No Redis or DB errors were observed.

### 7.5 PostgreSQL CPU, memory and connections

| Endpoint | VUs | Cfg | PG CPU % | PG mem mean/peak MB | active mean/max | idle mean/max | total mean | app CPU % |
|---|---|---|---|---|---|---|---|---|
| users | 1 | A | 12.3 | 62.8/63.3 | 0.00/0 | 0.69/1 | 1.00 | 33.4 |
| users | 1 | B | 11.6 | 62.7/63.2 | 0.00/0 | 0.83/1 | 1.00 | 40.3 |
| users | 1 | D | 7.5 | 62.8/63.4 | 0.00/0 | 0.82/1 | 1.00 | 45.7 |
| users | 1 | E | 4.1 | 62.8/63.4 | 0.00/0 | 0.92/1 | 1.00 | 89.4 |
| users | 1 | F | 4.0 | 62.7/63.1 | 0.00/0 | 0.90/1 | 1.00 | 84.6 |
| users | 1 | G | 3.6 | 62.6/63.4 | 0.00/0 | 0.88/1 | 1.00 | 84.1 |
| users | 20 | A | 30.0 | 97.6/99.8 | 0.07/1 | 10.61/16 | 19.12 | 98.8 |
| users | 20 | B | 18.9 | 94.5/97.7 | 0.01/1 | 10.94/16 | 17.34 | 99.7 |
| users | 20 | D | 17.8 | 89.5/91.0 | 0.07/1 | 9.51/15 | 14.38 | 98.7 |
| users | 20 | E | 6.1 | 82.1/89.4 | 0.07/4 | 7.72/10 | 10.15 | 102.7 |
| users | 20 | F | 5.8 | 82.5/93.7 | 0.01/1 | 8.16/11 | 10.10 | 102.5 |
| users | 20 | G | 5.7 | 82.0/83.1 | 0.06/4 | 7.67/11 | 10.11 | 102.7 |
| dashboard | 1 | A | 55.5 | 64.3/64.8 | 0.41/1 | 0.29/1 | 1.00 | 21.0 |
| dashboard | 1 | B | 53.2 | 64.2/64.8 | 0.40/1 | 0.27/1 | 1.00 | 26.0 |
| dashboard | 1 | D | 47.9 | 64.2/64.8 | 0.32/1 | 0.37/1 | 1.00 | 27.5 |
| dashboard | 1 | E | 32.2 | 64.1/64.9 | 0.26/1 | 0.65/1 | 1.00 | 61.6 |
| dashboard | 1 | F | 31.1 | 64.1/64.8 | 0.25/1 | 0.65/1 | 1.00 | 60.8 |
| dashboard | 1 | G | 30.5 | 64.6/66.3 | 0.23/1 | 0.66/1 | 1.00 | 60.5 |
| dashboard | 20 | A | 407.1 | 110.8/113.6 | 4.26/10 | 5.87/12 | 19.24 | 91.8 |
| dashboard | 20 | B | 304.4 | 108.9/113.4 | 3.01/10 | 7.34/15 | 18.77 | 97.0 |
| dashboard | 20 | D | 264.3 | 106.2/113.7 | 2.71/9 | 8.20/13 | 17.60 | 96.0 |
| dashboard | 20 | E | 61.9 | 92.0/95.5 | 0.70/5 | 7.05/12 | 11.62 | 102.4 |
| dashboard | 20 | F | 63.7 | 90.2/96.9 | 0.60/5 | 6.39/13 | 10.76 | 102.4 |
| dashboard | 20 | G | 58.6 | 92.9/98.3 | 0.55/4 | 7.15/11 | 11.30 | 102.1 |

`pg_stat_activity` is filtered to `application_name='bench_app'`. Active
connections are the number executing a statement at the sample instant; idle
connections are pooled connections waiting for work. At 20 VUs dashboard has
up to 10 active and 11-17 idle app connections (A/B/D), while E/F/G keep fewer
active DB connections because their single worker is busy scanning; total idle
capacity stays below the 20-connection pool per worker. PostgreSQL CPU rises
with offered DB load (dashboard 20 VUs: A 407%, B 304%, D 264%, E 62%, F 64%,
G 59% of one core; the host has 10 cores, so PostgreSQL itself was never
machine-saturated). Container cgroup memory rises from ~63 MB at 1 VU to
~90-114 MB at 20 VUs with dashboard load, driven mostly by page cache and
PostgreSQL backends; E/F/G have slightly lower DB memory because they issue
fewer queries per second, not because Guard reduces query cost. The cgroup
value includes page cache.

### 7.6 Saturation suite (100 VUs, same single worker)

The main levels were chosen to keep pool wait small; the saturation suite
deliberately holds 100 VUs on `users` and `dashboard` for A (plain FastAPI), E
(penetration detection only) and F (all protections). It is reported
separately and never mixed into the main comparison.

| Endpoint | Cfg | RPS | vs A | avg ms | p95 ms | p99 ms | handler ms | SQL client ms | PG exec ms | pool avg/p95 ms | lag mean/p95 ms | PG CPU % | active/idle conns mean (max) | app CPU % | flags |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| users | A | 2411.8 | +0.0% | 41.34 | 160.97 | 333.80 | 39.200 | 4.069 | 0.015 | 31.433/151.137 | 2.02/3.98 | 28.9 | 0.05/8.99 (1/16) | 98.1 | repeat_variance_high, app_cpu_saturated_1core, pool_wait_high |
| users | E | 103.4 | -95.7% | 960.14 | 1416.99 | 1755.38 | 330.065 | 81.037 | 0.042 | 169.893/532.735 | 28.39/130.88 | 5.9 | 0.07/9.01 (3/18) | 102.1 | repeat_variance_high, app_cpu_saturated_1core, event_loop_lag_high, pool_wait_high |
| users | F | 102.4 | -95.8% | 966.48 | 1218.72 | 1536.48 | 248.841 | 77.716 | 0.044 | 80.806/251.686 | 28.26/154.22 | 5.8 | 0.06/9.42 (2/18) | 102.0 | repeat_variance_high, app_cpu_saturated_1core, event_loop_lag_high, pool_wait_high |
| dashboard | A | 1033.0 | +0.0% | 96.31 | 270.60 | 435.85 | 94.087 | 13.932 | 3.499 | 75.449/245.851 | 2.02/10.14 | 368.6 | 3.46/5.17 (9/11) | 90.2 | app_cpu_saturated_1core, pool_wait_high |
| dashboard | E | 103.0 | -90.0% | 965.21 | 1716.39 | 2159.26 | 513.295 | 113.188 | 5.484 | 345.872/1102.295 | 19.71/153.34 | 63.3 | 0.70/6.28 (9/11) | 102.2 | app_cpu_saturated_1core, event_loop_lag_high, pool_wait_high |
| dashboard | F | 100.6 | -90.3% | 986.57 | 1492.67 | 1770.77 | 480.272 | 116.035 | 5.330 | 307.894/700.773 | 21.10/116.57 | 58.4 | 0.56/6.37 (9/17) | 102.0 | app_cpu_saturated_1core, event_loop_lag_high, pool_wait_high |

No DB errors, pool timeouts or 500s occurred at 100 VUs. Every run was
app-CPU-saturated and flagged `pool_wait_high`; E/F also show
`event_loop_lag_high`. Under this pressure:

- **A users** still completes 2,412 RPS, but queueing for the 20-connection
  pool raises average pool wait to 31.4 ms (p95 151 ms), avg latency to
  41.3 ms and p95 to 161 ms. **A dashboard** reaches 1,033 RPS, avg 96.3 ms,
  p95 271 ms, with PostgreSQL using 369% of one core and pool wait avg 75.4 ms
  (p95 246 ms).
- **E/F users** drop to ~103 RPS, avg ~960 ms, p95 1.22-1.42 s, p99 1.54-1.76
  s. Their handler time is 249-330 ms and SQL client time 78-81 ms against
  PG exec 0.04 ms, while pool wait averages 81-170 ms (p95 252-533 ms) and
  event-loop lag mean is ~28 ms (p95 131-154 ms). At this point the pool wait
  is largely waiting for the event loop to schedule work, not for PostgreSQL
  execution.
- **E/F dashboard** are ~100-103 RPS, avg ~965-987 ms, p95 1.49-1.72 s, p99
  1.77-2.16 s. Handler time 480-513 ms, SQL client 113-116 ms, PG exec
  5.3-5.5 ms, pool wait avg 308-346 ms (p95 701-1102 ms), PostgreSQL CPU only
  58-63% versus 369% for A. The database is lightly loaded relative to A; the
  single app worker and event-loop stalls are the bottleneck.

### 7.7 Does DB latency mask or amplify Guard's relative cost?

Both happen, at different operating points:

- **Low concurrency / DB-heavy requests: masking.** With one VU and 2-5 ms DB
  work per request, B/D add a sub-millisecond to few-millisecond increment.
  That is a smaller fraction of end-to-end time than on the isolated 0.2 ms
  JSON endpoints (B: products -8.2%, dashboard -6.5% vs -55.8% isolated;
  D: products -21.4%, dashboard -17.6% vs -79.4% isolated). PostgreSQL latency
  absorbs the relative share of the budget, but the absolute CPU and latency
  increments remain and matter for capacity planning.
- **CPU-bound concurrency: amplification through shared queueing.** All configs
  share one event loop and worker process. Guard's CPU cost reduces the rate at
  which the loop can run handlers and complete asyncpg/database work; the
  resulting queueing and event-loop lag inflate client-observed total latency,
  p95/p99, and even app-observed SQL/pool-wait time far beyond Guard's own CPU
  time. At 100 VUs E/F dashboard p95 is 1.49-1.72 s vs 0.27 s for A, with
  PostgreSQL CPU lower for E/F. At 20 VUs E users p95 is 200-203 ms vs 8 ms
  for A.
- **Penetration detection is not masked.** E/F/G consume 10-24 ms CPU per DB
  request at 1 VU and cap throughput at 100-107 RPS (or 43 RPS for the
  transaction endpoint) once the worker is busy; DB latency is 1-5 ms, so the
  scan dominates. Guard never changes PostgreSQL execution time itself:
  queries/req and PG calls/req are invariant and PG exec per request is
  unchanged within DB noise. Queueing and client-side SQL wait are application
  effects, not extra PostgreSQL query time.

![DB throughput by endpoint](results/charts/db_throughput_by_endpoint.png)
![DB p95 by endpoint](results/charts/db_p95_by_endpoint.png)
![DB CPU by endpoint](results/charts/db_cpu_by_endpoint.png)
![DB SQL invariance](results/charts/db_sql_invariance.png)
![DB SQL vs latency](results/charts/db_sql_vs_latency.png)
![DB saturation](results/charts/db_saturation.png)

---

## 8. Production recommendation

These recommendations follow from the measured configs and payloads; the
right choice still depends on the threat model and whether the service is
CPU- or database-bound.

1. **Plain FastAPI (A) if no Guard feature is needed.** It is the baseline and
   has no middleware/Redis cost. In the isolated benchmark B alone still costs
   ~0.28 ms CPU and 56-67% throughput at high load; in the DB app it costs
   19-39% throughput at 10-20 VUs once the worker is busy.
2. **Use B or C for IP filtering/banning only.** B and C are interchangeable
   within measurement noise; C adds IP-filter-only work at no measurable
   throughput benefit over B on these workloads. Both are far cheaper than D
   or E/F/G. They remain a visible fixed cost, so avoid putting them on
   health checks and very high-volume trivial routes if throughput per core
   matters.
3. **Use D (Redis rate limiting) when a shared sliding window is required.**
   It is the cheapest way to get cross-worker rate limiting, costing two local
   Redis round trips per request. In the DB app at 10-20 VUs it reduced
   throughput 30-56% versus A once CPU-bound, with Redis CPU only 2-8% of one
   core. Configure Guard's Redis connection pool above peak concurrent
   requests per worker: with the default unset (`None`, redis-py pool of 100)
   D/F/G returned 500s at 250 VUs in the isolated suite, which can become user
   visible fail-secure errors. Multi-worker sharing works (checked with two
   workers); remember that fail-open falls back per process, multiplying the
   effective limit by the worker count.
4. **Treat E/F/G penetration detection as an opt-in scanner.** It is the
   dominant cost: 169.8 ms CPU per mixed request at 1 VU, ~10-24 ms per DB
   request at 1 VU depending on endpoint, ~52 RPS for malicious payloads, and
   100-107 RPS per worker for small DB endpoints once saturated. Enable it only
   on routes that need pattern/penetration checks, keep body sizes small
   (782 ms CPU for a 45 KB POST in the isolated mix; larger bodies scale
   further), and do not apply it to health checks, dashboards or every write.
   Because the semantic preprocessor and pattern-performance monitor are always
   active while detection is on, and pattern count/body scanning dominate,
   route-scoped enablement and body-size limits are the effective levers
   available in 8.1.3.
5. **Choose F over G; choose E if Redis is not otherwise needed.** G's pure
   ASGI outer middleware is indistinguishable from F because the detector
   dominates. E (no Redis) is sufficient when rate limiting/IP checks are not
   required; F is the full combination with the 2-op Redis cost. G adds no
   throughput justification for the extra middleware path in these tests.
6. **Do not attribute PostgreSQL latency to Guard.** Queries/request and PG
   server execution time are identical across configs; Guard changes app CPU,
   event-loop lag, client-observed SQL/pool wait and end-to-end latency. When
   capacity planning, remember that Guard's CPU time reduces the number of
   DB round trips a single worker can sustain, so at saturation it amplifies
   tail latency through queueing even when PostgreSQL is lightly loaded.
   Scale workers/processes and size the SQLAlchemy pool accordingly (each
   worker can open up to pool_size + max_overflow = 20 connections here).
7. **Measure on the target workload.** The DB results show that DB latency can
   mask B/D's relative cost at low load and that Guard amplifies queueing at
   CPU saturation. For a DB-heavy service, start from the throughput per core
   and p95/p99 in section 7 rather than applying the isolated JSON percentages
   blindly.

---

## 9. Limitations

- Single machine, single Uvicorn worker for the main suites; k6 shares the
  10-core host with the app and (for D/F/G) Redis and PostgreSQL. k6 CPU is
  reported and flagged when it used more than half the machine.
- Redis runs in a local Docker container on macOS; the app-to-Redis round trip
  includes port-forwarding overhead (about 0.17 ms for a blocking client
  round trip measured from the host). Redis-side latency/CPU numbers are
  measured inside Redis and are independent of that forwarding. Results would
  differ with native localhost Redis, a remote Redis, or TLS.
- 8 s measured windows after 4 s warm-up, 3 repeats per point. Short runs
  cannot capture long-window effects such as keys expiring at 120 s or memory
  fragmentation over hours. For slow configs at 50+ VUs the k6 graceful stop
  can extend the effective window or drop/cancel in-flight large-body
  requests; the tables flag `measured_window_extended_by_graceful_stop` and
  `workload_kinds_censored`, and those rows should not be compared as complete
  workloads.
- k6 stops in-flight requests at a 30 s graceful-stop deadline. Runs with
  penetration detection at high concurrency that drop iterations are flagged;
  their p99 is a lower bound because censored requests are not in the latency
  histogram.
- The benchmark baseline turns off security headers and suspicious-request
  logging, raises the rate limit to 1,000,000/60 s for throughput runs, and
  raises `auto_ban_threshold`. These choices are explicit in every
  `meta.json`; they mean absolute numbers are not a drop-in model of a default
  Guard deployment with headers, logging and a 10/60 s limit enabled.
- Uvicorn is pinned to `--loop asyncio` (no uvloop) to keep the runtime
  identical and dependency-light across configs; uvloop/TLS/HTTP2 and multiple
  workers were not benchmarked in the main matrix (2-worker behaviour is
  covered only by the functional checks).
- Only the endpoints/payload combinations shipped in this project are
  measured. No claim is made about other body shapes, file uploads, streaming
  responses, WebSockets or route-scoped detection.
- The PostgreSQL extension uses a local Docker PostgreSQL 18.7 container with
  `pg_stat_statements` and cgroup sampling. Container cgroup memory includes
  page cache, and timing/sampling is from one host; absolute numbers are
  specific to this setup. Main DB levels (1, 10, 20 VUs) kept the pool mostly
  uncontended but already saturated the single Uvicorn worker for A-D; the
  separate 100-VU saturation suite is reported apart from the main comparison.
  PostgreSQL CPU reached at most 407% of one core (dashboard, A, 20 VUs), so
  "saturation" here means app CPU plus pool/queue pressure, not PostgreSQL
  host saturation.
- DB endpoint averages are medians of 3 repeats; the three `orders_post` 1-VU
  B repeats were rerun after two runs were disturbed by host sleep, and
  analysis/tables/charts use the clean raw metadata. Pool/SQL metrics come
  from the in-process recorder and exclude requests that fail before the
  recorder; with no failed DB requests here, server-side `pg_stat_statements`
  and `pg_stat_activity` provided independent checks. Redis latency
  percentiles are Redis-side command latency, excluding the Docker-forwarding
  round trip.
- In-app SQL/pool-wait metrics are collected only for one worker process and
  exclude failed requests that never reach the recorder; PostgreSQL
  `pg_stat_statements` and `pg_stat_activity` provide independent server-side
  checks. SQLAlchemy client-observed SQL time includes app↔PostgreSQL
  round-trip and asyncpg/event-loop wait, while `pg_stat_statements` measures
  server execution time only; the report keeps these definitions separate.
- No Guard source code was modified. `uv.lock` pins Python dependencies and
  the k6 binary is pinned to v2.4.0 for the recorded run.
