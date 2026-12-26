"""Deterministic dataset generation and baseline reset for the DB benchmark."""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from benchmark.db.models import Base, Order, Product, User

USER_COUNT = 2_000
PRODUCT_COUNT = 1_000
BASELINE_ORDER_COUNT = 50_000
SEED = 20261226
# Orders span 2025-01-01 .. 2025-06-30; dashboard aggregates the last 30 days.
DASHBOARD_SINCE = datetime(2025, 6, 1, tzinfo=timezone.utc)

_COUNTRIES = ("US", "GB", "DE", "FR", "IN", "JP", "BR", "CA", "AU", "SG")
_CATEGORIES = (
    "books", "electronics", "clothing", "home", "sports", "toys",
    "beauty", "garden", "office", "outdoors", "music", "pets",
)
_STATUSES = ("paid", "paid", "paid", "shipped", "shipped", "delivered",
             "pending", "cancelled")


def build_seed_rows() -> tuple[list[dict[str, Any]], list[dict[str, Any]],
                               list[dict[str, Any]]]:
    rng = random.Random(SEED)
    user_epoch = datetime(2024, 1, 1, tzinfo=timezone.utc)
    product_epoch = datetime(2024, 6, 1, tzinfo=timezone.utc)
    order_epoch = datetime(2025, 1, 1, tzinfo=timezone.utc)

    users = [
        {
            "id": i,
            "email": f"user{i:04d}@example.test",
            "name": f"User {i:04d}",
            "country": _COUNTRIES[rng.randrange(len(_COUNTRIES))],
            "is_active": rng.random() < 0.85,
            "created_at": user_epoch + timedelta(hours=rng.randrange(365 * 24)),
        }
        for i in range(1, USER_COUNT + 1)
    ]
    products = [
        {
            "id": i,
            "sku": f"SKU-{i:06d}",
            "name": f"Product {i:04d}",
            "category": _CATEGORIES[rng.randrange(len(_CATEGORIES))],
            "price_cents": rng.randrange(500, 50_001),
            "stock": rng.randrange(0, 501),
            "created_at": product_epoch + timedelta(hours=rng.randrange(365 * 24)),
        }
        for i in range(1, PRODUCT_COUNT + 1)
    ]
    prices = [p["price_cents"] for p in products]
    orders = []
    for i in range(1, BASELINE_ORDER_COUNT + 1):
        quantity = rng.randrange(1, 6)
        product_idx = rng.randrange(PRODUCT_COUNT)
        orders.append(
            {
                "id": i,
                "user_id": rng.randrange(1, USER_COUNT + 1),
                "product_id": products[product_idx]["id"],
                "quantity": quantity,
                "total_cents": prices[product_idx] * quantity,
                "status": _STATUSES[rng.randrange(len(_STATUSES))],
                "created_at": order_epoch
                + timedelta(seconds=rng.randrange(180 * 24 * 3600)),
            }
        )
    return users, products, orders


async def create_schema_and_seed(engine: AsyncEngine) -> dict[str, int]:
    users, products, orders = build_seed_rows()
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_stat_statements"))
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(User.__table__.insert(), users)
        await conn.execute(Product.__table__.insert(), products)
        await conn.execute(Order.__table__.insert(), orders)
        await conn.execute(
            text("SELECT setval(pg_get_serial_sequence('users', 'id')::regclass, :n, true)"),
            {"n": USER_COUNT},
        )
        await conn.execute(
            text("SELECT setval(pg_get_serial_sequence('products', 'id')::regclass, :n, true)"),
            {"n": PRODUCT_COUNT},
        )
        await conn.execute(
            text("SELECT setval(pg_get_serial_sequence('orders', 'id')::regclass, :n, true)"),
            {"n": BASELINE_ORDER_COUNT},
        )
    return await table_counts(engine)


async def table_counts(engine: AsyncEngine) -> dict[str, int]:
    async with engine.connect() as conn:
        result = {}
        for table in ("users", "products", "orders"):
            value = await conn.scalar(text(f"SELECT COUNT(*) FROM {table}"))
            result[table] = int(value or 0)
        return result


async def reset_inserted_orders(engine: AsyncEngine) -> int:
    """Remove orders inserted by POST /db/orders and restore the sequence."""
    async with engine.begin() as conn:
        deleted = await conn.scalar(
            text("WITH gone AS (DELETE FROM orders WHERE id > :baseline RETURNING 1) "
                 "SELECT COUNT(*) FROM gone"),
            {"baseline": BASELINE_ORDER_COUNT},
        )
        await conn.execute(
            text("SELECT setval(pg_get_serial_sequence('orders', 'id')::regclass, :n, true)"),
            {"n": BASELINE_ORDER_COUNT},
        )
    return int(deleted or 0)
