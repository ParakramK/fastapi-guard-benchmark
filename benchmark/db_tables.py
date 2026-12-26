"""Render Markdown tables from results/db/summary.json for REPORT.md.

Usage: uv run python -m benchmark.db_tables
Output: results/db/aggregated/tables.md
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SUMMARY = ROOT / "results" / "db" / "summary.json"
OUT = ROOT / "results" / "db" / "aggregated" / "tables.md"
CONFIGS = ("A", "B", "D", "E", "F", "G")
ENDPOINTS = ("users", "products", "orders_get", "orders_post", "dashboard")


def f(value: Any, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, int):
        return str(value)
    return f"{value:.{digits}f}"


def table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join(["---"] * len(headers)) + "|",
    ]
    lines.extend("| " + " | ".join(r) + " |" for r in rows)
    return "\n".join(lines) + "\n"


def status_mix(r: dict[str, Any]) -> str:
    return (
        f"{r['status_200_median']}/{r['status_400_median']}/"
        f"{r['status_403_median']}/{r['status_429_median']}/"
        f"{r['status_500_median']}/{r['status_other_median']}"
    )


def main() -> None:
    data = json.loads(SUMMARY.read_text(encoding="utf-8"))
    agg: list[dict[str, Any]] = data["aggregate"]
    index = {
        (r["suite"], r["config"], r["endpoint"], r["concurrency"]): r for r in agg
    }
    out: list[str] = ["# Generated PostgreSQL benchmark tables\n"]

    for suite in ("db_main", "db_saturation"):
        rows: list[list[str]] = []
        for endpoint in ENDPOINTS:
            concs = sorted(
                {r["concurrency"] for r in agg
                 if r["suite"] == suite and r["endpoint"] == endpoint}
            )
            for conc in concs:
                base = index.get((suite, "A", endpoint, conc))
                b_rps = base["rps_median"] if base else None
                for config in CONFIGS:
                    r = index.get((suite, config, endpoint, conc))
                    if not r:
                        continue
                    change = (
                        f"{(r['rps_median'] / b_rps - 1) * 100:+.1f}%"
                        if b_rps and r["rps_median"] is not None else "n/a"
                    )
                    rows.append([
                        endpoint, str(conc), str(r.get("workers")), config,
                        f(r["rps_median"], 1), change,
                        f(r["avg_ms_median"], 2), f(r["p50_ms_median"], 2),
                        f(r["p95_ms_median"], 2), f(r["p99_ms_median"], 2),
                        f(r["app_cpu_pct_median"], 1),
                        f(r["cpu_us_per_req_median"], 0),
                        status_mix(r),
                        r["reliability_flags"] or "-",
                    ])
        out.append(f"## {suite}_latency\n")
        out.append(table(
            ["Endpoint", "VUs", "Workers", "Cfg", "RPS", "RPS vs A", "avg ms",
             "p50 ms", "p95 ms", "p99 ms", "app CPU %", "app CPU us/req",
             "200/400/403/429/500/other", "flags"],
            rows,
        ))

        rows = []
        for endpoint in ENDPOINTS:
            concs = sorted(
                {r["concurrency"] for r in agg
                 if r["suite"] == suite and r["endpoint"] == endpoint}
            )
            for conc in concs:
                for config in CONFIGS:
                    r = index.get((suite, config, endpoint, conc))
                    if not r:
                        continue
                    rows.append([
                        endpoint, str(conc), config,
                        f(r["handler_ms_avg_median"], 3),
                        f(r["sql_ms_avg_median"], 3),
                        f(r["sql_ms_p95_median"], 3),
                        f(r["query_ms_avg_median"], 3),
                        f(r["pg_query_exec_ms_per_request_median"], 3),
                        f(r["pool_wait_ms_avg_median"], 3),
                        f(r["pool_wait_ms_p95_median"], 3),
                        f(r["queries_per_request_avg_median"], 2),
                        f(r["pg_query_calls_per_request_median"], 2),
                    ])
        out.append(f"## {suite}_sql_pool\n")
        out.append(table(
            ["Endpoint", "VUs", "Cfg", "handler avg ms", "SQL client avg ms/req",
             "SQL client p95 ms/req", "SQL per query avg ms",
             "PG exec avg ms/req", "pool wait avg ms", "pool wait p95 ms",
             "queries/req", "PG calls/req"],
            rows,
        ))

        rows = []
        for endpoint in ENDPOINTS:
            concs = sorted(
                {r["concurrency"] for r in agg
                 if r["suite"] == suite and r["endpoint"] == endpoint}
            )
            for conc in concs:
                for config in CONFIGS:
                    r = index.get((suite, config, endpoint, conc))
                    if not r:
                        continue
                    rows.append([
                        endpoint, str(conc), config,
                        f(r["pg_cpu_pct_median"], 1),
                        f(r["pg_mem_mean_mb_median"], 1),
                        f(r["pg_mem_peak_mb_median"], 1),
                        f(r["pg_active_mean_median"], 2),
                        f(r["pg_active_max_median"], 1),
                        f(r["pg_idle_mean_median"], 2),
                        f(r["pg_idle_max_median"], 1),
                        f(r["pg_conn_total_mean_median"], 2),
                        f(r["db_errors_median"], 0),
                        f(r["db_pool_timeouts_median"], 0),
                        f(r["redis_ops_per_req_median"], 2),
                        f(r["redis_cpu_pct_median"], 2),
                    ])
        out.append(f"## {suite}_postgres_redis\n")
        out.append(table(
            ["Endpoint", "VUs", "Cfg", "PG CPU %", "PG mem mean MB",
             "PG mem peak MB", "PG active mean", "PG active max",
             "PG idle mean", "PG idle max", "PG conns mean",
             "DB errors", "pool timeouts", "Redis ops/req", "Redis CPU %"],
            rows,
        ))

    rows = []
    for r in agg:
        if r["reliability_flags"]:
            rows.append([
                r["suite"], r["endpoint"], r["config"], str(r["concurrency"]),
                f(r["rps_median"], 1), f(r["p95_ms_median"], 2),
                f(r["pg_cpu_pct_median"], 1), r["reliability_flags"],
            ])
    out.append("## flagged_runs\n")
    out.append(table(
        ["Suite", "Endpoint", "Cfg", "VUs", "RPS", "p95 ms", "PG CPU %", "flags"],
        rows,
    ))

    OUT.write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {OUT} ({len(agg)} aggregates, {len(rows)} flagged)")


if __name__ == "__main__":
    main()
