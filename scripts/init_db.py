#!/usr/bin/env python3
"""Create and seed the reproducible PostgreSQL dataset.

Usage:
    uv run python scripts/init_db.py --reset
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from sqlalchemy import inspect

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from benchmark.db.database import create_engine  # noqa: E402
from benchmark.db.dataset import (  # noqa: E402
    BASELINE_ORDER_COUNT,
    PRODUCT_COUNT,
    USER_COUNT,
    create_schema_and_seed,
    table_counts,
)


async def _has_schema(engine) -> bool:
    async with engine.connect() as conn:
        return await conn.run_sync(lambda sync_conn: inspect(sync_conn).has_table("users"))


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true",
                        help="drop and recreate tables, then reseed")
    args = parser.parse_args()

    engine = create_engine()
    try:
        if args.reset or not await _has_schema(engine):
            counts = await create_schema_and_seed(engine)
            action = "seeded"
        else:
            counts = await table_counts(engine)
            action = "verified"
            expected = {
                "users": USER_COUNT,
                "products": PRODUCT_COUNT,
                "orders": BASELINE_ORDER_COUNT,
            }
            if counts != expected:
                raise SystemExit(f"dataset counts {counts} != {expected}; run with --reset")
        print(f"{action}: {counts}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
