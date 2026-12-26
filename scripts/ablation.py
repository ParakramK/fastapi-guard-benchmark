#!/usr/bin/env python3
"""Diagnostic ablation of Guard's penetration-detection cost (not part of A-G).

Runs requests in-process through httpx's ASGITransport with the same FastAPI
app and penalty-free config baseline as config E, varying only:
  * number of enabled detection categories (7 selected vs all 19),
  * detection_min_samples_for_anomaly (30 default vs 1000, the max clamp),
  * detection_scan_body (True default vs False).

Wall and process-CPU time per request are measured sequentially. This is a
diagnostic companion to the k6 results, not a replacement.

Usage: uv run python scripts/ablation.py
Writes results/ablation.json
"""
from __future__ import annotations

import asyncio
import json
import logging
import statistics
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent.parent

import sys  # noqa: E402

sys.path.insert(0, str(ROOT))

from benchmark.apps.common import create_app  # noqa: E402
from benchmark.configs import build_security_config  # noqa: E402
from benchmark.payloads import (  # noqa: E402
    large_post_payload,
    legit_suspicious_text_payload,
    malicious_payload,
    small_post_payload,
)
from guard import SecurityMiddleware  # noqa: E402
from guard_core.handlers.suspatterns_handler import (  # noqa: E402
    ALL_DETECTION_CATEGORIES,
)

OUT = ROOT / "results" / "ablation.json"

REQUEST_CASES: list[tuple[str, str, str, Any, int]] = [
    ("health", "GET", "/health", None, 30),
    ("get_data", "GET", "/api/data", None, 30),
    ("post_small", "POST", "/api/data", small_post_payload(), 20),
    ("post_legit_text", "POST", "/api/data", legit_suspicious_text_payload(), 20),
    ("post_malicious", "POST", "/api/data", malicious_payload(), 20),
    ("post_large", "POST", "/api/large", large_post_payload(), 7),
]

VARIANTS: list[tuple[str, dict[str, Any]]] = [
    ("E_selected_7cat", {}),
    ("E_all_19cat", {"enabled_detection_categories": frozenset(ALL_DETECTION_CATEGORIES)}),
    ("E_min_samples_1000", {"detection_min_samples_for_anomaly": 1000}),
    ("E_body_off", {"detection_scan_body": False}),
    ("E_body_off_min_samples_1000", {
        "detection_scan_body": False,
        "detection_min_samples_for_anomaly": 1000,
    }),
]


def build_variant(overrides: dict[str, Any]) -> Any:
    config = build_security_config("E").model_copy(update=overrides)
    app = create_app()
    app.add_middleware(SecurityMiddleware, config=config)
    return app


async def measure(app: Any, method: str, path: str, payload: Any,
                  n: int) -> dict[str, Any]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport,
                                 base_url="http://ablation") as client:
        async def once() -> tuple[int, float, float]:
            t0 = time.perf_counter()
            c0 = time.process_time()
            if method == "GET":
                r = await client.get(path)
            else:
                r = await client.post(path, json=payload)
            cpu_ms = (time.process_time() - c0) * 1000.0
            wall_ms = (time.perf_counter() - t0) * 1000.0
            return r.status_code, cpu_ms, wall_ms

        status, _, _ = await once()  # warm-up (lazy init, caches)
        cpus: list[float] = []
        walls: list[float] = []
        statuses: set[int] = set()
        for _ in range(n):
            code, cpu_ms, wall_ms = await once()
            statuses.add(code)
            cpus.append(cpu_ms)
            walls.append(wall_ms)
    return {
        "status": sorted(statuses),
        "n": n,
        "cpu_ms_median": round(statistics.median(cpus), 3),
        "cpu_ms_min": round(min(cpus), 3),
        "cpu_ms_max": round(max(cpus), 3),
        "wall_ms_median": round(statistics.median(walls), 3),
    }


async def main() -> None:
    logging.disable(logging.CRITICAL)
    results: dict[str, Any] = {"variants": {}}
    for name, overrides in VARIANTS:
        app = build_variant(overrides)
        variant: dict[str, Any] = {}
        for case, method, path, payload, n in REQUEST_CASES:
            variant[case] = await measure(app, method, path, payload, n)
            print(f"{name:30s} {case:15s} {variant[case]}", flush=True)
        results["variants"][name] = variant

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, indent=2, sort_keys=True), encoding="utf-8")

    # Markdown table for the report.
    lines = ["| Variant | " + " | ".join(c[0] for c in REQUEST_CASES) + " |",
             "|---|" + "|".join(["---"] * len(REQUEST_CASES)) + "|"]
    for name, variant in results["variants"].items():
        cells = []
        for case, *_ in REQUEST_CASES:
            entry = variant[case]
            cells.append(
                f"{entry['cpu_ms_median']:.1f} ms CPU "
                f"(HTTP {','.join(str(s) for s in entry['status'])})"
            )
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    print("\n" + "\n".join(lines))


if __name__ == "__main__":
    asyncio.run(main())
