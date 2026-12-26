"""Async SQLAlchemy engine, pool settings and in-process DB metrics."""
from __future__ import annotations

import math
import os
import time
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

DEFAULT_DATABASE_URL = "postgresql+asyncpg://bench:bench@127.0.0.1:6391/bench"
POOL_SIZE = 10
MAX_OVERFLOW = 10
POOL_TIMEOUT_SECONDS = 30.0
APPLICATION_NAME = "bench_app"


def database_url() -> str:
    return os.environ.get("BENCH_DATABASE_URL", DEFAULT_DATABASE_URL)


def create_engine(url: str | None = None) -> AsyncEngine:
    """One pool configuration shared by every benchmark variant."""
    return create_async_engine(
        url or database_url(),
        pool_size=POOL_SIZE,
        max_overflow=MAX_OVERFLOW,
        pool_timeout=POOL_TIMEOUT_SECONDS,
        pool_pre_ping=False,
        echo=False,
        connect_args={"server_settings": {"application_name": APPLICATION_NAME}},
    )


def _stats(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"avg": None, "p50": None, "p95": None, "p99": None, "max": None}
    ordered = sorted(values)

    def pct(q: float) -> float:
        pos = (len(ordered) - 1) * q
        lo = math.floor(pos)
        hi = math.ceil(pos)
        if lo == hi:
            return ordered[lo]
        return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)

    return {
        "avg": round(sum(ordered) / len(ordered), 4),
        "p50": round(pct(0.50), 4),
        "p95": round(pct(0.95), 4),
        "p99": round(pct(0.99), 4),
        "max": round(ordered[-1], 4),
    }


class RequestTracker:
    __slots__ = ("sql_ms", "query_ms", "pool_wait_ms", "handler_ms")

    def __init__(self) -> None:
        self.sql_ms = 0.0
        self.query_ms: list[float] = []
        self.pool_wait_ms = 0.0
        self.handler_ms = 0.0


_current_tracker: ContextVar[RequestTracker | None] = ContextVar(
    "bench_db_request_tracker", default=None
)


class DbMetrics:
    """Collects per-request SQL, pool-wait and error stats for one process."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.recorded_requests = 0
        self.sql_ms: list[float] = []
        self.query_count: list[float] = []
        self.query_ms: list[float] = []
        self.pool_wait_ms: list[float] = []
        self.handler_ms: list[float] = []
        self.errors: Counter[str] = Counter()
        self.pool_timeouts = 0

    def record(self, tracker: RequestTracker) -> None:
        self.recorded_requests += 1
        self.sql_ms.append(tracker.sql_ms)
        self.query_count.append(float(len(tracker.query_ms)))
        self.query_ms.extend(tracker.query_ms)
        self.pool_wait_ms.append(tracker.pool_wait_ms)
        self.handler_ms.append(tracker.handler_ms)

    def record_error(self, exc: BaseException) -> None:
        self.errors[type(exc).__name__] += 1
        # Import lazily so this module has no dependency cycles.
        from sqlalchemy.exc import TimeoutError as PoolTimeoutError

        if isinstance(exc, PoolTimeoutError):
            self.pool_timeouts += 1

    def snapshot(self, engine: AsyncEngine) -> dict[str, Any]:
        pool = engine.pool
        total_queries = len(self.query_ms)
        total_sql = sum(self.sql_ms)
        return {
            "recorded_requests": self.recorded_requests,
            "sql_total_ms_per_request": _stats(self.sql_ms),
            "pool_wait_ms": _stats(self.pool_wait_ms),
            "handler_ms": _stats(self.handler_ms),
            "queries_per_request": _stats(self.query_count),
            "query_exec_ms": _stats(self.query_ms),
            "query_count": total_queries,
            "query_exec_ms_total": round(total_sql, 4),
            "query_exec_ms_avg": round(total_sql / total_queries, 4)
            if total_queries else None,
            "errors_total": sum(self.errors.values()),
            "pool_timeouts": self.pool_timeouts,
            "error_types": dict(sorted(self.errors.items())),
            "pool_state_at_snapshot": {
                "checked_out": pool.checkedout(),
                "checked_in": pool.checkedin(),
                "size": pool.size(),
                "overflow": pool.overflow(),
            },
        }


def attach_metrics(engine: AsyncEngine) -> None:
    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def before_cursor_execute(
        conn: Any, cursor: Any, statement: str, parameters: Any,
        context: Any, executemany: bool,
    ) -> None:
        context._bench_t0 = time.perf_counter()

    @event.listens_for(engine.sync_engine, "after_cursor_execute")
    def after_cursor_execute(
        conn: Any, cursor: Any, statement: str, parameters: Any,
        context: Any, executemany: bool,
    ) -> None:
        started = getattr(context, "_bench_t0", None)
        if started is None:
            return
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        tracker = _current_tracker.get()
        if tracker is not None:
            tracker.sql_ms += elapsed_ms
            tracker.query_ms.append(elapsed_ms)


@contextmanager
def request_scope(recorder: DbMetrics) -> Iterator[RequestTracker]:
    tracker = RequestTracker()
    token = _current_tracker.set(tracker)
    started = time.perf_counter()
    try:
        yield tracker
    finally:
        tracker.handler_ms = (time.perf_counter() - started) * 1000.0
        _current_tracker.reset(token)
        recorder.record(tracker)


async def timed_connect(engine: AsyncEngine, tracker: RequestTracker) -> Any:
    """Check out a pooled connection and record the pool wait separately."""
    started = time.perf_counter()
    conn = await engine.connect()
    tracker.pool_wait_ms = (time.perf_counter() - started) * 1000.0
    return conn
