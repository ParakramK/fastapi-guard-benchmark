"""Aggregate raw benchmark runs into CSV/JSON summaries.

Reads   results/raw/<suite>/<config>/c<conc>_r<repeat>/meta.json
Writes  results/aggregated/{raw_runs,aggregate,comparison_vs_A,per_endpoint}.csv
        results/summary.json
"""
from __future__ import annotations

import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "results" / "raw"
OUT_DIR = ROOT / "results" / "aggregated"
CONFIGS = list("ABCDEFG")
KINDS = ("health", "get_data", "post_data", "post_large", "legit", "malicious")
STATUSES = ("200", "400", "403", "429", "500", "other")
SUITES = ("normal", "rejected_ip", "rejected_ratelimit", "rejected_malicious", "legit_text")
# The runner's k6 CPU metric is percent of one core. This machine has 10 cores;
# flag runs where k6 used more than half of the machine.
K6_HALF_MACHINE_PCT = 500.0


def median(values: list[float]) -> float | None:
    vals = [float(v) for v in values if v is not None]
    return round(statistics.median(vals), 4) if vals else None


def minmax(values: list[float]) -> tuple[float | None, float | None]:
    vals = [float(v) for v in values if v is not None]
    return (round(min(vals), 4), round(max(vals), 4)) if vals else (None, None)


def load_runs() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    runs: list[dict[str, Any]] = []
    endpoint_rows: list[dict[str, Any]] = []
    for meta_path in sorted(RAW_DIR.glob("*/*/c*_r*/meta.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        k6 = meta.get("k6", {})
        if "dropped_iterations" not in k6:
            summary_path = meta_path.parent / "k6_summary.json"
            if summary_path.exists():
                raw_summary = json.loads(summary_path.read_text(encoding="utf-8"))
                dropped = raw_summary.get("metrics", {}).get("dropped_iterations", {})
                k6["dropped_iterations"] = int(dropped.get("count", 0))
        dur = k6.get("http_req_duration", {})
        status = meta.get("status_counts", {})
        lag = meta.get("event_loop_lag", {})
        redis = meta.get("redis", {})
        kinds = k6.get("kind_stats", {})
        if meta["mode"] == "normal":
            kinds_complete = all(
                (kinds.get(k) or {}).get("count", 0) > 0
                for k in ("health", "get_data", "post_data", "post_large")
            )
        else:
            kinds_complete = None
        row: dict[str, Any] = {
            "suite": meta["suite"],
            "config": meta["config"],
            "concurrency": meta["concurrency"],
            "repeat": meta["repeat"],
            "warmup_seconds": meta["warmup_seconds"],
            "measured_seconds": meta["measured_seconds"],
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
            "redis_evalsha_us": redis.get("evalsha_usec_per_call"),
            "redis_get_us": redis.get("get_usec_per_call"),
            "redis_cpu_pct": redis.get("redis_cpu_pct_one_core"),
            "redis_mem_delta_bytes": redis.get("used_memory_delta_bytes"),
            "redis_used_memory_rss_bytes": redis.get("used_memory_rss_bytes"),
            "redis_rate_key_memory_bytes": redis.get("rate_key_memory_bytes"),
            "redis_key_zcard": redis.get("rate_key_zcard_after"),
            "redis_connected_clients": redis.get("connected_clients_after"),
            "workers": meta.get("workers"),
            "workload_kinds_complete": kinds_complete,
            "note": meta.get("note", ""),
            "env_overrides": json.dumps(meta.get("env_overrides", {}), sort_keys=True),
        }
        for s in STATUSES:
            row[f"status_{s}"] = status.get(s, 0)
        lat = redis.get("latency_percentiles_usec", {}) if isinstance(redis, dict) else {}
        for cmd in ("evalsha", "get"):
            entry = lat.get(cmd, {})
            for pct in ("p50", "p99", "p99.9"):
                key = f"redis_{cmd}_{pct.replace('.', '_')}_us"
                row[key] = entry.get(pct)
        runs.append(row)

        for kind in KINDS:
            ks = k6.get("kind_stats", {}).get(kind)
            if not ks:
                continue
            endpoint_rows.append({
                "suite": meta["suite"],
                "config": meta["config"],
                "concurrency": meta["concurrency"],
                "repeat": meta["repeat"],
                "kind": kind,
                "count": ks.get("count"),
                "avg_ms": ks.get("avg_ms"),
                "p50_ms": ks.get("med_ms"),
                "p90_ms": ks.get("p90_ms"),
                "p95_ms": ks.get("p95_ms"),
                "p99_ms": ks.get("p99_ms"),
                "max_ms": ks.get("max_ms"),
            })
    return runs, endpoint_rows


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def aggregate(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str, int], list[dict[str, Any]]] = defaultdict(list)
    for row in runs:
        groups[(row["suite"], row["config"], row["concurrency"])].append(row)

    agg: list[dict[str, Any]] = []
    metric_keys = [
        "rps", "rps_wall", "avg_ms", "p50_ms", "p90_ms", "p95_ms", "p99_ms",
        "max_ms", "error_rate", "app_cpu_pct", "cpu_us_per_req", "rss_mean_mb",
        "rss_peak_mb", "rss_before_mb", "k6_cpu_pct", "loop_lag_mean_ms",
        "loop_lag_p95_ms", "loop_lag_max_ms", "redis_ops_per_req",
        "redis_evalsha_per_req", "redis_get_per_req", "redis_evalsha_us",
        "redis_get_us", "redis_cpu_pct", "redis_mem_delta_bytes",
        "redis_used_memory_rss_bytes", "redis_rate_key_memory_bytes",
        "redis_key_zcard", "redis_connected_clients", "redis_evalsha_p50_us",
        "redis_evalsha_p99_us", "redis_evalsha_p99_9_us", "redis_get_p50_us",
        "redis_get_p99_us", "redis_get_p99_9_us", "http_requests",
        "effective_measured_seconds", "dropped_iterations",
    ]
    for (suite, config, conc), rows in sorted(groups.items()):
        out: dict[str, Any] = {
            "suite": suite,
            "config": config,
            "concurrency": conc,
            "repeats": len(rows),
            "measured_seconds": rows[0].get("measured_seconds"),
        }
        for key in metric_keys:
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

        flags: list[str] = []
        rps_med = out["rps_median"] or 0.0
        p95_spread = out.get("p95_ms_spread_pct")
        rps_spread = out.get("rps_spread_pct")
        if (rps_spread is not None and rps_spread > 10.0) or (
            p95_spread is not None and p95_spread > 15.0 and (out["p95_ms_median"] or 0) > 0.1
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
        if any(r.get("workload_kinds_complete") is False for r in rows):
            flags.append("workload_kinds_censored")
        if (out.get("status_500_median") or 0) > 0:
            flags.append("server_error_responses_observed")
        if (out.get("status_other_median") or 0) > 0:
            flags.append("non_http_requests_observed")
        if rps_med == 0:
            flags.append("no_requests")
        out["reliability_flags"] = ",".join(flags)
        agg.append(out)
    return agg


def comparison_vs_a(agg: list[dict[str, Any]]) -> list[dict[str, Any]]:
    index = {(r["suite"], r["config"], r["concurrency"]): r for r in agg}
    rows: list[dict[str, Any]] = []
    for suite in ("normal", "rejected_malicious", "legit_text"):
        concs = sorted({r["concurrency"] for r in agg if r["suite"] == suite})
        for config in CONFIGS:
            if config == "A":
                continue
            for conc in concs:
                base = index.get((suite, "A", conc))
                cur = index.get((suite, config, conc))
                if not base or not cur:
                    continue
                b_rps = base["rps_median"] or 0.0
                c_rps = cur["rps_median"] or 0.0
                b_avg, c_avg = base["avg_ms_median"] or 0.0, cur["avg_ms_median"] or 0.0
                b_p95, c_p95 = base["p95_ms_median"] or 0.0, cur["p95_ms_median"] or 0.0
                b_p99, c_p99 = base["p99_ms_median"] or 0.0, cur["p99_ms_median"] or 0.0
                rows.append({
                    "suite": suite,
                    "config": config,
                    "concurrency": conc,
                    "rps_A": round(b_rps, 3),
                    "rps_config": round(c_rps, 3),
                    "rps_ratio_config_over_A": round(c_rps / b_rps, 5) if b_rps else None,
                    "throughput_reduction_pct": round((1 - c_rps / b_rps) * 100.0, 3) if b_rps else None,
                    "avg_ms_A": round(b_avg, 4),
                    "avg_ms_config": round(c_avg, 4),
                    "delta_avg_ms": round(c_avg - b_avg, 4),
                    "p50_ms_A": base["p50_ms_median"],
                    "p50_ms_config": cur["p50_ms_median"],
                    "delta_p50_ms": round((cur["p50_ms_median"] or 0) - (base["p50_ms_median"] or 0), 4),
                    "p95_ms_A": round(b_p95, 4),
                    "p95_ms_config": round(c_p95, 4),
                    "delta_p95_ms": round(c_p95 - b_p95, 4),
                    "p99_ms_A": round(b_p99, 4),
                    "p99_ms_config": round(c_p99, 4),
                    "delta_p99_ms": round(c_p99 - b_p99, 4),
                    "cpu_pct_A": base["app_cpu_pct_median"],
                    "cpu_pct_config": cur["app_cpu_pct_median"],
                    "delta_cpu_pct_points": round(
                        (cur["app_cpu_pct_median"] or 0) - (base["app_cpu_pct_median"] or 0), 3
                    ),
                    "cpu_us_per_req_A": base["cpu_us_per_req_median"],
                    "cpu_us_per_req_config": cur["cpu_us_per_req_median"],
                    "delta_cpu_us_per_req": round(
                        (cur["cpu_us_per_req_median"] or 0) - (base["cpu_us_per_req_median"] or 0), 3
                    ),
                    "rss_mean_mb_A": base["rss_mean_mb_median"],
                    "rss_mean_mb_config": cur["rss_mean_mb_median"],
                    "delta_rss_mean_mb": round(
                        (cur["rss_mean_mb_median"] or 0) - (base["rss_mean_mb_median"] or 0), 3
                    ),
                    "redis_ops_per_req": cur["redis_ops_per_req_median"],
                    "redis_cpu_pct": cur["redis_cpu_pct_median"],
                    "errors_config": cur["status_500_median"],
                    "flags_A": base["reliability_flags"],
                    "flags_config": cur["reliability_flags"],
                })
    return rows


def aggregate_endpoints(endpoint_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str, int, str], list[dict[str, Any]]] = defaultdict(list)
    for row in endpoint_rows:
        groups[(row["suite"], row["config"], row["concurrency"], row["kind"])].append(row)
    out: list[dict[str, Any]] = []
    for (suite, config, conc, kind), rows in sorted(groups.items()):
        out.append({
            "suite": suite,
            "config": config,
            "concurrency": conc,
            "kind": kind,
            "repeats": len(rows),
            "count_median": median([r["count"] for r in rows]),
            "avg_ms_median": median([r["avg_ms"] for r in rows]),
            "p50_ms_median": median([r["p50_ms"] for r in rows]),
            "p90_ms_median": median([r["p90_ms"] for r in rows]),
            "p95_ms_median": median([r["p95_ms"] for r in rows]),
            "p99_ms_median": median([r["p99_ms"] for r in rows]),
            "max_ms_median": median([r["max_ms"] for r in rows]),
        })
    return out


def build_summary(agg: list[dict[str, Any]], cmp_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Compact structure used by charts and the report."""
    return {
        "aggregate": agg,
        "comparison_vs_A": cmp_rows,
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    runs, endpoint_rows = load_runs()
    if not runs:
        raise SystemExit("No raw runs found under results/raw")
    write_csv(OUT_DIR / "raw_runs.csv", runs)
    agg = aggregate(runs)
    write_csv(OUT_DIR / "aggregate.csv", agg)
    cmp_rows = comparison_vs_a(agg)
    write_csv(OUT_DIR / "comparison_vs_A.csv", cmp_rows)
    endpoints = aggregate_endpoints(endpoint_rows)
    write_csv(OUT_DIR / "per_endpoint.csv", endpoints)
    (ROOT / "results" / "summary.json").write_text(
        json.dumps(build_summary(agg, cmp_rows), indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(f"runs={len(runs)} aggregates={len(agg)} comparisons={len(cmp_rows)} "
          f"endpoint_rows={len(endpoints)}")
    print(f"wrote {OUT_DIR}")


if __name__ == "__main__":
    main()
