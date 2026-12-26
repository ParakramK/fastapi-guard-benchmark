"""Lightweight event-loop lag monitor.

Samples lag every 20 ms and writes one JSON line per second to
BENCH_LAG_FILE (if set), so the runner can consume app-side lag without
probing an endpoint that would itself go through the middleware.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path

SAMPLE_INTERVAL = 0.02


class LoopLagMonitor:
    def __init__(self, path: str | None = None) -> None:
        self.path = Path(path) if path else None
        self._task: asyncio.Task[None] | None = None
        self._samples: list[float] = []
        self._window_start: float | None = None
        self._last_flush = 0.0

    def start(self) -> None:
        if self.path is None:
            return
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._flush()

    async def _run(self) -> None:
        loop = asyncio.get_running_loop()
        interval = SAMPLE_INTERVAL
        now = loop.time()
        self._window_start = time.time()
        next_tick = now + interval
        self._last_flush = now
        while True:
            await asyncio.sleep(max(0.0, next_tick - loop.time()))
            current = loop.time()
            lag_ms = max(0.0, (current - next_tick) * 1000.0)
            self._samples.append(lag_ms)
            next_tick += interval
            if next_tick < current:
                # Do not accumulate a backlog if the loop stalled.
                next_tick = current + interval
            if current - self._last_flush >= 1.0:
                self._flush()
                self._last_flush = current

    def _flush(self) -> None:
        if self.path is None or not self._samples or self._window_start is None:
            return
        samples = sorted(self._samples)
        n = len(samples)
        p95 = samples[min(n - 1, int(0.95 * n))]
        summary = {
            "ts": time.time(),
            "window_start": self._window_start,
            "window_end": time.time(),
            "samples": n,
            "mean_ms": round(sum(samples) / n, 4),
            "p95_ms": round(p95, 4),
            "max_ms": round(samples[-1], 4),
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(summary) + "\n")
        self._samples = []
        self._window_start = time.time()


def lag_file_from_env() -> LoopLagMonitor | None:
    path = os.environ.get("BENCH_LAG_FILE")
    if not path:
        return None
    return LoopLagMonitor(path)
