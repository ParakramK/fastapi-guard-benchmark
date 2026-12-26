"""Generate PostgreSQL benchmark charts from results/db/summary.json.

Usage: uv run python -m benchmark.db_charts
Output: results/charts/db_*.png
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
SUMMARY = ROOT / "results" / "db" / "summary.json"
CHARTS = ROOT / "results" / "charts"
CONFIGS = ("A", "B", "D", "E", "F", "G")
ENDPOINTS = ("users", "products", "orders_get", "orders_post", "dashboard")
COLORS = {
    "A": "#1f77b4", "B": "#7f7f7f", "D": "#ff7f0e", "E": "#d62728",
    "F": "#9467bd", "G": "#8c564b",
}


def load() -> list[dict[str, Any]]:
    return json.loads(SUMMARY.read_text(encoding="utf-8"))["aggregate"]


def series(agg: list[dict[str, Any]], suite: str, endpoint: str, config: str,
           metric: str) -> tuple[list[int], list[float | None]]:
    rows = sorted(
        (r for r in agg if r["suite"] == suite and r["endpoint"] == endpoint
         and r["config"] == config),
        key=lambda r: r["concurrency"],
    )
    return [r["concurrency"] for r in rows], [r[f"{metric}_median"] for r in rows]


def plot_endpoint_metric(agg: list[dict[str, Any]], suite: str, metric: str,
                         title: str, ylabel: str, filename: str,
                         log_y: bool = False) -> None:
    fig, axes = plt.subplots(2, 3, figsize=(16.0, 8.8), sharex=True)
    flat = list(axes.flat)
    for ax, endpoint in zip(flat, ENDPOINTS):
        for config in CONFIGS:
            xs, ys = series(agg, suite, endpoint, config, metric)
            ax.plot(xs, ys, marker="o", color=COLORS[config], label=config,
                    linewidth=1.6)
        ax.set_xscale("log")
        concs = sorted({r["concurrency"] for r in agg
                        if r["suite"] == suite and r["endpoint"] == endpoint})
        if concs:
            ax.set_xticks(concs)
            ax.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
        if log_y:
            ax.set_yscale("log")
        ax.set_title(endpoint)
        ax.set_xlabel("Concurrent k6 VUs")
        ax.set_ylabel(ylabel)
        ax.grid(True, which="both", alpha=0.25)
    flat[-1].axis("off")
    handles, labels = flat[0].get_legend_handles_labels()
    flat[-1].legend(handles, labels, loc="center", ncol=2, fontsize=12)
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(CHARTS / filename, dpi=150)
    plt.close(fig)


def plot_sql_invariance(agg: list[dict[str, Any]]) -> None:
    main = [r for r in agg if r["suite"] == "db_main"]
    if not main:
        return
    concs = sorted({r["concurrency"] for r in main})
    conc = concs[len(concs) // 2]
    rows = {
        (r["endpoint"], r["config"]): r for r in main
        if r["concurrency"] == conc
    }
    fig, axes = plt.subplots(1, 2, figsize=(14.0, 5.2))
    width = 0.12
    x = range(len(ENDPOINTS))
    for ax, metric, title in (
        (axes[0], "sql_ms_avg", "SQLAlchemy-observed SQL execution per request"),
        (axes[1], "pg_query_exec_ms_per_request",
         "PostgreSQL pg_stat_statements execution per request"),
    ):
        for offset, config in enumerate(CONFIGS):
            vals = [
                (rows.get((endpoint, config)) or {}).get(f"{metric}_median") or 0.0
                for endpoint in ENDPOINTS
            ]
            positions = [i + (offset - 2.5) * width for i in x]
            ax.bar(positions, vals, width=width, color=COLORS[config], label=config)
        ax.set_xticks(list(x), ENDPOINTS, rotation=15)
        ax.set_yscale("log")
        ax.set_ylabel("milliseconds (log scale)")
        ax.set_title(title)
        ax.grid(True, axis="y", alpha=0.25)
    axes[0].legend(ncol=3, fontsize=8)
    fig.suptitle(
        f"SQL execution time is invariant across middleware configs "
        f"(db_main, {conc} VUs, median of 3 repeats)"
    )
    fig.tight_layout()
    fig.savefig(CHARTS / "db_sql_invariance.png", dpi=150)
    plt.close(fig)


def plot_sql_vs_latency(agg: list[dict[str, Any]]) -> None:
    main = [r for r in agg if r["suite"] == "db_main"]
    if not main:
        return
    concs = sorted({r["concurrency"] for r in main})
    conc = concs[-1]
    rows = {
        (r["endpoint"], r["config"]): r for r in main
        if r["concurrency"] == conc
    }
    fig, axes = plt.subplots(1, len(ENDPOINTS), figsize=(18.0, 4.2), sharey=True)
    width = 0.16
    for ax, endpoint in zip(axes, ENDPOINTS):
        for offset, config in enumerate(("A", "E", "F", "G")):
            row = rows.get((endpoint, config)) or {}
            vals = [
                row.get("avg_ms_median") or 0.0,
                row.get("sql_ms_avg_median") or 0.0,
                row.get("pg_query_exec_ms_per_request_median") or 0.0,
                row.get("handler_ms_avg_median") or 0.0,
            ]
            positions = [i + (offset - 1.5) * width for i in range(4)]
            ax.bar(positions, vals, width=width, color=COLORS[config],
                   label=config)
        ax.set_xticks(range(4), ["k6 total\navg", "SQL\nclient", "PG\nexec", "handler\navg"],
                      fontsize=8)
        ax.set_yscale("log")
        ax.set_title(endpoint)
        ax.grid(True, axis="y", alpha=0.25)
    axes[0].set_ylabel("milliseconds per request (log scale)")
    axes[0].legend(fontsize=8, title="cfg")
    fig.suptitle(
        f"Client-observed total latency vs SQL time and handler time "
        f"(db_main, {conc} VUs, median of 3 repeats)"
    )
    fig.tight_layout()
    fig.savefig(CHARTS / "db_sql_vs_latency.png", dpi=150)
    plt.close(fig)


def plot_saturation(agg: list[dict[str, Any]]) -> None:
    sat = [r for r in agg if r["suite"] == "db_saturation"]
    if not sat:
        return
    endpoints = sorted({r["endpoint"] for r in sat})
    concs = sorted({r["concurrency"] for r in sat})
    fig, axes = plt.subplots(2, 3, figsize=(16.0, 8.5))
    flat = list(axes.flat)
    metrics = (
        ("rps", "Requests / second"),
        ("p95_ms", "p95 latency, ms"),
        ("pg_cpu_pct", "PostgreSQL CPU, % of one core"),
        ("pool_wait_ms_p95", "Pool wait p95, ms"),
        ("pg_active_max", "Peak active app connections"),
        ("p99_ms", "p99 latency, ms"),
    )
    index = {
        (r["endpoint"], r["config"], r["concurrency"]): r for r in sat
    }
    for ax, (metric, title) in zip(flat, metrics):
        labels = []
        vals = []
        colors = []
        for endpoint in endpoints:
            for conc in concs:
                for config in ("A", "E", "F", "G"):
                    row = index.get((endpoint, config, conc))
                    if not row:
                        continue
                    labels.append(f"{endpoint}\n{config} @{conc}")
                    vals.append(row.get(f"{metric}_median") or 0.0)
                    colors.append(COLORS[config])
        if not vals:
            ax.axis("off")
            continue
        x = range(len(vals))
        ax.bar(x, vals, color=colors)
        ax.set_xticks(list(x), labels, rotation=70, ha="right", fontsize=6)
        ax.set_title(title)
        ax.grid(True, axis="y", alpha=0.25)
    present = sorted({r["config"] for r in sat})
    handles = [plt.Rectangle((0, 0), 1, 1, color=COLORS[c]) for c in present]
    fig.legend(handles, present, loc="lower center", ncol=len(present), fontsize=11)
    fig.suptitle("Saturation suite: behaviour under resource pressure (median of 3 repeats)")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(CHARTS / "db_saturation.png", dpi=150)
    plt.close(fig)


def main() -> None:
    CHARTS.mkdir(parents=True, exist_ok=True)
    agg = load()
    plot_endpoint_metric(
        agg, "db_main", "rps",
        "PostgreSQL app: throughput per endpoint (median of 3 repeats)",
        "requests / second", "db_throughput_by_endpoint.png",
    )
    plot_endpoint_metric(
        agg, "db_main", "p95_ms",
        "PostgreSQL app: p95 total request latency per endpoint (median of 3 repeats)",
        "milliseconds (log scale)", "db_p95_by_endpoint.png", log_y=True,
    )
    plot_endpoint_metric(
        agg, "db_main", "app_cpu_pct",
        "PostgreSQL app: app CPU per endpoint (median of 3 repeats)",
        "% of one core", "db_cpu_by_endpoint.png",
    )
    plot_sql_invariance(agg)
    plot_sql_vs_latency(agg)
    plot_saturation(agg)
    for path in sorted(CHARTS.glob("db_*.png")):
        print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
