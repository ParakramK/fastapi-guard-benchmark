"""Generate the report charts from results/summary.json.

Usage: uv run python -m benchmark.charts
Output: results/charts/*.png
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
SUMMARY = ROOT / "results" / "summary.json"
CHARTS = ROOT / "results" / "charts"
CONFIGS = list("ABCDEFG")
COLORS = {
    "A": "#1f77b4", "B": "#7f7f7f", "C": "#2ca02c", "D": "#ff7f0e",
    "E": "#d62728", "F": "#9467bd", "G": "#8c564b",
}


def load() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    data = json.loads(SUMMARY.read_text(encoding="utf-8"))
    return data["aggregate"], data["comparison_vs_A"]


def series(agg: list[dict[str, Any]], suite: str, metric: str,
           config: str) -> tuple[list[int], list[float], list[list[float]]]:
    rows = sorted(
        (r for r in agg if r["suite"] == suite and r["config"] == config),
        key=lambda r: r["concurrency"],
    )
    xs = [r["concurrency"] for r in rows]
    ys = [r[f"{metric}_median"] for r in rows]
    lo_hi = [
        [r[f"{metric}_min"] for r in rows],
        [r[f"{metric}_max"] for r in rows],
    ]
    return xs, ys, lo_hi


def plot_throughput(agg: list[dict[str, Any]]) -> None:
    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    for config in CONFIGS:
        xs, ys, (lo, hi) = series(agg, "normal", "rps", config)
        ax.plot(xs, ys, marker="o", color=COLORS[config], label=config, linewidth=1.8)
        ax.fill_between(xs, lo, hi, color=COLORS[config], alpha=0.12)
    ax.set_xscale("log")
    ax.set_xticks([1, 10, 50, 100, 250])
    ax.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
    ax.set_xlabel("Concurrent k6 VUs")
    ax.set_ylabel("Completed requests per second")
    ax.set_title("Normal mixed workload: throughput vs concurrency\n(lines: median of 3 repeats; band: min-max)")
    ax.grid(True, which="both", alpha=0.25)
    ax.legend(ncol=4, fontsize=9, loc="upper right")
    fig.tight_layout()
    fig.savefig(CHARTS / "throughput_normal.png", dpi=150)
    plt.close(fig)


def plot_latency(agg: list[dict[str, Any]]) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.0), sharex=True)
    for ax, metric, title in (
        (axes[0], "avg_ms", "Average request latency"),
        (axes[1], "p95_ms", "p95 request latency"),
    ):
        for config in CONFIGS:
            xs, ys, _ = series(agg, "normal", metric, config)
            ax.plot(xs, ys, marker="o", color=COLORS[config], label=config, linewidth=1.6)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xticks([1, 10, 50, 100, 250])
        ax.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
        ax.set_xlabel("Concurrent k6 VUs")
        ax.set_ylabel("milliseconds (log scale)")
        ax.set_title(title)
        ax.grid(True, which="both", alpha=0.25)
    axes[0].legend(ncol=2, fontsize=9)
    fig.suptitle("Normal mixed workload: total request latency (k6-side, median of 3 repeats)")
    fig.tight_layout()
    fig.savefig(CHARTS / "latency_normal.png", dpi=150)
    plt.close(fig)


def plot_cpu_overhead(cmp_rows: list[dict[str, Any]]) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8), sharex=True)
    groups = (("B", "C", "D"), ("E", "F", "G"))
    for ax, group in zip(axes, groups):
        for config in group:
            rows = sorted(
                (r for r in cmp_rows if r["suite"] == "normal" and r["config"] == config),
                key=lambda r: r["concurrency"],
            )
            xs = [r["concurrency"] for r in rows]
            ys = [r["delta_cpu_us_per_req"] for r in rows]
            ax.plot(xs, ys, marker="o", color=COLORS[config], label=config, linewidth=1.8)
        ax.set_xscale("log")
        ax.set_xticks([1, 10, 50, 100, 250])
        ax.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
        ax.set_xlabel("Concurrent k6 VUs")
        ax.set_ylabel("Added app CPU, microseconds / request")
        ax.grid(True, which="both", alpha=0.25)
        ax.legend(fontsize=9)
    axes[0].set_title("Incremental CPU vs plain FastAPI: minimal / IP / Redis")
    axes[1].set_title("Incremental CPU vs plain FastAPI: penetration / full / pure ASGI")
    fig.suptitle("Guard added CPU per request (normal workload, median of 3 repeats)")
    fig.tight_layout()
    fig.savefig(CHARTS / "cpu_overhead_vs_A.png", dpi=150)
    plt.close(fig)


def plot_redis(agg: list[dict[str, Any]]) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(15.0, 4.6))
    for config in ("D", "F", "G"):
        xs, ys, _ = series(agg, "normal", "redis_cpu_pct", config)
        axes[0].plot(xs, ys, marker="o", color=COLORS[config], label=config)
        _, p50, _ = series(agg, "normal", "redis_evalsha_p50_us", config)
        _, p99, _ = series(agg, "normal", "redis_evalsha_p99_us", config)
        axes[1].plot(xs, p50, marker="o", color=COLORS[config], label=f"{config} p50")
        axes[1].plot(xs, p99, marker="s", linestyle="--", color=COLORS[config], label=f"{config} p99")
        _, mem, _ = series(agg, "normal", "redis_rate_key_memory_bytes", config)
        axes[2].plot(xs, [m / 1024 / 1024 if m is not None else None for m in mem],
                     marker="o", color=COLORS[config], label=config)
    for ax, title, ylabel in (
        (axes[0], "Redis server CPU", "percent of one core"),
        (axes[1], "Redis-side EVALSHA latency", "microseconds"),
        (axes[2], "Rate-limit key size after run", "MiB (sorted set, 1e6 limit/60s)"),
    ):
        ax.set_xscale("log")
        ax.set_xticks([1, 10, 50, 100, 250])
        ax.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
        ax.set_xlabel("Concurrent k6 VUs")
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        ax.grid(True, which="both", alpha=0.25)
        ax.legend(fontsize=8)
    fig.suptitle("Redis behaviour for rate-limited configs (normal workload, median of 3 repeats)")
    fig.tight_layout()
    fig.savefig(CHARTS / "redis_metrics.png", dpi=150)
    plt.close(fig)


def plot_rejected(agg: list[dict[str, Any]]) -> None:
    scenes: list[tuple[str, str, int, str]] = []
    for suite, configs in (
        ("rejected_ip", ["C"]),
        ("rejected_ratelimit", ["D"]),
        ("rejected_malicious", ["A", "E", "F", "G"]),
        ("legit_text", ["A", "E", "F", "G"]),
    ):
        for conc in sorted({r["concurrency"] for r in agg if r["suite"] == suite}):
            if conc not in (10, 100):
                continue
            for config in configs:
                if config == "A" and suite not in ("rejected_malicious", "legit_text"):
                    continue
                scenes.append((suite, config, conc, f"{suite}\n{config} @ {conc} VUs"))
    index = {(r["suite"], r["config"], r["concurrency"]): r for r in agg}
    labels = [s[3] for s in scenes]
    rps = [index[(s[0], s[1], s[2])]["rps_median"] or 0 for s in scenes]
    p95 = [index[(s[0], s[1], s[2])]["p95_ms_median"] or 0 for s in scenes]
    colors = [COLORS[s[1]] for s in scenes]

    fig, axes = plt.subplots(2, 1, figsize=(15.5, 8.0))
    x = range(len(scenes))
    axes[0].bar(x, rps, color=colors)
    axes[0].set_yscale("log")
    axes[0].set_ylabel("requests / second (log scale)")
    axes[0].set_title("Rejected-request and legitimate-text scenarios: throughput")
    axes[0].set_xticks(list(x), labels, rotation=70, ha="right", fontsize=7)
    axes[0].grid(True, axis="y", alpha=0.25)
    axes[1].bar(x, p95, color=colors)
    axes[1].set_yscale("log")
    axes[1].set_ylabel("p95 latency, ms (log scale)")
    axes[1].set_title("Rejected-request and legitimate-text scenarios: p95 latency")
    axes[1].set_xticks(list(x), labels, rotation=70, ha="right", fontsize=7)
    axes[1].grid(True, axis="y", alpha=0.25)
    fig.suptitle("Special suites (median of 3 repeats): A = plain FastAPI baseline")
    fig.tight_layout()
    fig.savefig(CHARTS / "special_suites.png", dpi=150)
    plt.close(fig)


def plot_lag_and_memory(agg: list[dict[str, Any]]) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8))
    for config in CONFIGS:
        xs, ys, _ = series(agg, "normal", "loop_lag_mean_ms", config)
        axes[0].plot(xs, ys, marker="o", color=COLORS[config], label=config)
        xs2, ys2, _ = series(agg, "normal", "rss_mean_mb", config)
        axes[1].plot(xs2, ys2, marker="o", color=COLORS[config], label=config)
    axes[0].set_title("Mean event-loop lag (20 ms sampling)")
    axes[0].set_ylabel("milliseconds")
    axes[1].set_title("App process tree RSS (mean during run)")
    axes[1].set_ylabel("MiB")
    for ax in axes:
        ax.set_xscale("log")
        ax.set_xticks([1, 10, 50, 100, 250])
        ax.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
        ax.set_xlabel("Concurrent k6 VUs")
        ax.grid(True, which="both", alpha=0.25)
        ax.legend(ncol=2, fontsize=9)
    fig.suptitle("Event-loop lag and memory, normal workload (median of 3 repeats)")
    fig.tight_layout()
    fig.savefig(CHARTS / "lag_and_memory.png", dpi=150)
    plt.close(fig)


def main() -> None:
    CHARTS.mkdir(parents=True, exist_ok=True)
    agg, cmp_rows = load()
    plot_throughput(agg)
    plot_latency(agg)
    plot_cpu_overhead(cmp_rows)
    plot_redis(agg)
    plot_rejected(agg)
    plot_lag_and_memory(agg)
    for path in sorted(CHARTS.glob("*.png")):
        print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
