# Technical summary

**Benchmark:** `fastapi-guard` 8.1.3 (`guard-core` 4.4.0) vs plain FastAPI on
an Apple M5 (10 cores, 16 GB, macOS 27.3.1), Python 3.13.12, single Uvicorn
worker with asyncio loop. Two parts: (A) isolated JSON API, no database, and
(B) identical PostgreSQL-backed FastAPI app using SQLAlchemy 2.x async +
asyncpg. No Guard source was modified. Full report: [REPORT.md](REPORT.md);
commands and setup: [README.md](README.md); raw/aggregated data: `results/`.

## Configurations

- **A:** plain FastAPI (no Guard)
- **B:** minimal Guard middleware
- **C:** B + IP filter/banning
- **D:** B + Redis rate limiting
- **E:** B + selective penetration detection
- **F:** B + IP + Redis rate limiting + penetration detection
- **G:** F through Pure ASGI middleware

Baseline disables security headers, agent, dynamic rules and request logging,
and raises the rate limit/ban threshold so the measured cost is the check
pipeline itself. DB setup is identical for every config: same schema, indexes,
seed data (2,000 users / 1,000 products / 50,000 orders), SQL text, transaction
behavior and SQLAlchemy pool (10 + 10 overflow, 30 s timeout). All 288 DB runs
used one worker; 4 s warmup + 8 s measured, 3 repeats. Main DB levels: 1, 10,
20 VUs on five endpoints; a separate 100-VU saturation suite covers A, E, F on
`users` and `dashboard`.

## A. Isolated middleware overhead

Medians of 3 repeats. Full tables include censoring/failure flags.

| Config | c1 RPS (vs A) | c10 RPS (vs A) | c1 avg ms | c10 avg ms | c1 CPU us/req |
|---|---|---|---|---|---|
| A | 4016.9 | 8237.6 | 0.225 | 1.187 | 163.5 |
| B | 1744-1775 (~-56%) | 2772.0 (-66.4%) | 0.54-0.55 | 3.58 | 440-450 |
| C | 1744.1 (-56.6%) | 2706.0 (-67.2%) | 0.549 | 3.666 | 450.3 |
| D | 827.1 (-79.4%) | 1872.8 (-77.3%) | 1.179 | 5.308 | 656.5 |
| E | 5.9 (-99.9%) | 9.9 (-99.9%) | 169.8 | 1001.5 | 171002 |
| F | 5.9 (-99.9%) | 9.9 (-99.9%) | 170.5 | 999.9 | 170817 |
| G | 5.9 (-99.9%) | 9.9 (-99.9%) | 170.1 | 994.3 | 169791 |

Key findings:

- **B and C cost ~0.28 ms CPU per request** and roughly 56-67% throughput once
  measured against A; C is within noise of B.
- **D adds exactly 2.0 Redis operations/request** (1 `GET` + 1 `EVALSHA`) and
  lands around 2.0-2.1k RPS at 50+ VUs. Redis CPU is 6-15% of one core,
  EVALSHA p50 13-23 us / p99 ~90-120 us for D. At 250 VUs D/F/G return 500s
  because Guard leaves redis-py's default 100-connection pool in place
  (`MaxConnectionsError` → fail-secure 500).
- **E/F/G are penetration-scan bound:** ~170 ms CPU per mixed request at 1 VU,
  and the 45 KB POST alone is ~782 ms (vs ~9-29 ms for small requests).
  G gives no consistent benefit over F.
- **High-concurrency E/F/G rows are censored:** at 50 VUs the window extends
  past the graceful stop, and at 100/250 VUs completed requests omit
  `post_large` (and some POSTs). Use flagged rows for queueing evidence, not
  as complete-workload throughput. `workload_kinds_censored` marks them.
- **Rejections:** blacklisted clients get 403 at ~3.9-6.3k RPS; rate-limited
  clients get 5×200 then 429; E/F/G block the malicious payload with 400 at
  ~52 RPS (~19-20 ms CPU each), while legitimate business prose gets 0 false
  positives (all 200). 18/18 resilience checks passed (fail-open/closed,
  shared Redis state across workers, outage behavior).
- **Ablation:** more enabled pattern categories and body scanning increase CPU
  proportionally; disabling body scanning removes the large-body cost but
  misses the body payload. Semantic preprocessing and the per-pattern monitor
  cannot be turned off individually in 8.1.3.

## B. PostgreSQL application overhead

SQL workload is invariant across all configs: queries/req are 1/1/1/3/3 and
`pg_stat_statements` calls/req match exactly for `users/products/orders_get/
orders_post/dashboard`; all 288 DB runs returned 200 with zero DB errors, pool
timeouts or 500s. PostgreSQL execution time per request is unchanged within DB
noise. RPS versus A at 1 / 10 / 20 VUs:

| Endpoint | B | D | E | F | G |
|---|---|---|---|---|---|
| users | -24.6 / -35.5 / -37.2% | -31.7 / -50.3 / -51.7% | -86.8 / -95.9 / -96.1% | -87.8 / -95.9 / -96.2% | -87.7 / -95.9 / -96.1% |
| products | -8.2 / -34.0 / -27.4% | -21.4 / -46.7 / -47.5% | -86.1 / -96.9 / -96.5% | -86.6 / -97.0 / -96.6% | -86.6 / -96.9 / -96.5% |
| orders_get | -25.7 / -37.1 / -37.3% | -38.3 / -52.7 / -56.1% | -86.5 / -95.9 / -95.9% | -87.5 / -95.8 / -95.9% | -87.3 / -95.8 / -95.9% |
| orders_post | -52.8 / -31.8 / -38.8% | -47.5 / -41.9 / -51.1% | -90.7 / -96.8 / -96.7% | -90.9 / -96.8 / -96.8% | -91.1 / -96.7 / -96.7% |
| dashboard | -6.5 / -14.5 / -19.7% | -17.6 / -29.9 / -35.5% | -71.1 / -90.2 / -90.2% | -72.2 / -90.3 / -90.4% | -71.8 / -90.2 / -90.4% |

- **At 1 VU, DB latency masks part of B/D's relative cost:** pre-Guard
  endpoints take 1.4-4.9 ms, so B's sub-millisecond increment is 6.5-52.8%
  depending on endpoint instead of 56% on the 0.2 ms isolated JSON API.
  Absolute CPU still rises (users 466 → 747 us/req for B, 934 for D).
- **At 10/20 VUs the single worker saturates:** B is 14.5-38.8% below A, D
  29.9-56.1%, E/F/G 90-97%. SQL client time inflates with queueing (e.g. users
  E c20: 20.1 ms) while PG execution stays 0.048 ms/request; do not count it
  as database time.
- **E/F/G dominate on every endpoint:** at 1 VU, 9.2-15.5 ms added latency
  (users/products/orders_get), ~25 ms on orders_post, ~12 ms on dashboard; at
  saturation they cap at 103-107 RPS on single-query endpoints and 43 RPS on
  orders_post.
- **Pool/DB resources at main levels:** pool wait p95 mostly <0.2 ms; one
  flagged point D orders_post c20 (avg 1.09 ms, p95 12.93 ms), no timeouts.
  PostgreSQL CPU peaks at 407% of one core (dashboard A c20), memory ~63 MB at
  c1 to ~90-114 MB at c20 (cgroup includes page cache), active connections up
  to 10 / idle up to 17. D/F/G Redis usage stays at 2.00 ops/request, 2-8% of
  one Redis core, no Redis errors.
- **100-VU saturation (separate):** A users/dashboard avg 41/96 ms, p95
  161/271 ms; E/F avg ~960-987 ms, p95 1.22-1.72 s, p99 1.54-2.16 s, with
  event-loop lag and pool wait up to 346 ms avg / 1.1 s p95. PostgreSQL CPU
  under E/F is lower than A on dashboard (58-63% vs 369%), so the app worker,
  not PostgreSQL execution, is the bottleneck. No DB errors/timeouts/500s.
- **Masking vs amplification:** low-concurrency DB latency dilutes B/D's
  relative share; under CPU saturation Guard's work amplifies queueing,
  client-observed SQL/pool wait and p95/p99 tails while PostgreSQL execution
  time itself stays invariant.

## Recommendation

- **A (no Guard)** if no protection is required.
- **B (or C)** for IP filtering only; expect ~56-67% isolated throughput cost
  and 20-39% cost in the DB app at 10-20 VUs.
- **D** when shared Redis rate limiting is required; budget 2 Redis round
  trips per request and configure the Redis connection pool above peak
  concurrency per worker to avoid 500s.
- **E/F/G** as opt-in protection for high-risk, small-payload routes; do not
  enable global penetration detection on health checks, dashboards or large
  bodies. **F** is the full combination; **E** suffices without Redis; **G**
  offers no measurable gain over F in these tests.
- **Size the deployment:** one worker already saturates at 10 VUs for A-D;
  each worker can use up to 20 SQLAlchemy connections here, so scale workers
  and pools deliberately and monitor app CPU, event-loop lag and pool wait
  alongside PostgreSQL execution time.

## Caveats

- Single host, single worker, asyncio loop, local Docker Redis/PostgreSQL;
  k6 shares the host. Numbers are specific to this environment.
- Results use the benchmark baseline (no security headers/logging, high rate
  limit and ban threshold); defaults will differ.
- Isolated high-concurrency E/F/G numbers are right-censored by k6 graceful
  stop; see `workload_kinds_censored` and `measured_window_extended_by_graceful_stop`
  flags and tables in `results/aggregated/tables.md` and
  `results/db/aggregated/tables.md`.
- DB "saturation" is high concurrency on the same single worker, not
  PostgreSQL host saturation; main and saturation results are kept separate.
