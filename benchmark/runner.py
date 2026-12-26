"""Benchmark runner: launches one app process per measured run, collects
k6 + app + Redis + event-loop-lag metrics, and stores raw JSON per run.

Suites
------
normal               A-G, mixed normal workload, 5 concurrency levels
rejected_ip          C with loopback blacklisted, normal workload (403)
rejected_ratelimit   D with rate_limit=5/60s, normal workload (5x 200 then 429)
rejected_malicious   E, F, G malicious payload (400) + A baseline (200)
legit_text           A, E, F, G legitimate business text with trigger words
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import resource
import signal
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import psutil
import redis

ROOT = Path(__file__).resolve().parent.parent
K6_DIR = ROOT / "k6"
K6_BIN = ROOT / "tools" / "bin" / "k6"
LAUNCH = ROOT / "scripts" / "launch.py"
RAW_DIR = ROOT / "results" / "raw"
DEFAULT_REDIS_URL = "redis://127.0.0.1:6390/0"
REDIS_RATE_KEY = "guard_bench:rate_limit:rate:127.0.0.1"
REDIS_CONFIGS = {"D", "F", "G"}
KINDS = ("health", "get_data", "post_data", "post_large", "legit", "malicious")
STATUS_NAMES = ("200", "400", "403", "429", "500")


@dataclass
class RunSpec:
    suite: str
    config: str
    mode: str
    concurrency: int
    repeat: int
    env: dict[str, str] = field(default_factory=dict)
    note: str = ""


def build_specs(args: argparse.Namespace) -> list[RunSpec]:
    specs: list[RunSpec] = []
    selected = set(args.configs.split(",")) if args.configs else None

    def add(suite: str, configs: list[str], mode: str, concs: list[int],
            env: dict[str, str] | None = None, note: str = "") -> None:
        for conc in concs:
            for repeat in range(1, args.repeats + 1):
                for cfg in configs:
                    if selected and cfg not in selected:
                        continue
                    specs.append(
                        RunSpec(
                            suite=suite,
                            config=cfg,
                            mode=mode,
                            concurrency=conc,
                            repeat=repeat,
                            env=dict(env or {}),
                            note=note,
                        )
                    )

    concs = args.concurrencies
    if args.suite in {"normal", "all"}:
        add("normal", list("ABCDEFG"), "normal", concs)
    if args.suite in {"rejected_ip", "all"}:
        add(
            "rejected_ip", ["C"], "normal", concs,
            env={"BENCH_DENY_CLIENT": "1"},
            note="blacklist includes 127.0.0.0/8; expected 403",
        )
    if args.suite in {"rejected_ratelimit", "all"}:
        add(
            "rejected_ratelimit", ["D"], "normal", concs,
            env={"BENCH_RATE_LIMIT": "5", "BENCH_RATE_WINDOW": "60"},
            note="rate_limit=5/60s; Redis flushed before measured; expected 5x 200 then 429",
        )
    if args.suite in {"rejected_malicious", "all"}:
        add(
            "rejected_malicious", ["E", "F", "G"], "malicious", concs,
            note="expected 400 from penetration detection",
        )
        add(
            "rejected_malicious", ["A"], "malicious",
            [c for c in concs if c in (10, 100)],
            note="plain FastAPI baseline, expected 200",
        )
    if args.suite in {"legit_text", "all"}:
        add(
            "legit_text", ["A", "E", "F", "G"], "legit_text",
            [c for c in concs if c in (10, 100)],
            note="legitimate business prose containing signature-adjacent words",
        )

    if args.suite != "all":
        return _ordered(specs)
    ordered: list[RunSpec] = []
    for suite in ("normal", "rejected_ip", "rejected_ratelimit",
                  "rejected_malicious", "legit_text"):
        ordered.extend(_ordered([s for s in specs if s.suite == suite]))
    return ordered


def _ordered(specs: list[RunSpec]) -> list[RunSpec]:
    """Deterministically interleave configs/repeats per concurrency."""
    by_conc: dict[int, list[RunSpec]] = {}
    for spec in specs:
        by_conc.setdefault(spec.concurrency, []).append(spec)
    result: list[RunSpec] = []
    for conc in sorted(by_conc):
        subset = by_conc[conc]
        seed = int(hashlib.sha256(f"{subset[0].suite}:{conc}".encode()).hexdigest()[:8], 16)
        random.Random(seed).shuffle(subset)
        result.extend(subset)
    return result


def parse_latencystats(raw: dict[str, Any]) -> dict[str, dict[str, float]]:
    result: dict[str, dict[str, float]] = {}
    for name, value in raw.items():
        if not isinstance(value, str):
            continue
        parsed: dict[str, float] = {}
        for part in value.split(","):
            if "=" in part:
                k, v = part.split("=", 1)
                try:
                    parsed[k] = float(v)
                except ValueError:
                    pass
        result[name] = parsed
    return result


def redis_snapshot(r: redis.Redis) -> dict[str, Any]:
    info = r.info()
    mem = r.info("memory")
    cpu = r.info("cpu")
    cmdstats_raw = r.info("commandstats")
    cmdstats: dict[str, dict[str, int]] = {}
    for name, values in cmdstats_raw.items():
        if isinstance(values, dict):
            cmdstats[name] = {
                "calls": int(values.get("calls", 0)),
                "usec": int(values.get("usec", 0)),
            }
    latency_raw = r.info("latencystats")
    latencies: dict[str, dict[str, float]] = {}
    for name, value in latency_raw.items():
        if not name.startswith("latency_percentiles_usec_"):
            continue
        cmd = name.removeprefix("latency_percentiles_usec_")
        if isinstance(value, dict):
            parsed = {}
            for k, v in value.items():
                try:
                    parsed[str(k)] = float(v)
                except (TypeError, ValueError):
                    pass
            latencies[cmd] = parsed
        elif isinstance(value, str):
            parsed = {}
            for part in value.split(","):
                if "=" in part:
                    k, v = part.split("=", 1)
                    try:
                        parsed[k] = float(v)
                    except ValueError:
                        pass
            latencies[cmd] = parsed
    return {
        "ts": time.time(),
        "total_commands_processed": int(info.get("total_commands_processed", 0)),
        "used_cpu_sys": float(cpu.get("used_cpu_sys", 0.0)),
        "used_cpu_user": float(cpu.get("used_cpu_user", 0.0)),
        "used_memory": int(mem.get("used_memory", 0)),
        "used_memory_peak": int(mem.get("used_memory_peak", 0)),
        "used_memory_rss": int(mem.get("used_memory_rss", 0)),
        "connected_clients": int(info.get("connected_clients", 0)),
        "cmdstats": cmdstats,
        "latencystats": latencies,
    }


def tree_cpu_seconds(proc: psutil.Process) -> float:
    total = 0.0
    try:
        procs = [proc] + proc.children(recursive=True)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return 0.0
    for p in procs:
        try:
            ct = p.cpu_times()
            total += ct.user + ct.system
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return total


def tree_rss_bytes(proc: psutil.Process) -> int:
    total = 0
    try:
        procs = [proc] + proc.children(recursive=True)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return 0
    for p in procs:
        try:
            total += p.memory_info().rss
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return total


class AppSampler(threading.Thread):
    def __init__(self, proc: psutil.Process) -> None:
        super().__init__(daemon=True)
        self.proc = proc
        self.stop_event = threading.Event()
        self.rss_samples: list[int] = []

    def run(self) -> None:
        while not self.stop_event.is_set():
            self.rss_samples.append(tree_rss_bytes(self.proc))
            self.stop_event.wait(0.1)


def wait_port(port: int, proc: subprocess.Popen[bytes], timeout: float = 30.0) -> float:
    started = time.time()
    deadline = started + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"server exited early with code {proc.returncode}")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return time.time() - started
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"server did not listen on port {port} within {timeout}s")


def wait_port_free(port: int, timeout: float = 3.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                time.sleep(0.1)
        except OSError:
            return


def stop_tree(proc: subprocess.Popen[bytes], timeout: float = 8.0) -> None:
    try:
        root = psutil.Process(proc.pid)
    except psutil.NoSuchProcess:
        return
    procs = [root] + root.children(recursive=True)
    for p in reversed(procs):
        try:
            p.send_signal(signal.SIGTERM)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    deadline = time.time() + timeout
    while time.time() < deadline and proc.poll() is None:
        time.sleep(0.05)
    if proc.poll() is None:
        for p in reversed(procs):
            try:
                p.kill()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass


def run_k6(*, base_url: str, mode: str, vus: int, duration: int,
           summary_path: Path, log_path: Path, timeout: int) -> float:
    env = os.environ.copy()
    env.update({
        "BASE_URL": base_url,
        "MODE": mode,
        "VUS": str(vus),
        "DURATION": f"{duration}s",
    })
    cmd = [str(K6_BIN), "run", "--quiet", "--summary-export",
           str(summary_path), "workload.js"]
    with log_path.open("wb") as log:
        subprocess.run(cmd, cwd=K6_DIR, env=env, stdout=log,
                       stderr=subprocess.STDOUT, timeout=timeout, check=True)
    return time.time()


def summarize_lag(lag_path: Path, start_lines: int, measured_start: float,
                  measured_end: float) -> dict[str, Any]:
    if not lag_path.exists():
        return {"windows": [], "mean_ms": None, "p95_ms": None, "max_ms": None}
    lines = lag_path.read_text(encoding="utf-8").splitlines()[start_lines:]
    windows = []
    for line in lines:
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if item.get("window_end", 0) >= measured_start and item.get("window_start", 0) <= measured_end:
            windows.append(item)
    if not windows:
        return {"windows": [], "mean_ms": None, "p95_ms": None, "max_ms": None}
    total = sum(w["samples"] for w in windows)
    mean = sum(w["mean_ms"] * w["samples"] for w in windows) / total if total else None
    return {
        "windows": windows,
        "mean_ms": round(mean, 4) if mean is not None else None,
        "p95_ms": max(w["p95_ms"] for w in windows),
        "max_ms": max(w["max_ms"] for w in windows),
    }


def summarize_k6(metrics: dict[str, Any]) -> dict[str, Any]:
    def values(name: str) -> dict[str, float]:
        raw = metrics.get(name, {})
        return {k: v for k, v in raw.items() if isinstance(v, (int, float))}

    overall = values("http_req_duration")
    reqs = values("http_reqs")
    kind_stats: dict[str, dict[str, Any]] = {}
    for kind in KINDS:
        dur = values(f"dur_{kind}")
        count = values(f"count_{kind}").get("count")
        if not dur and not count:
            continue
        kind_stats[kind] = {
            "count": int(count) if count is not None else None,
            "avg_ms": round(dur.get("avg", 0.0), 4) if dur else None,
            "med_ms": round(dur.get("med", 0.0), 4) if dur else None,
            "p90_ms": round(dur.get("p(90)", 0.0), 4) if dur else None,
            "p95_ms": round(dur.get("p(95)", 0.0), 4) if dur else None,
            "p99_ms": round(dur.get("p(99)", 0.0), 4) if dur else None,
            "max_ms": round(dur.get("max", 0.0), 4) if dur else None,
        }
    status_counts = {
        status: int(values(f"status_{status}").get("count", 0))
        for status in STATUS_NAMES
    }
    status_counts["other"] = int(values("status_other").get("count", 0))
    return {
        "http_requests": int(reqs.get("count", 0)),
        "http_rate": float(reqs.get("rate", 0.0)),
        "http_req_failed_rate": float(values("http_req_failed").get("rate", 0.0)),
        "http_req_duration": {
            "avg_ms": round(overall.get("avg", 0.0), 4),
            "min_ms": round(overall.get("min", 0.0), 4),
            "med_ms": round(overall.get("med", 0.0), 4),
            "max_ms": round(overall.get("max", 0.0), 4),
            "p90_ms": round(overall.get("p(90)", 0.0), 4),
            "p95_ms": round(overall.get("p(95)", 0.0), 4),
            "p99_ms": round(overall.get("p(99)", 0.0), 4),
        },
        "status_counts": status_counts,
        "kind_stats": kind_stats,
        "iterations": int(values("iterations").get("count", 0)),
        "dropped_iterations": int(values("dropped_iterations").get("count", 0)),
    }


def execute_run(spec: RunSpec, args: argparse.Namespace) -> dict[str, Any]:
    run_id = f"c{spec.concurrency}_r{spec.repeat}"
    run_dir = RAW_DIR / spec.suite / spec.config / run_id
    meta_path = run_dir / "meta.json"
    if meta_path.exists() and not args.force:
        return json.loads(meta_path.read_text(encoding="utf-8"))

    run_dir.mkdir(parents=True, exist_ok=True)
    for old in ("lag.jsonl", "k6_summary.json", "meta.json", "k6.log",
                "warmup.log", "server.log", "warmup_summary.json"):
        path = run_dir / old
        if path.exists():
            path.unlink()

    port = args.port
    base_url = f"http://127.0.0.1:{port}"
    lag_path = run_dir / "lag.jsonl"
    uses_redis = spec.config in REDIS_CONFIGS
    env = os.environ.copy()
    env.update(spec.env)
    env.update({
        "BENCH_CONFIG": spec.config,
        "BENCH_LAG_FILE": str(lag_path),
        "BENCH_REDIS_URL": args.redis_url,
        "PYTHONPATH": str(ROOT) + os.pathsep + env.get("PYTHONPATH", ""),
        "PYTHONUNBUFFERED": "1",
    })

    r = redis.Redis.from_url(args.redis_url, decode_responses=True)
    if uses_redis:
        r.flushdb()
        r.config_resetstat()

    server_log = (run_dir / "server.log").open("wb")
    proc = subprocess.Popen(
        [sys.executable, str(LAUNCH), "--config", spec.config,
         "--port", str(port), "--workers", str(args.workers)],
        cwd=ROOT, env=env, stdout=server_log, stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    result: dict[str, Any] = {
        "suite": spec.suite,
        "config": spec.config,
        "mode": spec.mode,
        "concurrency": spec.concurrency,
        "repeat": spec.repeat,
        "warmup_seconds": args.warmup,
        "measured_seconds": args.duration,
        "workers": args.workers,
        "env_overrides": spec.env,
        "note": spec.note,
        "port": port,
        "redis_url": args.redis_url if uses_redis else None,
        "started_at": time.time(),
    }
    sampler: AppSampler | None = None
    proc_ps = psutil.Process(proc.pid)
    try:
        result["startup_seconds"] = round(wait_port(port, proc, timeout=30.0), 3)

        # Warm-up (discarded): JIT/import/lazy-init and connection pools.
        run_k6(base_url=base_url, mode=spec.mode, vus=spec.concurrency,
               duration=args.warmup, summary_path=run_dir / "warmup_summary.json",
               log_path=run_dir / "warmup.log", timeout=args.warmup + 60)

        if uses_redis:
            # Measured window starts with an empty rate-limit bucket and
            # zeroed Redis command/latency statistics.
            r.flushdb()
            r.config_resetstat()

        lag_start_lines = (
            len(lag_path.read_text(encoding="utf-8").splitlines())
            if lag_path.exists() else 0
        )
        app_cpu_before = tree_cpu_seconds(proc_ps)
        app_rss_before = tree_rss_bytes(proc_ps)
        redis_before = redis_snapshot(r) if uses_redis else None
        rusage_before = resource.getrusage(resource.RUSAGE_CHILDREN)
        sampler = AppSampler(proc_ps)
        sampler.start()
        measured_start = time.time()
        measured_end = run_k6(
            base_url=base_url, mode=spec.mode, vus=spec.concurrency,
            duration=args.duration, summary_path=run_dir / "k6_summary.json",
            log_path=run_dir / "k6.log", timeout=args.duration + 180,
        )
        sampler.stop_event.set()
        sampler.join(timeout=2)
        app_cpu_after = tree_cpu_seconds(proc_ps)
        app_rss_after = tree_rss_bytes(proc_ps)
        redis_after = redis_snapshot(r) if uses_redis else None
        rusage_after = resource.getrusage(resource.RUSAGE_CHILDREN)
    finally:
        stop_tree(proc)
        server_log.close()
        wait_port_free(port)

    wall = measured_end - measured_start
    k6_summary = json.loads((run_dir / "k6_summary.json").read_text(encoding="utf-8"))
    k6 = summarize_k6(k6_summary["metrics"])
    http_reqs = k6["http_requests"]
    http_rate = k6["http_rate"]
    # k6's rate = count / active test duration; use that as the effective
    # measured window for CPU normalization so process startup is excluded.
    effective_wall = http_reqs / http_rate if http_rate > 0 else wall

    app_cpu_seconds = max(0.0, app_cpu_after - app_cpu_before)
    k6_cpu_seconds = max(
        0.0,
        (rusage_after.ru_utime - rusage_before.ru_utime)
        + (rusage_after.ru_stime - rusage_before.ru_stime),
    )
    rss_samples = sampler.rss_samples or [app_rss_before]

    result.update({
        "finished_at": measured_end,
        "measured_wall_seconds": round(wall, 4),
        "effective_measured_seconds": round(effective_wall, 4),
        "http_requests_per_second": round(http_rate, 3),
        "http_requests_per_second_wall": round(http_reqs / wall, 3) if wall else None,
        "error_rate": round(k6["http_req_failed_rate"], 6),
        "status_counts": k6["status_counts"],
        "accepted_requests": k6["status_counts"]["200"],
        "rejected_4xx_requests": sum(
            k6["status_counts"][s] for s in ("400", "403", "429")
        ) + k6["status_counts"]["other"],
        "server_error_requests": k6["status_counts"]["500"],
        "app_cpu_seconds": round(app_cpu_seconds, 4),
        "app_cpu_pct_one_core": round(app_cpu_seconds / effective_wall * 100.0, 3)
        if effective_wall else None,
        "app_cpu_us_per_request": round(app_cpu_seconds / http_reqs * 1e6, 3)
        if http_reqs else None,
        "app_rss_before_mb": round(app_rss_before / 1024 / 1024, 3),
        "app_rss_mean_mb": round(sum(rss_samples) / len(rss_samples) / 1024 / 1024, 3),
        "app_rss_peak_mb": round(max(rss_samples) / 1024 / 1024, 3),
        "k6_cpu_seconds": round(k6_cpu_seconds, 4),
        "k6_cpu_pct_one_core": round(k6_cpu_seconds / wall * 100.0, 3) if wall else None,
        "event_loop_lag": summarize_lag(lag_path, lag_start_lines, measured_start, measured_end),
        "k6": {k: v for k, v in k6.items() if k not in {"status_counts"}},
    })

    if uses_redis and redis_before is not None and redis_after is not None:
        def cmd_delta(name: str) -> int:
            return (
                redis_after["cmdstats"].get(name, {}).get("calls", 0)
                - redis_before["cmdstats"].get(name, {}).get("calls", 0)
            )

        total_delta = (
            redis_after["total_commands_processed"]
            - redis_before["total_commands_processed"]
        )
        evalsha_calls = cmd_delta("cmdstat_evalsha")
        get_calls = cmd_delta("cmdstat_get")
        redis_cpu_delta = (
            (redis_after["used_cpu_sys"] - redis_before["used_cpu_sys"])
            + (redis_after["used_cpu_user"] - redis_before["used_cpu_user"])
        )
        try:
            zcard = int(r.zcard(REDIS_RATE_KEY))
            key_mem = r.memory_usage(REDIS_RATE_KEY)
            key_ttl = r.ttl(REDIS_RATE_KEY)
        except Exception:
            zcard = key_mem = key_ttl = None
        # Record Redis-side latency between the two snapshots (cumulative within
        # the measured window because CONFIG RESETSTAT ran just before start).
        latency_cmds: dict[str, Any] = {}
        for name in ("evalsha", "get", "zadd", "zremrangebyscore", "expire"):
            entry = redis_after["latencystats"].get(name)
            if entry:
                latency_cmds[name] = entry
        result["redis"] = {
            "enabled": True,
            "evalsha_calls": evalsha_calls,
            "get_calls": get_calls,
            "total_commands_delta": total_delta,
            "evalsha_per_request": round(evalsha_calls / http_reqs, 4) if http_reqs else None,
            "get_per_request": round(get_calls / http_reqs, 4) if http_reqs else None,
            "redis_ops_per_request": round((evalsha_calls + get_calls) / http_reqs, 4)
            if http_reqs else None,
            "evalsha_usec_per_call": round(
                (redis_after["cmdstats"].get("cmdstat_evalsha", {}).get("usec", 0)
                 - redis_before["cmdstats"].get("cmdstat_evalsha", {}).get("usec", 0))
                / evalsha_calls, 3
            ) if evalsha_calls else None,
            "get_usec_per_call": round(
                (redis_after["cmdstats"].get("cmdstat_get", {}).get("usec", 0)
                 - redis_before["cmdstats"].get("cmdstat_get", {}).get("usec", 0))
                / get_calls, 3
            ) if get_calls else None,
            "latency_percentiles_usec": latency_cmds,
            "redis_cpu_seconds": round(redis_cpu_delta, 4),
            "redis_cpu_pct_one_core": round(
                redis_cpu_delta / effective_wall * 100.0, 3
            ) if effective_wall else None,
            "used_memory_before_bytes": redis_before["used_memory"],
            "used_memory_after_bytes": redis_after["used_memory"],
            "used_memory_delta_bytes": redis_after["used_memory"] - redis_before["used_memory"],
            "used_memory_rss_bytes": redis_after["used_memory_rss"],
            "rate_key_memory_bytes": key_mem,
            "rate_key_ttl_seconds": key_ttl,
            "rate_key_zcard_after": zcard,
            "connected_clients_after": redis_after["connected_clients"],
        }
    else:
        result["redis"] = {"enabled": False}

    meta_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--suite", default="normal",
        choices=["normal", "rejected_ip", "rejected_ratelimit",
                 "rejected_malicious", "legit_text", "all"],
    )
    parser.add_argument("--configs", default="", help="comma separated subset, e.g. A,F")
    parser.add_argument("--concurrencies", default="1,10,50,100,250")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--warmup", type=int, default=4)
    parser.add_argument("--duration", type=int, default=8)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--redis-url", default=DEFAULT_REDIS_URL)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    args.concurrencies = [int(x) for x in args.concurrencies.split(",") if x.strip()]

    if not K6_BIN.exists():
        raise SystemExit(f"k6 binary not found at {K6_BIN}")
    specs = build_specs(args)
    print(f"Suite={args.suite} runs={len(specs)} warmup={args.warmup}s "
          f"measured={args.duration}s workers={args.workers}", flush=True)
    started = time.time()
    for idx, spec in enumerate(specs, 1):
        run_id = f"{spec.suite}/{spec.config}/c{spec.concurrency}_r{spec.repeat}"
        t0 = time.time()
        meta = execute_run(spec, args)
        elapsed = time.time() - t0
        st = meta.get("status_counts", {})
        print(
            f"[{idx}/{len(specs)}] {run_id} "
            f"rps={meta.get('http_requests_per_second')} "
            f"cpu={meta.get('app_cpu_pct_one_core')}% "
            f"rss={meta.get('app_rss_mean_mb')}MB "
            f"st={ {k: v for k, v in st.items() if v} } "
            f"({elapsed:.1f}s, total {(time.time()-started)/60:.1f}m)",
            flush=True,
        )


if __name__ == "__main__":
    main()
