"""Render Markdown tables from results/summary.json into
results/aggregated/tables.md for use in REPORT.md.

Usage: uv run python -m benchmark.tables
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SUMMARY = ROOT / "results" / "summary.json"
ENDPOINTS = ROOT / "results" / "aggregated" / "per_endpoint.csv"
OUT = ROOT / "results" / "aggregated" / "tables.md"
CONFIGS = list("ABCDEFG")


def f(value: Any, digits: int = 2, suffix: str = "") -> str:
    if value is None:
        return "n/a"
    if isinstance(value, str):
        return value
    if isinstance(value, int):
        return f"{value}{suffix}"
    return f"{value:.{digits}f}{suffix}"


def table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |",
             "|" + "|".join(["---"] * len(headers)) + "|"]
    lines.extend("| " + " | ".join(r) + " |" for r in rows)
    return "\n".join(lines) + "\n"


def idx(agg: list[dict[str, Any]]) -> dict[tuple[str, str, int], dict[str, Any]]:
    return {(r["suite"], r["config"], r["concurrency"]): r for r in agg}


def main() -> None:
    data = json.loads(SUMMARY.read_text(encoding="utf-8"))
    agg: list[dict[str, Any]] = data["aggregate"]
    index = idx(agg)
    out: list[str] = ["# Generated tables\n"]

    # Normal throughput & latency
    rows = []
    for conc in (1, 10, 50, 100, 250):
        base = index.get(("normal", "A", conc))
        b_rps = base["rps_median"] if base else None
        for config in CONFIGS:
            r = index.get(("normal", config, conc))
            if not r:
                continue
            change = (
                f"{(r['rps_median'] / b_rps - 1) * 100:+.1f}%"
                if b_rps and r["rps_median"] is not None else "n/a"
            )
            rows.append([
                str(conc), config, f(r["rps_median"], 1), change,
                f(r["avg_ms_median"], 3), f(r["p50_ms_median"], 3),
                f(r["p95_ms_median"], 3), f(r["p99_ms_median"], 3),
                f(r["max_ms_median"], 2),
                f"{r['status_200_median']}/{r['status_400_median']}/"
                f"{r['status_403_median']}/{r['status_429_median']}/"
                f"{r['status_500_median']}",
                r["reliability_flags"] or "-",
            ])
    out.append("## normal_throughput_latency\n")
    out.append(table(
        ["VUs", "Cfg", "RPS", "RPS vs A", "avg ms", "p50 ms", "p95 ms",
         "p99 ms", "max ms", "200/400/403/429/500", "flags"],
        rows,
    ))

    # CPU / memory / lag
    rows = []
    for config in CONFIGS:
        for conc in (1, 10, 50, 100, 250):
            r = index.get(("normal", config, conc))
            if not r:
                continue
            rows.append([
                config, str(conc), f(r["app_cpu_pct_median"], 1),
                f(r["cpu_us_per_req_median"], 1), f(r["rss_mean_mb_median"], 1),
                f(r["rss_peak_mb_median"], 1), f(r["loop_lag_mean_ms_median"], 2),
                f(r["loop_lag_p95_ms_median"], 2), f(r["loop_lag_max_ms_median"], 1),
                f(r["k6_cpu_pct_median"], 1),
                f(r.get("rps_spread_pct"), 1), f(r.get("p95_ms_spread_pct"), 1),
                f(r.get("dropped_iterations_median"), 1),
            ])
    out.append("## normal_cpu_memory_lag\n")
    out.append(table(
        ["Cfg", "VUs", "app CPU % of 1 core", "app CPU us/req", "RSS mean MB",
         "RSS peak MB", "lag mean ms", "lag p95 ms", "lag max ms",
         "k6 CPU % of 1 core", "RPS spread %", "p95 spread %", "dropped iters"],
        rows,
    ))

    # Incremental vs A
    rows = []
    for conc in (1, 10, 50, 100, 250):
        for config in CONFIGS:
            if config == "A":
                continue
            r = index.get(("normal", config, conc))
            a = index.get(("normal", "A", conc))
            if not r or not a:
                continue
            def delta(key: str) -> str:
                rv, av = r.get(f"{key}_median"), a.get(f"{key}_median")
                if rv is None or av is None:
                    return "n/a"
                return f"{rv - av:+.3f}"
            rows.append([
                str(conc), config, delta("avg_ms"), delta("p50_ms"),
                delta("p95_ms"), delta("p99_ms"), delta("cpu_us_per_req"),
                delta("app_cpu_pct"), delta("rss_mean_mb"),
                f(r["redis_ops_per_req_median"], 2)
                if r["redis_ops_per_req_median"] is not None else "-",
            ])
    out.append("## normal_incremental_vs_A\n")
    out.append(table(
        ["VUs", "Cfg", "d avg ms", "d p50 ms", "d p95 ms", "d p99 ms",
         "d CPU us/req", "d CPU pct points", "d RSS MB", "Redis ops/req"],
        rows,
    ))

    # Redis metrics
    rows = []
    for config in ("D", "F", "G"):
        for conc in (1, 10, 50, 100, 250):
            r = index.get(("normal", config, conc))
            if not r:
                continue
            rows.append([
                config, str(conc), f(r["redis_ops_per_req_median"], 2),
                f(r["redis_evalsha_p50_us_median"], 1),
                f(r["redis_evalsha_p99_us_median"], 1),
                f(r["redis_evalsha_us_median"], 1),
                f(r["redis_get_us_median"], 2),
                f(r["redis_cpu_pct_median"], 2),
                f((r["redis_rate_key_memory_bytes_median"] or 0) / 1048576, 2),
                f(r["redis_key_zcard_median"], 0),
                f(r["redis_connected_clients_median"], 0),
            ])
    out.append("## redis_metrics_normal\n")
    out.append(table(
        ["Cfg", "VUs", "ops/req", "EVALSHA p50 us", "EVALSHA p99 us",
         "EVALSHA avg us", "GET avg us", "Redis CPU % of 1 core",
         "rate key MiB", "zcard after", "Redis clients"],
        rows,
    ))

    # Special suites
    rows = []
    for suite in ("rejected_ip", "rejected_ratelimit", "rejected_malicious", "legit_text"):
        for conc in (1, 10, 50, 100, 250):
            for config in CONFIGS:
                r = index.get((suite, config, conc))
                if not r:
                    continue
                rows.append([
                    suite, config, str(conc), f(r["rps_median"], 1),
                    f(r["avg_ms_median"], 2), f(r["p95_ms_median"], 2),
                    f(r["p99_ms_median"], 2), f(r["app_cpu_pct_median"], 1),
                    f(r["cpu_us_per_req_median"], 0),
                    f"{r['status_200_median']}/{r['status_400_median']}/"
                    f"{r['status_403_median']}/{r['status_429_median']}/"
                    f"{r['status_500_median']}",
                    r["reliability_flags"] or "-",
                ])
    out.append("## special_suites\n")
    out.append(table(
        ["Suite", "Cfg", "VUs", "RPS", "avg ms", "p95 ms", "p99 ms",
         "app CPU %", "app CPU us/req", "200/400/403/429/500", "flags"],
        rows,
    ))

    # Per-endpoint (from CSV)
    if ENDPOINTS.exists():
        import csv
        with ENDPOINTS.open(encoding="utf-8") as fh:
            ep = list(csv.DictReader(fh))
        rows = []
        for row in ep:
            if row["suite"] not in ("normal", "legit_text", "rejected_malicious"):
                continue
            if int(row["concurrency"]) not in (1, 10, 100):
                continue
            if row["config"] not in ("A", "E", "F", "G"):
                continue
            rows.append([
                row["suite"], row["config"], row["concurrency"], row["kind"],
                f(float(row["count_median"]), 0) if row["count_median"] else "n/a",
                f(float(row["avg_ms_median"]), 2) if row["avg_ms_median"] else "n/a",
                f(float(row["p95_ms_median"]), 2) if row["p95_ms_median"] else "n/a",
                f(float(row["p99_ms_median"]), 2) if row["p99_ms_median"] else "n/a",
            ])
        out.append("## per_endpoint\n")
        out.append(table(
            ["Suite", "Cfg", "VUs", "Kind", "count", "avg ms", "p95 ms", "p99 ms"],
            rows,
        ))

    # Reliability flags summary
    flagged = [r for r in agg if r["reliability_flags"]]
    rows = [
        [r["suite"], r["config"], str(r["concurrency"]),
         f(r["rps_median"], 1), f(r["p95_ms_median"], 2),
         r["reliability_flags"]]
        for r in flagged
    ]
    out.append("## flagged_runs\n")
    out.append(table(["Suite", "Cfg", "VUs", "RPS", "p95 ms", "flags"], rows))

    OUT.write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {OUT} ({len(agg)} aggregates, {len(flagged)} flagged)")


if __name__ == "__main__":
    main()
