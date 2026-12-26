"""Aggregate PostgreSQL benchmark runs.

Reads   results/db/raw/<suite>/<config>/<endpoint>/c<conc>_r<repeat>/meta.json
Writes  results/db/aggregated/{raw_runs,aggregate,comparison_vs_A}.csv
        results/db/summary.json
"""
from __future__ import annotations

import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

from benchmark.analysis import median, minmax, write_csv

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "results" / "db" / "raw"
OUT_DIR = ROOT / "results" / "db" / "aggregated"
CONFIGS = ("A", "B", "D", "E", "F", "G")
STATUSES = ("200", "400", "403", "429", "500", "other")
K6_HALF_MACHINE_PCT = 500.0
# PostgreSQL runs as a multi-process server; cgroup CPU is % of one core.
POSTGRES_CPU_HIGH_PCT = 600.0
POOL_WAIT_HIGH_P95_MS = 5.0

METRIC_KEYS = [
    "rps", "rps_wall", "avg_ms", "p50_ms", "p90_ms", "p95_ms", "p99_ms",
    "max_ms", "error_rate", "app_cpu_pct", "cpu_us_per_req", "rss_mean_mb",
    "rss_peak_mb", "k6_cpu_pct", "loop_lag_mean_ms", "loop_lag_p95_ms",
    "loop_lag_max_ms", "effective_measured_seconds", "dropped_iterations",
    "http_requests",
    "sql_ms_avg", "sql_ms_p50", "sql_ms_p95", "sql_ms_p99", "sql_ms_max",
    "query_ms_avg", "query_ms_p50", "query_ms_p95", "query_ms_p99",
    "pool_wait_ms_avg", "pool_wait_ms_p50", "pool_wait_ms_p95",
    "pool_wait_ms_p99", "pool_wait_ms_max",
    "handler_ms_avg", "handler_ms_p50", "handler_ms_p95", "handler_ms_p99",
    "queries_per_request_avg", "db_recorded_requests", "db_query_count",
    "db_query_exec_ms_total", "db_errors", "db_pool_timeouts",
    "db_pool_checked_out_end", "db_pool_size_end",
    "pg_query_exec_ms_total", "pg_query_exec_ms_per_request",
    "pg_query_exec_ms_avg_per_call", "pg_query_calls",
    "pg_query_calls_per_request", "pg_cpu_pct", "pg_cpu_seconds",
    "pg_mem_mean_mb", "pg_mem_peak_mb", "pg_active_mean", "pg_active_max",
    "pg_idle_mean", "pg_idle_max", "pg_conn_total_mean", "pg_conn_total_max",
    "redis_ops_per_req", "redis_evalsha_per_req", "redis_get_per_req",
    "redis_evalsha_p50_us", "redis_evalsha_p99_us", "redis_get_p50_us",
    "redis_get_p99_us", "redis_cpu_pct", "redis_used_memory_rss_bytes",
    "redis_rate_key_memory_bytes", "redis_key_zcard", "redis_connected_clients",
]


def _stat(d: dict[str, Any], key: str, field: str) -> float | None:
    value = (d or {}).get(key, {}).get(field)
    return float(value) if value is not None else None


def load_runs() -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    for meta_path in sorted(RAW_DIR.glob("*/*/*/c*_r*/meta.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        k6 = meta.get("k6", {})
        dur = k6.get("http_req_duration", {})
        status = meta.get("status_counts", {})
        lag = meta.get("event_loop_lag", {})
        redis = meta.get("redis", {})
        pg = meta.get("postgres", {})
        dbm = meta.get("db_metrics", {})
        cgroup = pg.get("cgroup", {})
        connections = pg.get("connections", {})
        stats = pg.get("stat_statements", {})
        pool_state = dbm.get("pool_state_at_snapshot", {})
        row: dict[str, Any] = {
            "suite": meta["suite"],
            "config": meta["config"],
            "endpoint": meta["endpoint"],
            "concurrency": meta["concurrency"],
            "repeat": meta["repeat"],
            "workers": meta.get("workers"),
            "warmup_seconds": meta.get("warmup_seconds"),
            "measured_seconds": meta.get("measured_seconds"),
            "effective_measured_seconds": meta.get("effective_measured_seconds"),
            "http_requests": k6.get("http_requests"),
            "dropped_iterations": k6.get("dropped_iterations", 0),
            "rps": meta.get("http_requests_per_second"),
            "rps_wall": meta.get("http_requests_per_second_wall"),
            "avg_ms": dur.get("avg_ms"),
            "min_ms": dur.get("min_ms"),
            "p50_ms": dur.get("med_ms"),
            "p90_ms": dur.get("p90_ms"),
            "p95_ms": dur.get("p95_ms"),
            "p99_ms": dur.get("p99_ms"),
            "max_ms": dur.get("max_ms"),
            "error_rate": meta.get("error_rate"),
            "app_cpu_pct": meta.get("app_cpu_pct_one_core"),
            "app_cpu_s": meta.get("app_cpu_seconds"),
            "cpu_us_per_req": meta.get("app_cpu_us_per_request"),
            "rss_before_mb": meta.get("app_rss_before_mb"),
            "rss_mean_mb": meta.get("app_rss_mean_mb"),
            "rss_peak_mb": meta.get("app_rss_peak_mb"),
            "k6_cpu_pct": meta.get("k6_cpu_pct_one_core"),
            "loop_lag_mean_ms": lag.get("mean_ms"),
            "loop_lag_p95_ms": lag.get("p95_ms"),
            "loop_lag_max_ms": lag.get("max_ms"),
            "redis_enabled": bool(redis.get("enabled")),
            "redis_ops_per_req": redis.get("redis_ops_per_request"),
            "redis_evalsha_per_req": redis.get("evalsha_per_request"),
            "redis_get_per_req": redis.get("get_per_request"),
            "redis_cpu_pct": redis.get("redis_cpu_pct_one_core"),
            "redis_used_memory_rss_bytes": redis.get("used_memory_rss_bytes"),
            "redis_rate_key_memory_bytes": redis.get("rate_key_memory_bytes"),
            "redis_key_zcard": redis.get("rate_key_zcard_after"),
            "redis_connected_clients": redis.get("connected_clients_after"),
            "sql_ms_avg": _stat(dbm, "sql_total_ms_per_request", "avg"),
            "sql_ms_p50": _stat(dbm, "sql_total_ms_per_request", "p50"),
            "sql_ms_p95": _stat(dbm, "sql_total_ms_per_request", "p95"),
            "sql_ms_p99": _stat(dbm, "sql_total_ms_per_request", "p99"),
            "sql_ms_max": _stat(dbm, "sql_total_ms_per_request", "max"),
            "query_ms_avg": _stat(dbm, "query_exec_ms", "avg"),
            "query_ms_p50": _stat(dbm, "query_exec_ms", "p50"),
            "query_ms_p95": _stat(dbm, "query_exec_ms", "p95"),
            "query_ms_p99": _stat(dbm, "query_exec_ms", "p99"),
            "pool_wait_ms_avg": _stat(dbm, "pool_wait_ms", "avg"),
            "pool_wait_ms_p50": _stat(dbm, "pool_wait_ms", "p50"),
            "pool_wait_ms_p95": _stat(dbm, "pool_wait_ms", "p95"),
            "pool_wait_ms_p99": _stat(dbm, "pool_wait_ms", "p99"),
            "pool_wait_ms_max": _stat(dbm, "pool_wait_ms", "max"),
            "handler_ms_avg": _stat(dbm, "handler_ms", "avg"),
            "handler_ms_p50": _stat(dbm, "handler_ms", "p50"),
            "handler_ms_p95": _stat(dbm, "handler_ms", "p95"),
            "handler_ms_p99": _stat(dbm, "handler_ms", "p99"),
            "queries_per_request_avg": _stat(dbm, "queries_per_request", "avg"),
            "db_recorded_requests": dbm.get("recorded_requests"),
            "db_query_count": dbm.get("query_count"),
            "db_query_exec_ms_total": dbm.get("query_exec_ms_total"),
            "db_errors": dbm.get("errors_total"),
            "db_pool_timeouts": dbm.get("pool_timeouts"),
            "db_error_types": json.dumps(dbm.get("error_types", {}), sort_keys=True),
            "db_pool_checked_out_end": pool_state.get("checked_out"),
            "db_pool_size_end": pool_state.get("size"),
            "pg_query_exec_ms_total": stats.get("total_exec_ms"),
            "pg_query_exec_ms_per_request": pg.get("query_exec_ms_per_request"),
            "pg_query_exec_ms_avg_per_call": stats.get("mean_exec_ms_per_call"),
            "pg_query_calls": stats.get("calls"),
            "pg_query_calls_per_request": pg.get("stat_statements_calls_per_request"),
            "pg_cpu_pct": pg.get("cpu_pct_one_core"),
            "pg_cpu_seconds": pg.get("cpu_seconds_in_samples"),
            "pg_mem_mean_mb": round(cgroup["memory_bytes_mean"] / 1048576, 3)
            if cgroup.get("memory_bytes_mean") else None,
            "pg_mem_peak_mb": round(cgroup["memory_bytes_peak"] / 1048576, 3)
            if cgroup.get("memory_bytes_peak") else None,
            "pg_cgroup_error": cgroup.get("error"),
            "pg_activity_error": connections.get("error"),
            "pg_active_mean": (connections.get("active") or {}).get("mean"),
            "pg_active_max": (connections.get("active") or {}).get("max"),
            "pg_idle_mean": (connections.get("idle") or {}).get("mean"),
            "pg_idle_max": (connections.get("idle") or {}).get("max"),
            "pg_conn_total_mean": (connections.get("total_connections") or {}).get("mean"),
            "pg_conn_total_max": (connections.get("total_connections") or {}).get("max"),
            "note": meta.get("note", ""),
        }
        for s in STATUSES:
            row[f"status_{s}"] = status.get(s, 0)
        lat = redis.get("latency_percentiles_usec", {}) if isinstance(redis, dict) else {}
        for cmd in ("evalsha", "get"):
            entry = lat.get(cmd, {})
            for pct in ("p50", "p99"):
                row[f"redis_{cmd}_{pct}_us"] = entry.get(pct)
        runs.append(row)
    return runs


def aggregate(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str, str, int], list[dict[str, Any]]] = defaultdict(list)
    for row in runs:
        groups[(row["suite"], row["config"], row["endpoint"], row["concurrency"])].append(row)
    agg: list[dict[str, Any]] = []
    for (suite, config, endpoint, conc), rows in sorted(groups.items()):
        out: dict[str, Any] = {
            "suite": suite,
            "config": config,
            "endpoint": endpoint,
            "concurrency": conc,
            "workers": rows[0].get("workers"),
            "repeats": len(rows),
            "measured_seconds": rows[0].get("measured_seconds"),
        }
        for key in METRIC_KEYS:
            values = [r.get(key) for r in rows]
            med = median(values)
            lo, hi = minmax(values)
            out[f"{key}_median"] = med
            out[f"{key}_min"] = lo
            out[f"{key}_max"] = hi
            if med not in (None, 0) and lo is not None and hi is not None:
                out[f"{key}_spread_pct"] = round((hi - lo) / abs(med) * 100.0, 3)
        for s in STATUSES:
            values = [r.get(f"status_{s}", 0) for r in rows]
            out[f"status_{s}_median"] = int(statistics.median(values)) if values else 0
            out[f"status_{s}_max"] = int(max(values)) if values else 0

        flags: list[str] = []
        rps_med = out["rps_median"] or 0.0
        rps_spread = out.get("rps_spread_pct")
        p95_spread = out.get("p95_ms_spread_pct")
        if (rps_spread is not None and rps_spread > 10.0) or (
            p95_spread is not None and p95_spread > 15.0
            and (out["p95_ms_median"] or 0) > 0.1
        ):
            flags.append("repeat_variance_high")
        if out["app_cpu_pct_median"] is not None and out["app_cpu_pct_median"] >= 90.0:
            flags.append("app_cpu_saturated_1core")
        if out["k6_cpu_pct_median"] is not None and out["k6_cpu_pct_median"] >= K6_HALF_MACHINE_PCT:
            flags.append("k6_using_gt_half_machine")
        if out["loop_lag_mean_ms_median"] is not None and out["loop_lag_mean_ms_median"] > 10.0:
            flags.append("event_loop_lag_high")
        if (out.get("dropped_iterations_median") or 0) > 0:
            flags.append("latency_right_censored_by_graceful_stop")
        if (
            out.get("effective_measured_seconds_median") is not None
            and (out.get("measured_seconds") or 0) > 0
            and out["effective_measured_seconds_median"] > out["measured_seconds"] + 5.0
        ):
            flags.append("measured_window_extended_by_graceful_stop")
        if out["pg_cpu_pct_median"] is not None and out["pg_cpu_pct_median"] >= POSTGRES_CPU_HIGH_PCT:
            flags.append("postgres_cpu_high")
        if (
            out["pool_wait_ms_p95_median"] is not None
            and out["pool_wait_ms_p95_median"] > POOL_WAIT_HIGH_P95_MS
        ):
            flags.append("pool_wait_high")
        if (out.get("status_500_max") or 0) > 0:
            flags.append("server_error_responses_observed")
        if (
            (out.get("db_errors_max") or 0) > 0
            or (out.get("db_pool_timeouts_max") or 0) > 0
        ):
            flags.append("db_errors_observed")
        if (out.get("status_other_max") or 0) > 0:
            flags.append("non_http_requests_observed")
        if (out.get("status_429_max") or 0) > 0:
            flags.append("rate_limited_requests_observed")
        if any(r.get("pg_cgroup_error") or r.get("pg_activity_error") for r in rows):
            flags.append("postgres_metric_collection_error")
        if rps_med == 0:
            flags.append("no_requests")
        out["reliability_flags"] = ",".join(flags)
        agg.append(out)
    return agg


def comparison_vs_a(agg: list[dict[str, Any]]) -> list[dict[str, Any]]:
    index = {
        (r["suite"], r["config"], r["endpoint"], r["concurrency"]): r for r in agg
    }
    rows: list[dict[str, Any]] = []
    for suite, config, endpoint, conc in sorted(index):
        if config == "A":
            continue
        base = index.get((suite, "A", endpoint, conc))
        cur = index.get((suite, config, endpoint, conc))
        if not base or not cur:
            continue
        b_rps = base["rps_median"] or 0.0
        c_rps = cur["rps_median"] or 0.0

        def delta(key: str) -> float | None:
            a = base.get(f"{key}_median")
            c = cur.get(f"{key}_median")
            if a is None or c is None:
                return None
            return round(c - a, 4)

        b_avg = base["avg_ms_median"] or 0.0
        c_avg = cur["avg_ms_median"] or 0.0
        rows.append({
            "suite": suite,
            "config": config,
            "endpoint": endpoint,
            "concurrency": conc,
            "workers": cur.get("workers"),
            "rps_A": round(b_rps, 3),
            "rps_config": round(c_rps, 3),
            "throughput_reduction_pct": round((1 - c_rps / b_rps) * 100.0, 3)
            if b_rps else None,
            "avg_ms_A": round(b_avg, 4),
            "avg_ms_config": round(c_avg, 4),
            "delta_avg_ms": round(c_avg - b_avg, 4),
            "latency_overhead_pct_of_A": round((c_avg - b_avg) / b_avg * 100.0, 3)
            if b_avg else None,
            "delta_p50_ms": delta("p50_ms"),
            "delta_p95_ms": delta("p95_ms"),
            "delta_p99_ms": delta("p99_ms"),
            "cpu_pct_A": base["app_cpu_pct_median"],
            "cpu_pct_config": cur["app_cpu_pct_median"],
            "delta_cpu_pct_points": delta("app_cpu_pct"),
            "delta_cpu_us_per_req": delta("cpu_us_per_req"),
            "delta_rss_mean_mb": delta("rss_mean_mb"),
            "delta_handler_ms_avg": delta("handler_ms_avg"),
            "delta_sql_ms_avg": delta("sql_ms_avg"),
            "delta_pool_wait_ms_avg": delta("pool_wait_ms_avg"),
            "delta_pg_query_exec_ms_per_request": delta("pg_query_exec_ms_per_request"),
            "delta_pg_cpu_pct_points": delta("pg_cpu_pct"),
            "sql_ms_avg_A": base["sql_ms_avg_median"],
            "sql_ms_avg_config": cur["sql_ms_avg_median"],
            "pg_query_exec_ms_per_request_A": base["pg_query_exec_ms_per_request_median"],
            "pg_query_exec_ms_per_request_config": cur["pg_query_exec_ms_per_request_median"],
            "pool_wait_ms_avg_A": base["pool_wait_ms_avg_median"],
            "pool_wait_ms_avg_config": cur["pool_wait_ms_avg_median"],
            "redis_ops_per_req": cur["redis_ops_per_req_median"],
            "db_errors_config": cur["db_errors_median"],
            "pool_timeouts_config": cur["db_pool_timeouts_median"],
            "flags_A": base["reliability_flags"],
            "flags_config": cur["reliability_flags"],
        })
    return rows


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    runs = load_runs()
    if not runs:
        raise SystemExit("No raw DB runs found under results/db/raw")
    write_csv(OUT_DIR / "raw_runs.csv", runs)
    agg = aggregate(runs)
    write_csv(OUT_DIR / "aggregate.csv", agg)
    cmp_rows = comparison_vs_a(agg)
    write_csv(OUT_DIR / "comparison_vs_A.csv", cmp_rows)
    (ROOT / "results" / "db" / "summary.json").write_text(
        json.dumps({"aggregate": agg, "comparison_vs_A": cmp_rows},
                   indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(f"runs={len(runs)} aggregates={len(agg)} comparisons={len(cmp_rows)}")
    print(f"wrote {OUT_DIR}")


if __name__ == "__main__":
    main()
