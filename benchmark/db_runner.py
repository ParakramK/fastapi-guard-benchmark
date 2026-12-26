"""PostgreSQL-backed benchmark runner.

Suites
------
db_main        A, B, D, E, F, G x five endpoints x chosen concurrency levels
db_saturation  same runner at high concurrency to put the database and pool
               under resource pressure (one Uvicorn worker, like db_main)

Raw output: results/db/raw/<suite>/<config>/<endpoint>/c<conc>_r<repeat>/
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import random
import resource
import subprocess
import sys
import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import asyncpg
import psutil
import redis
from sqlalchemy.engine import make_url

from benchmark.db.database import DEFAULT_DATABASE_URL
from benchmark.db.dataset import BASELINE_ORDER_COUNT
from benchmark.runner import (
    AppSampler,
    K6_BIN,
    K6_DIR,
    LAUNCH,
    REDIS_RATE_KEY,
    ROOT,
    redis_snapshot,
    stop_tree,
    summarize_k6,
    summarize_lag,
    tree_cpu_seconds,
    tree_rss_bytes,
    wait_port,
    wait_port_free,
)

DB_RAW_DIR = ROOT / "results" / "db" / "raw"
DEFAULT_REDIS_URL = "redis://127.0.0.1:6390/0"
DEFAULT_PG_CONTAINER = "guard-bench-postgres"
CONFIGS = ("A", "B", "D", "E", "F", "G")
ENDPOINTS = ("users", "products", "orders_get", "orders_post", "dashboard")
REDIS_CONFIGS = {"D", "F", "G"}


@dataclass
class DbRunSpec:
    suite: str
    config: str
    endpoint: str
    concurrency: int
    repeat: int
    workers: int
    note: str = ""


def build_specs(args: argparse.Namespace) -> list[DbRunSpec]:
    selected = set(args.configs.split(",")) if args.configs else set(CONFIGS)
    endpoints = [e.strip() for e in args.endpoints.split(",") if e.strip()]
    specs: list[DbRunSpec] = []
    for conc in args.concurrencies:
        for endpoint in endpoints:
            subset: list[DbRunSpec] = []
            for repeat in range(1, args.repeats + 1):
                for config in CONFIGS:
                    if config not in selected:
                        continue
                    subset.append(
                        DbRunSpec(
                            suite=args.suite,
                            config=config,
                            endpoint=endpoint,
                            concurrency=conc,
                            repeat=repeat,
                            workers=args.workers,
                        )
                    )
            seed = int(
                hashlib.sha256(
                    f"{args.suite}:{endpoint}:{conc}:{args.workers}".encode()
                ).hexdigest()[:8], 16
            )
            random.Random(seed).shuffle(subset)
            specs.extend(subset)
    return specs


def _pg_dsn(url: str) -> str:
    return make_url(url).set(drivername="postgresql").render_as_string(
        hide_password=False
    )


async def _connect_admin(dsn: str, app_name: str) -> asyncpg.Connection:
    return await asyncpg.connect(
        dsn, timeout=5, server_settings={"application_name": app_name}
    )


def pg_stat_statements_reset(dsn: str) -> None:
    async def _run() -> None:
        conn = await _connect_admin(dsn, "bench_runner")
        try:
            await conn.execute("SELECT pg_stat_statements_reset()")
        finally:
            await conn.close()

    asyncio.run(_run())


def pg_stat_statements_snapshot(dsn: str) -> dict[str, Any]:
    async def _run() -> list[dict[str, Any]]:
        conn = await _connect_admin(dsn, "bench_runner")
        try:
            rows = await conn.fetch(
                "SELECT query, calls, total_exec_time, mean_exec_time, rows "
                "FROM pg_stat_statements "
                "WHERE dbid = (SELECT oid FROM pg_database "
                "              WHERE datname = current_database())"
            )
            return [dict(row) for row in rows]
        finally:
            await conn.close()

    raw = asyncio.run(_run())
    statements: list[dict[str, Any]] = []
    markers = ("FROM USERS", "FROM PRODUCTS", "FROM ORDERS", "JOIN USERS",
               "JOIN PRODUCTS", "INSERT INTO ORDERS")
    for row in raw:
        query = " ".join(str(row["query"]).split())
        upper = query.upper()
        if "PG_STAT" in upper:
            continue
        if not any(marker in upper for marker in markers):
            continue
        calls = int(row["calls"] or 0)
        total = float(row["total_exec_time"] or 0.0)
        statements.append({
            "query": query[:240],
            "calls": calls,
            "total_exec_ms": round(total, 4),
            "mean_exec_ms": round(float(row["mean_exec_time"] or 0.0), 6),
            "rows": int(row["rows"] or 0),
        })
    total_calls = sum(s["calls"] for s in statements)
    total_exec = sum(s["total_exec_ms"] for s in statements)
    return {
        "calls": total_calls,
        "total_exec_ms": round(total_exec, 4),
        "mean_exec_ms_per_call": round(total_exec / total_calls, 6)
        if total_calls else None,
        "statements": sorted(statements, key=lambda s: -s["total_exec_ms"]),
    }


async def _reset_orders_async(dsn: str) -> int:
    conn = await _connect_admin(dsn, "bench_runner")
    try:
        async with conn.transaction():
            deleted = await conn.fetchval(
                "WITH gone AS (DELETE FROM orders WHERE id > $1 RETURNING 1) "
                "SELECT COUNT(*) FROM gone",
                BASELINE_ORDER_COUNT,
            )
            await conn.execute(
                "SELECT setval(pg_get_serial_sequence('orders', 'id')::regclass, "
                "$1, true)",
                BASELINE_ORDER_COUNT,
            )
        return int(deleted or 0)
    finally:
        await conn.close()


def reset_orders(dsn: str) -> None:
    asyncio.run(_reset_orders_async(dsn))


class PgActivitySampler(threading.Thread):
    """Samples active/idle app connections from pg_stat_activity at 10 Hz."""

    def __init__(self, dsn: str) -> None:
        super().__init__(daemon=True)
        self.dsn = dsn
        self.stop_event = threading.Event()
        self.samples: list[dict[str, int]] = []
        self.error: str | None = None

    def run(self) -> None:
        try:
            asyncio.run(self._run())
        except Exception as exc:  # pragma: no cover - reported in meta
            self.error = f"{type(exc).__name__}: {exc}"

    async def _run(self) -> None:
        conn = await _connect_admin(self.dsn, "bench_sampler")
        try:
            while not self.stop_event.is_set():
                rows = await conn.fetch(
                    "SELECT state, COUNT(*)::int AS n FROM pg_stat_activity "
                    "WHERE datname = current_database() "
                    "AND application_name = 'bench_app' GROUP BY state"
                )
                self.samples.append(
                    {(r["state"] or "unknown"): int(r["n"]) for r in rows}
                )
                await asyncio.sleep(0.1)
        finally:
            await conn.close()


_CGROUP_SCRIPT = (
    "i=0; while [ $i -lt {iters} ]; do "
    "if [ -r /sys/fs/cgroup/cpu.stat ]; then "
    "while read k v; do "
    "if [ \"$k\" = \"usage_usec\" ]; then echo \"cpu_usec $v\"; break; fi; "
    "done < /sys/fs/cgroup/cpu.stat; "
    "read m < /sys/fs/cgroup/memory.current; echo \"mem_bytes $m\"; "
    "elif [ -r /sys/fs/cgroup/cpuacct/cpuacct.usage ]; then "
    "read ns < /sys/fs/cgroup/cpuacct/cpuacct.usage; "
    "read m < /sys/fs/cgroup/memory/memory.usage_in_bytes; "
    "echo \"cpu_ns $ns\"; echo \"mem_bytes $m\"; "
    "fi; i=$((i+1)); sleep 0.2; "
    "done"
)


class CgroupSampler:
    """Streams container cgroup CPU and memory samples via one docker exec."""

    def __init__(self, container: str, max_seconds: float = 300.0) -> None:
        self.container = container
        # The loop is bounded so the remote shell exits even if signal_stop
        # cannot reach it through docker exec.
        self.iters = max(1, int(max_seconds * 5))
        self.proc: subprocess.Popen[str] | None = None
        self.thread: threading.Thread | None = None
        self.stop_event = threading.Event()
        self.cpu: list[tuple[float, float]] = []
        self.memory: list[tuple[float, int]] = []
        self.error: str | None = None

    def start(self) -> None:
        self.proc = subprocess.Popen(
            ["docker", "exec", self.container, "sh", "-c",
             _CGROUP_SCRIPT.format(iters=self.iters)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self.thread = threading.Thread(target=self._reader, daemon=True)
        self.thread.start()
        deadline = time.time() + 3.0
        while time.time() < deadline:
            if self.cpu and self.memory:
                return
            if self.proc.poll() is not None:
                break
            time.sleep(0.02)
        self.signal_stop()
        stderr = ""
        if self.proc.stderr is not None:
            try:
                stderr = self.proc.stderr.read().strip()
            except Exception:
                pass
        raise RuntimeError(
            f"could not read cgroup stats from container {self.container!r}: "
            f"{self.error or stderr or 'no samples'}"
        )

    def _reader(self) -> None:
        assert self.proc is not None and self.proc.stdout is not None
        try:
            for line in self.proc.stdout:
                parts = line.split()
                if len(parts) != 2:
                    continue
                kind, raw = parts
                now = time.time()
                try:
                    value = float(raw)
                except ValueError:
                    continue
                if kind == "mem_bytes":
                    self.memory.append((now, int(value)))
                elif kind == "cpu_usec":
                    self.cpu.append((now, value))
                elif kind == "cpu_ns":
                    self.cpu.append((now, value / 1000.0))
        except Exception as exc:  # pragma: no cover
            self.error = f"{type(exc).__name__}: {exc}"

    def signal_stop(self) -> None:
        self.stop_event.set()
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()

    def join(self) -> None:
        if self.proc is not None:
            try:
                self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=2)
        if self.thread is not None:
            self.thread.join(timeout=2)

    def summarize(self) -> dict[str, Any]:
        cpu = list(self.cpu)
        memory = [value for _, value in self.memory]
        cpu_seconds = None
        span_seconds = None
        if len(cpu) >= 2 and cpu[-1][0] > cpu[0][0]:
            span_seconds = cpu[-1][0] - cpu[0][0]
            cpu_seconds = (cpu[-1][1] - cpu[0][1]) / 1_000_000.0
        return {
            "cpu_seconds": round(cpu_seconds, 5) if cpu_seconds is not None else None,
            "span_seconds": round(span_seconds, 4) if span_seconds is not None else None,
            "cpu_samples": len(cpu),
            "memory_samples": len(memory),
            "memory_bytes_mean": round(sum(memory) / len(memory))
            if memory else None,
            "memory_bytes_peak": max(memory) if memory else None,
            "memory_bytes_min": min(memory) if memory else None,
            "error": self.error,
        }


def summarize_activity(samples: list[dict[str, int]],
                       error: str | None) -> dict[str, Any]:
    def values(state: str) -> list[int]:
        return [sample.get(state, 0) for sample in samples]

    def summary(vals: list[int]) -> dict[str, float | int | None]:
        if not vals:
            return {"mean": None, "max": None}
        return {"mean": round(sum(vals) / len(vals), 3), "max": max(vals)}

    states = sorted({state for sample in samples for state in sample})
    states_mean = {
        state: round(sum(values(state)) / len(samples), 3)
        for state in states
    } if samples else {}
    total = [sum(sample.values()) for sample in samples]
    return {
        "samples": len(samples),
        "error": error,
        "active": summary(values("active")),
        "idle": summary(values("idle")),
        "idle_in_transaction": summary(values("idle in transaction")),
        "total_connections": summary(total),
        "states_mean": states_mean,
    }


def run_k6_db(*, base_url: str, endpoint: str, vus: int, duration: int,
              summary_path: Path, log_path: Path, timeout: int) -> float:
    env = os.environ.copy()
    env.update({
        "BASE_URL": base_url,
        "ENDPOINT": endpoint,
        "VUS": str(vus),
        "DURATION": f"{duration}s",
    })
    cmd = [str(K6_BIN), "run", "--quiet", "--summary-export",
           str(summary_path), "db_workload.js"]
    with log_path.open("wb") as log:
        subprocess.run(cmd, cwd=K6_DIR, env=env, stdout=log,
                       stderr=subprocess.STDOUT, timeout=timeout, check=True)
    return time.time()


def _http_json(url: str, method: str = "GET", timeout: float = 10.0) -> Any:
    data = b"" if method == "POST" else None
    request = urllib.request.Request(url, data=data, method=method)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _redis_metrics(r: redis.Redis, before: dict[str, Any], after: dict[str, Any],
                   http_reqs: int, effective_wall: float) -> dict[str, Any]:
    def cmd_delta(name: str) -> int:
        return (
            after["cmdstats"].get(name, {}).get("calls", 0)
            - before["cmdstats"].get(name, {}).get("calls", 0)
        )

    total_delta = (
        after["total_commands_processed"] - before["total_commands_processed"]
    )
    evalsha_calls = cmd_delta("cmdstat_evalsha")
    get_calls = cmd_delta("cmdstat_get")
    redis_cpu_delta = (
        (after["used_cpu_sys"] - before["used_cpu_sys"])
        + (after["used_cpu_user"] - before["used_cpu_user"])
    )
    try:
        zcard = int(r.zcard(REDIS_RATE_KEY))
        key_mem = r.memory_usage(REDIS_RATE_KEY)
        key_ttl = r.ttl(REDIS_RATE_KEY)
    except Exception:
        zcard = key_mem = key_ttl = None
    latency_cmds: dict[str, Any] = {}
    for name in ("evalsha", "get", "zadd", "zremrangebyscore", "expire"):
        entry = after["latencystats"].get(name)
        if entry:
            latency_cmds[name] = entry
    return {
        "enabled": True,
        "evalsha_calls": evalsha_calls,
        "get_calls": get_calls,
        "total_commands_delta": total_delta,
        "evalsha_per_request": round(evalsha_calls / http_reqs, 4) if http_reqs else None,
        "get_per_request": round(get_calls / http_reqs, 4) if http_reqs else None,
        "redis_ops_per_request": round((evalsha_calls + get_calls) / http_reqs, 4)
        if http_reqs else None,
        "evalsha_usec_per_call": round(
            (after["cmdstats"].get("cmdstat_evalsha", {}).get("usec", 0)
             - before["cmdstats"].get("cmdstat_evalsha", {}).get("usec", 0))
            / evalsha_calls, 3
        ) if evalsha_calls else None,
        "get_usec_per_call": round(
            (after["cmdstats"].get("cmdstat_get", {}).get("usec", 0)
             - before["cmdstats"].get("cmdstat_get", {}).get("usec", 0))
            / get_calls, 3
        ) if get_calls else None,
        "latency_percentiles_usec": latency_cmds,
        "redis_cpu_seconds": round(redis_cpu_delta, 4),
        "redis_cpu_pct_one_core": round(
            redis_cpu_delta / effective_wall * 100.0
        ) if effective_wall else None,
        "used_memory_before_bytes": before["used_memory"],
        "used_memory_after_bytes": after["used_memory"],
        "used_memory_delta_bytes": after["used_memory"] - before["used_memory"],
        "used_memory_rss_bytes": after["used_memory_rss"],
        "rate_key_memory_bytes": key_mem,
        "rate_key_ttl_seconds": key_ttl,
        "rate_key_zcard_after": zcard,
        "connected_clients_after": after["connected_clients"],
    }


def execute_run(spec: DbRunSpec, args: argparse.Namespace) -> dict[str, Any]:
    run_id = f"c{spec.concurrency}_r{spec.repeat}"
    run_dir = DB_RAW_DIR / spec.suite / spec.config / spec.endpoint / run_id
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
    dsn = _pg_dsn(args.database_url)
    env = os.environ.copy()
    env.update({
        "BENCH_CONFIG": spec.config,
        "BENCH_LAG_FILE": str(lag_path),
        "BENCH_REDIS_URL": args.redis_url,
        "BENCH_DATABASE_URL": args.database_url,
        "PYTHONPATH": str(ROOT) + os.pathsep + env.get("PYTHONPATH", ""),
        "PYTHONUNBUFFERED": "1",
    })

    r = redis.Redis.from_url(args.redis_url, decode_responses=True)
    reset_orders(dsn)
    if uses_redis:
        r.flushdb()
        r.config_resetstat()

    server_log = (run_dir / "server.log").open("wb")
    proc = subprocess.Popen(
        [sys.executable, str(LAUNCH), "--config", spec.config, "--app", "db",
         "--port", str(port), "--workers", str(spec.workers)],
        cwd=ROOT, env=env, stdout=server_log, stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    result: dict[str, Any] = {
        "suite": spec.suite,
        "config": spec.config,
        "endpoint": spec.endpoint,
        "concurrency": spec.concurrency,
        "repeat": spec.repeat,
        "warmup_seconds": args.warmup,
        "measured_seconds": args.duration,
        "workers": spec.workers,
        "note": spec.note,
        "port": port,
        "redis_url": args.redis_url if uses_redis else None,
        "database_url": args.database_url,
        "pg_container": args.pg_container,
        "started_at": time.time(),
    }
    app_sampler: AppSampler | None = None
    pg_activity: PgActivitySampler | None = None
    cgroup: CgroupSampler | None = None
    proc_ps = psutil.Process(proc.pid)
    try:
        result["startup_seconds"] = round(wait_port(port, proc, timeout=30.0), 3)

        # Warm-up: imports, pool fill, PG cache and lazy Guard init.
        run_k6_db(base_url=base_url, endpoint=spec.endpoint, vus=spec.concurrency,
                  duration=args.warmup, summary_path=run_dir / "warmup_summary.json",
                  log_path=run_dir / "warmup.log", timeout=args.warmup + 60)

        # Reset in-process DB metrics and POST-inserted rows before measuring.
        _http_json(f"{base_url}/__bench/db_metrics/reset", method="POST")
        reset_orders(dsn)
        if uses_redis:
            r.flushdb()
            r.config_resetstat()
        pg_stat_statements_reset(dsn)

        lag_start_lines = (
            len(lag_path.read_text(encoding="utf-8").splitlines())
            if lag_path.exists() else 0
        )
        app_cpu_before = tree_cpu_seconds(proc_ps)
        app_rss_before = tree_rss_bytes(proc_ps)
        redis_before = redis_snapshot(r) if uses_redis else None
        rusage_before = resource.getrusage(resource.RUSAGE_CHILDREN)
        app_sampler = AppSampler(proc_ps)
        app_sampler.start()
        pg_activity = PgActivitySampler(dsn)
        pg_activity.start()
        cgroup = CgroupSampler(args.pg_container,
                               max_seconds=args.duration + 60.0)
        cgroup.start()
        measured_start = time.time()
        measured_end = run_k6_db(
            base_url=base_url, endpoint=spec.endpoint, vus=spec.concurrency,
            duration=args.duration, summary_path=run_dir / "k6_summary.json",
            log_path=run_dir / "k6.log", timeout=args.duration + 180,
        )
        # Capture k6 child CPU before reaping the long-lived cgroup docker exec.
        rusage_after = resource.getrusage(resource.RUSAGE_CHILDREN)
        cgroup.signal_stop()
        pg_activity.stop_event.set()
        app_sampler.stop_event.set()
        app_cpu_after = tree_cpu_seconds(proc_ps)
        app_rss_after = tree_rss_bytes(proc_ps)
        redis_after = redis_snapshot(r) if uses_redis else None
        pg_stats = pg_stat_statements_snapshot(dsn)
        cgroup.join()
        cgroup_summary = cgroup.summarize()
        pg_activity.join(timeout=2)
        app_sampler.join(timeout=2)
        activity_summary = summarize_activity(pg_activity.samples, pg_activity.error)
        db_metrics = _http_json(f"{base_url}/__bench/db_metrics")
    finally:
        if cgroup is not None:
            cgroup.signal_stop()
            cgroup.join()
        if pg_activity is not None:
            pg_activity.stop_event.set()
            pg_activity.join(timeout=2)
        if app_sampler is not None:
            app_sampler.stop_event.set()
            app_sampler.join(timeout=2)
        stop_tree(proc)
        server_log.close()
        wait_port_free(port)
        try:
            reset_orders(dsn)
        except Exception:
            pass

    wall = measured_end - measured_start
    k6_summary = json.loads((run_dir / "k6_summary.json").read_text(encoding="utf-8"))
    k6 = summarize_k6(k6_summary["metrics"])
    http_reqs = k6["http_requests"]
    http_rate = k6["http_rate"]
    effective_wall = http_reqs / http_rate if http_rate > 0 else wall

    app_cpu_seconds = max(0.0, app_cpu_after - app_cpu_before)
    k6_cpu_seconds = max(
        0.0,
        (rusage_after.ru_utime - rusage_before.ru_utime)
        + (rusage_after.ru_stime - rusage_before.ru_stime),
    )
    rss_samples = (app_sampler.rss_samples if app_sampler else []) or [app_rss_before]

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
        result["redis"] = _redis_metrics(
            r, redis_before, redis_after, http_reqs, effective_wall
        )
    else:
        result["redis"] = {"enabled": False}

    pg_exec_ms = pg_stats["total_exec_ms"]
    pg_cpu_seconds = cgroup_summary["cpu_seconds"]
    pg_span = cgroup_summary["span_seconds"]
    result["postgres"] = {
        "cgroup": cgroup_summary,
        "cpu_pct_one_core": round(pg_cpu_seconds / pg_span * 100.0, 3)
        if pg_cpu_seconds is not None and pg_span else None,
        "cpu_seconds_in_samples": pg_cpu_seconds,
        "connections": activity_summary,
        "stat_statements": pg_stats,
        "query_exec_ms_per_request": round(pg_exec_ms / http_reqs, 4)
        if http_reqs else None,
        "stat_statements_calls_per_request": round(pg_stats["calls"] / http_reqs, 4)
        if http_reqs else None,
    }
    result["db_metrics"] = db_metrics

    meta_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", default="db_main",
                        choices=["db_main", "db_saturation"])
    parser.add_argument("--configs", default="", help="e.g. A,F; default all six")
    parser.add_argument("--endpoints", default=",".join(ENDPOINTS))
    parser.add_argument("--concurrencies", default="1,10,50")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--warmup", type=int, default=4)
    parser.add_argument("--duration", type=int, default=8)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--redis-url", default=DEFAULT_REDIS_URL)
    parser.add_argument("--database-url", default=DEFAULT_DATABASE_URL)
    parser.add_argument("--pg-container", default=DEFAULT_PG_CONTAINER)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.workers != 1:
        parser.error(
            "--workers must be 1: in-app DB metrics are recorded per process "
            "and the benchmark reports one aggregate snapshot per run"
        )
    args.concurrencies = [int(x) for x in args.concurrencies.split(",") if x.strip()]

    if not K6_BIN.exists():
        raise SystemExit(f"k6 binary not found at {K6_BIN}")
    specs = build_specs(args)
    print(f"Suite={args.suite} runs={len(specs)} endpoints={args.endpoints} "
          f"concurrencies={args.concurrencies} repeats={args.repeats} "
          f"warmup={args.warmup}s measured={args.duration}s workers={args.workers}",
          flush=True)
    started = time.time()
    for idx, spec in enumerate(specs, 1):
        run_id = f"{spec.suite}/{spec.config}/{spec.endpoint}/c{spec.concurrency}_r{spec.repeat}"
        t0 = time.time()
        meta = execute_run(spec, args)
        elapsed = time.time() - t0
        st = meta.get("status_counts", {})
        pg = meta.get("postgres", {})
        dbm = meta.get("db_metrics", {})
        print(
            f"[{idx}/{len(specs)}] {run_id} "
            f"rps={meta.get('http_requests_per_second')} "
            f"cpu={meta.get('app_cpu_pct_one_core')}% "
            f"pg_cpu={pg.get('cpu_pct_one_core')}% "
            f"sql_per_req={dbm.get('sql_total_ms_per_request', {}).get('avg')}ms "
            f"pg_sql_per_req={pg.get('query_exec_ms_per_request')}ms "
            f"st={ {k: v for k, v in st.items() if v} } "
            f"({elapsed:.1f}s, total {(time.time()-started)/60:.1f}m)",
            flush=True,
        )


if __name__ == "__main__":
    main()
