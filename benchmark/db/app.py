"""PostgreSQL-backed FastAPI app using SQLAlchemy 2.x async sessions."""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from benchmark.configs import build_security_config
from benchmark.db.database import (
    DbMetrics,
    attach_metrics,
    create_engine,
    request_scope,
    timed_connect,
)
from benchmark.db.dataset import DASHBOARD_SINCE
from benchmark.monitoring import lag_file_from_env

USER_SQL = text(
    "SELECT id, email, name, country, is_active, created_at "
    "FROM users WHERE id = :user_id"
)
PRODUCTS_SQL = text(
    "SELECT id, sku, name, category, price_cents, stock, "
    "COUNT(*) OVER() AS total "
    "FROM products ORDER BY id LIMIT :limit OFFSET :offset"
)
ORDER_SQL = text(
    "SELECT o.id, o.user_id, o.product_id, o.quantity, o.total_cents, "
    "o.status, o.created_at, u.name AS user_name, u.email AS user_email, "
    "p.name AS product_name, p.sku AS product_sku "
    "FROM orders o "
    "JOIN users u ON u.id = o.user_id "
    "JOIN products p ON p.id = o.product_id "
    "WHERE o.id = :order_id"
)
CHECK_USER_SQL = text("SELECT id FROM users WHERE id = :user_id")
PRODUCT_FOR_ORDER_SQL = text(
    "SELECT id, price_cents FROM products WHERE id = :product_id"
)
INSERT_ORDER_SQL = text(
    "INSERT INTO orders "
    "(user_id, product_id, quantity, total_cents, status, created_at) "
    "VALUES (:user_id, :product_id, :quantity, :total_cents, :status, NOW()) "
    "RETURNING id, user_id, product_id, quantity, total_cents, status, created_at"
)
ACTIVE_USERS_SQL = text(
    "SELECT COUNT(*) AS active_users FROM users WHERE is_active = :active"
)
REVENUE_SQL = text(
    "SELECT p.category, SUM(o.total_cents)::bigint AS revenue_cents, "
    "COUNT(*) AS order_count "
    "FROM orders o JOIN products p ON p.id = o.product_id "
    "WHERE o.created_at >= :since "
    "GROUP BY p.category ORDER BY revenue_cents DESC, p.category LIMIT 5"
)
RECENT_ORDERS_SQL = text(
    "SELECT o.id, o.total_cents, o.status, o.created_at, u.name AS user_name "
    "FROM orders o JOIN users u ON u.id = o.user_id "
    "ORDER BY o.created_at DESC, o.id DESC LIMIT 10"
)


class OrderCreate(BaseModel):
    user_id: int = Field(ge=1)
    product_id: int = Field(ge=1)
    quantity: int = Field(ge=1, le=5)


def _jsonable(row: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value.isoformat() if isinstance(value, datetime) else value
        for key, value in row.items()
    }


@asynccontextmanager
async def _db_session(
    engine: Any, recorder: DbMetrics,
) -> AsyncIterator[tuple[AsyncSession, Any]]:
    with request_scope(recorder) as tracker:
        try:
            conn = await timed_connect(engine, tracker)
            try:
                async with AsyncSession(bind=conn, expire_on_commit=False) as session:
                    yield session, tracker
            finally:
                await conn.close()
        except HTTPException:
            raise
        except Exception as exc:
            recorder.record_error(exc)
            raise


def create_db_app(config_id: str) -> FastAPI:
    engine = create_engine()
    recorder = DbMetrics()
    attach_metrics(engine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        monitor = lag_file_from_env()
        if monitor is not None:
            monitor.start()
        try:
            yield
        finally:
            if monitor is not None:
                await monitor.stop()
            await engine.dispose()

    app = FastAPI(
        title="fastapi-guard PostgreSQL benchmark",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.db_engine = engine
    app.state.db_metrics = recorder

    @app.get("/db/users/{user_id}")
    async def get_user(user_id: int) -> JSONResponse:
        async with _db_session(engine, recorder) as (session, _tracker):
            result = await session.execute(USER_SQL, {"user_id": user_id})
            row = result.mappings().one_or_none()
            if row is None:
                raise HTTPException(status_code=404, detail="user not found")
            return JSONResponse(_jsonable(dict(row)))

    @app.get("/db/products")
    async def get_products(
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> JSONResponse:
        async with _db_session(engine, recorder) as (session, _tracker):
            result = await session.execute(
                PRODUCTS_SQL, {"limit": limit, "offset": offset}
            )
            rows = [dict(row) for row in result.mappings().all()]
            total = int(rows[0].pop("total")) if rows else 0
            for row in rows[1:]:
                row.pop("total", None)
            return JSONResponse(
                {
                    "items": [_jsonable(row) for row in rows],
                    "total": total,
                    "limit": limit,
                    "offset": offset,
                }
            )

    @app.get("/db/orders/{order_id}")
    async def get_order(order_id: int) -> JSONResponse:
        async with _db_session(engine, recorder) as (session, _tracker):
            result = await session.execute(ORDER_SQL, {"order_id": order_id})
            row = result.mappings().one_or_none()
            if row is None:
                raise HTTPException(status_code=404, detail="order not found")
            return JSONResponse(_jsonable(dict(row)))

    @app.post("/db/orders")
    async def create_order(payload: OrderCreate) -> JSONResponse:
        async with _db_session(engine, recorder) as (session, _tracker):
            async with session.begin():
                user = await session.execute(
                    CHECK_USER_SQL, {"user_id": payload.user_id}
                )
                if user.first() is None:
                    raise HTTPException(status_code=404, detail="user not found")
                product = await session.execute(
                    PRODUCT_FOR_ORDER_SQL, {"product_id": payload.product_id}
                )
                product_row = product.mappings().one_or_none()
                if product_row is None:
                    raise HTTPException(status_code=404, detail="product not found")
                total_cents = int(product_row["price_cents"]) * payload.quantity
                inserted = await session.execute(
                    INSERT_ORDER_SQL,
                    {
                        "user_id": payload.user_id,
                        "product_id": payload.product_id,
                        "quantity": payload.quantity,
                        "total_cents": total_cents,
                        "status": "paid",
                    },
                )
                row = inserted.mappings().one()
            return JSONResponse(_jsonable(dict(row)))

    @app.get("/db/dashboard")
    async def dashboard() -> JSONResponse:
        async with _db_session(engine, recorder) as (session, _tracker):
            active = await session.execute(ACTIVE_USERS_SQL, {"active": True})
            active_users = int(active.scalar_one())
            revenue = await session.execute(REVENUE_SQL, {"since": DASHBOARD_SINCE})
            revenue_rows = [_jsonable(dict(row)) for row in revenue.mappings().all()]
            recent = await session.execute(RECENT_ORDERS_SQL)
            recent_rows = [_jsonable(dict(row)) for row in recent.mappings().all()]
            return JSONResponse(
                {
                    "active_users": active_users,
                    "revenue_by_category": revenue_rows,
                    "recent_orders": recent_rows,
                }
            )

    @app.post("/__bench/db_metrics/reset")
    async def reset_db_metrics() -> dict[str, bool]:
        recorder.reset()
        return {"reset": True}

    @app.get("/__bench/db_metrics")
    async def get_db_metrics() -> JSONResponse:
        return JSONResponse(recorder.snapshot(engine))

    if config_id == "A":
        return app
    if config_id == "G":
        from guard import PureASGISecurityMiddleware

        app.add_middleware(
            PureASGISecurityMiddleware,
            config=build_security_config(config_id),
        )
    else:
        from guard import SecurityMiddleware

        app.add_middleware(
            SecurityMiddleware,
            config=build_security_config(config_id),
        )
    return app
