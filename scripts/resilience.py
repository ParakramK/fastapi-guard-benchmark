#!/usr/bin/env python3
"""Functional, multi-worker and Redis-outage checks (live Uvicorn servers).

Requires the Redis container (default name guard-bench-redis, port 6390) and
stops/starts it to exercise outage behaviour. Writes results/checks.json.

Usage: uv run python scripts/resilience.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import httpx
import redis

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from benchmark.payloads import (  # noqa: E402
    large_post_payload,
    legit_suspicious_text_payload,
    malicious_payload,
    small_post_payload,
)
from benchmark.runner import (  # noqa: E402
    DEFAULT_REDIS_URL,
    LAUNCH,
    wait_port,
    wait_port_free,
    stop_tree,
)

OUT_DIR = ROOT / "results" / "checks"
REDIS_CONTAINER = os.environ.get("BENCH_REDIS_CONTAINER", "guard-bench-redis")
PORT = 8091
CHECKS: list[dict[str, Any]] = []


def record(name: str, expected: Any, actual: Any, passed: bool, detail: Any = None) -> None:
    entry = {"name": name, "expected": expected, "actual": actual,
             "passed": bool(passed)}
    if detail is not None:
        entry["detail"] = detail
    CHECKS.append(entry)
    print(f"[{'PASS' if passed else 'FAIL'}] {name}: expected={expected} actual={actual}",
          flush=True)


def redis_client() -> redis.Redis:
    return redis.Redis.from_url(DEFAULT_REDIS_URL, decode_responses=True)


def docker(action: str) -> None:
    subprocess.run(["docker", action, REDIS_CONTAINER], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def wait_redis(up: bool, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            if up:
                if redis_client().ping():
                    return
            else:
                try:
                    redis_client().ping()
                except redis.exceptions.ConnectionError:
                    return
        except Exception as exc:  # noqa: BLE001
            last_error = exc
        time.sleep(0.2)
    raise RuntimeError(f"Redis did not become {'up' if up else 'down'}: {last_error}")


@contextmanager
def live_server(config: str, *, env: dict[str, str] | None = None,
                workers: int = 1, name: str = "run") -> Iterator[str]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    log_path = OUT_DIR / f"{name}.log"
    full_env = os.environ.copy()
    full_env.update({
        "BENCH_CONFIG": config,
        "BENCH_REDIS_URL": DEFAULT_REDIS_URL,
        "PYTHONPATH": str(ROOT) + os.pathsep + full_env.get("PYTHONPATH", ""),
        "PYTHONUNBUFFERED": "1",
    })
    full_env.update(env or {})
    with log_path.open("wb") as log:
        proc = subprocess.Popen(
            [sys.executable, str(LAUNCH), "--config", config,
             "--port", str(PORT), "--workers", str(workers)],
            cwd=ROOT, env=full_env, stdout=log, stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            wait_port(PORT, proc, timeout=30.0)
            yield f"http://127.0.0.1:{PORT}"
        finally:
            stop_tree(proc)
            wait_port_free(PORT)
            log.close()


def post(client: httpx.Client, url: str, payload: dict[str, Any]) -> httpx.Response:
    return client.post(url, json=payload)


def functional_matrix() -> None:
    payloads = {
        "small_post": ("/api/data", small_post_payload(), 200),
        "large_post": ("/api/large", large_post_payload(), 200),
        "legit_text": ("/api/data", legit_suspicious_text_payload(), 200),
        "malicious": ("/api/data", malicious_payload(), None),
        "get_data": ("/api/data", None, 200),
        "health": ("/health", None, 200),
    }
    for config in "ABCEFG":
        redis_client().flushdb()
        with live_server(config, name=f"functional_{config}") as base:
            with httpx.Client(timeout=60.0) as client:
                actual: dict[str, Any] = {}
                bodies: dict[str, Any] = {}
                for pname, (path, payload, expected) in payloads.items():
                    if payload is None:
                        r = client.get(base + path)
                    else:
                        r = client.post(base + path, json=payload)
                    actual[pname] = r.status_code
                    if pname == "malicious" and r.status_code != 200:
                        try:
                            bodies[pname] = r.json()
                        except Exception:  # noqa: BLE001
                            bodies[pname] = r.text[:300]
                expected_all = {
                    k: (expected if expected is not None else (400 if config in "EFG" else 200))
                    for k, (_, _, expected) in payloads.items()
                }
                record(f"functional_{config}", expected_all, actual, actual == expected_all,
                       {"rejection_body": bodies} if bodies else None)

    # Rejected client (loopback blacklisted) on config C.
    redis_client().flushdb()
    with live_server("C", env={"BENCH_DENY_CLIENT": "1"}, name="functional_C_deny") as base:
        with httpx.Client(timeout=30.0) as client:
            r = client.get(base + "/health")
            try:
                body_c: Any = r.json()
            except Exception:  # noqa: BLE001
                body_c = r.text[:300]
            record("ip_blacklist_deny_403", 403, r.status_code, r.status_code == 403,
                   {"body": body_c})

    # Rate limiting with Redis (config D, 3 requests / 60s).
    redis_client().flushdb()
    with live_server("D", env={"BENCH_RATE_LIMIT": "3", "BENCH_RATE_WINDOW": "60"},
                     name="functional_D_ratelimit") as base:
        with httpx.Client(timeout=30.0) as client:
            codes = [client.get(base + "/health").status_code for _ in range(6)]
            record("redis_rate_limit_3_per_60s", [200, 200, 200, 429, 429, 429],
                   codes, codes == [200, 200, 200, 429, 429, 429])
            r = client.get(base + "/health")
            try:
                body: Any = r.json()
            except Exception:  # noqa: BLE001
                body = r.text[:300]
            record("rate_limit_429_body_recorded", 429, r.status_code, r.status_code == 429,
                   {"body": body})


def concurrent_requests(base: str, path: str, n: int, workers: int = 24,
                        timeout: float = 30.0) -> list[int]:
    def one(_: int) -> int:
        with httpx.Client(timeout=timeout) as client:
            return client.get(base + path).status_code

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(one, range(n)))


def shared_state_checks() -> None:
    # Redis-backed shared state across 2 workers: 5/60s total, not per worker.
    redis_client().flushdb()
    with live_server("D", env={"BENCH_RATE_LIMIT": "5", "BENCH_RATE_WINDOW": "60"},
                     workers=2, name="multiwoker_redis_shared") as base:
        time.sleep(1.0)
        codes = concurrent_requests(base, "/health", 30)
        count200 = codes.count(200)
        count429 = codes.count(429)
        record("multiworker_redis_shared_limit", "exactly 5 accepted across 2 workers",
               {"200": count200, "429": count429},
               count200 == 5 and count429 == 25)

    # In-memory fallback with Redis down and redis_fail_open=True.
    docker("stop")
    wait_redis(False)
    try:
        with live_server("D", env={
            "BENCH_RATE_LIMIT": "5", "BENCH_RATE_WINDOW": "60",
            "BENCH_REDIS_FAIL_OPEN": "1",
        }, workers=2, name="multiwoker_memory_fallback") as base:
            time.sleep(1.0)
            codes = concurrent_requests(base, "/health", 40, workers=30)
            count200 = codes.count(200)
            count429 = codes.count(429)
            count5xx = sum(1 for c in codes if c >= 500)
            record("fail_open_memory_fallback_2_workers",
                   "no 5xx; accepted <= 10 (2 workers x 5); 429 for the rest",
                   {"200": count200, "429": count429, "5xx": count5xx},
                   count5xx == 0 and 5 <= count200 <= 10 and count429 + count200 == 40)
    finally:
        docker("start")
        wait_redis(True)


def outage_checks() -> None:
    # Cold start, fail-closed default, Redis down.
    docker("stop")
    wait_redis(False)
    try:
        with live_server("D", env={"BENCH_RATE_LIMIT": "100"},
                         name="outage_cold_fail_closed") as base:
            with httpx.Client(timeout=30.0) as client:
                codes = []
                for _ in range(3):
                    try:
                        codes.append(client.get(base + "/health").status_code)
                    except httpx.HTTPError as exc:
                        codes.append(type(exc).__name__)
                record("cold_start_redis_down_fail_closed",
                       "requests rejected (5xx, no 200)", codes,
                       all(isinstance(c, int) and c >= 500 for c in codes))

        # Cold start, fail-open, Redis down.
        with live_server("D", env={
            "BENCH_RATE_LIMIT": "3", "BENCH_RATE_WINDOW": "60",
            "BENCH_REDIS_FAIL_OPEN": "1",
        }, name="outage_cold_fail_open") as base:
            with httpx.Client(timeout=30.0) as client:
                codes = [client.get(base + "/health").status_code for _ in range(5)]
                record("cold_start_redis_down_fail_open",
                       "[200, 200, 200, 429, 429]", codes,
                       codes == [200, 200, 200, 429, 429])
    finally:
        docker("start")
        wait_redis(True)

    # Warm outage, fail-closed default, configs D (rate limit) and F (full).
    for config in ("D", "F"):
        redis_client().flushdb()
        with live_server(config, env={"BENCH_RATE_LIMIT": "1000"},
                         name=f"outage_warm_fail_closed_{config}") as base:
            with httpx.Client(timeout=30.0) as client:
                warm_code = client.get(base + "/health").status_code
                docker("stop")
                wait_redis(False)
                try:
                    codes = []
                    for _ in range(3):
                        t0 = time.time()
                        try:
                            r = client.get(base + "/health", timeout=60.0)
                            codes.append({"status": r.status_code,
                                          "seconds": round(time.time() - t0, 3)})
                        except httpx.HTTPError as exc:
                            codes.append({"error": type(exc).__name__,
                                          "seconds": round(time.time() - t0, 3)})
                    record(
                        f"warm_outage_redis_down_fail_closed_{config}",
                        "warmup request 200, then 5xx/error while Redis is down",
                        {"warm_code": warm_code, "outage": codes},
                        warm_code == 200 and all(
                            (isinstance(c, dict) and (
                                c.get("status", 0) >= 500 or "error" in c))
                            for c in codes
                        ),
                    )
                finally:
                    docker("start")
                    wait_redis(True)
                recovery: list[int] = []
                for _ in range(30):
                    try:
                        recovery.append(client.get(base + "/health").status_code)
                        break
                    except httpx.HTTPError:
                        time.sleep(0.2)
                record(f"warm_outage_recovery_{config}", "200 after Redis returns",
                       recovery, recovery == [200])

    # Warm outage, fail-open fallback, config D.
    redis_client().flushdb()
    with live_server("D", env={
        "BENCH_RATE_LIMIT": "3", "BENCH_RATE_WINDOW": "60",
        "BENCH_REDIS_FAIL_OPEN": "1",
    }, name="outage_warm_fail_open") as base:
        with httpx.Client(timeout=30.0) as client:
            warm_code = client.get(base + "/health").status_code
            docker("stop")
            wait_redis(False)
            try:
                codes = []
                for _ in range(5):
                    try:
                        codes.append(client.get(base + "/health", timeout=30.0).status_code)
                    except httpx.HTTPError as exc:
                        codes.append(type(exc).__name__)
                record("warm_outage_redis_down_fail_open",
                       "no 5xx; in-memory window rejects after 3 requests",
                       {"warm_code": warm_code, "codes": codes},
                       warm_code == 200
                       and all(isinstance(c, int) and c < 500 for c in codes)
                       and codes.count(429) >= 1 and codes.count(200) >= 1)
            finally:
                docker("start")
                wait_redis(True)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    started = time.time()
    try:
        functional_matrix()
        shared_state_checks()
        outage_checks()
    finally:
        # Always leave Redis running for any later runs.
        try:
            docker("start")
            wait_redis(True)
        except Exception:  # noqa: BLE001
            pass
        (OUT_DIR / "checks.json").write_text(
            json.dumps({"checks": CHECKS, "elapsed_seconds": round(time.time() - started, 2)},
                       indent=2, sort_keys=True),
            encoding="utf-8",
        )
    failed = [c for c in CHECKS if not c["passed"]]
    print(f"\n{len(CHECKS) - len(failed)}/{len(CHECKS)} checks passed; "
          f"wrote {OUT_DIR / 'checks.json'}")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
