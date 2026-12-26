"""Shared FastAPI application used by every benchmark configuration A-G.

The endpoints, payloads, status codes and response bodies are identical in
every configuration. Guard is the only variable.
"""
from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from benchmark.monitoring import lag_file_from_env
from benchmark.payloads import (
    get_data_response,
    large_post_payload,
    legit_suspicious_text_payload,
    malicious_payload,
    small_post_payload,
)

_GET_DATA = get_data_response()
_LARGE_POST = large_post_payload()
_LEGIT_TEXT = legit_suspicious_text_payload()
_MALICIOUS = malicious_payload()
_SMALL_POST = small_post_payload()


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


def create_app() -> FastAPI:
    app = FastAPI(
        title="fastapi-guard benchmark",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/data")
    async def get_api_data() -> JSONResponse:
        return JSONResponse(_GET_DATA)

    @app.post("/api/data")
    async def post_api_data(request: Request) -> JSONResponse:
        body = await request.json()
        # Same validation/response shape for every payload. A malicious payload
        # reaches here only in configurations without blocking detection.
        return JSONResponse(
            {
                "received": True,
                "user_id": body.get("user_id"),
                "action": body.get("action"),
                "keys": sorted(body.keys()),
            }
        )

    @app.post("/api/large")
    async def post_api_large(request: Request) -> JSONResponse:
        body = await request.json()
        return JSONResponse(
            {
                "received": True,
                "order_id": body.get("order_id"),
                "line_count": len(body.get("lines", [])),
            }
        )

    return app


def build_app(config_id: str) -> Any:
    """Build the FastAPI app for config ID A-G, mounting Guard when needed."""
    from benchmark.configs import build_security_config

    app = create_app()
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


def config_id_from_env() -> str:
    config_id = os.environ.get("BENCH_CONFIG", "A").upper()
    if config_id not in {"A", "B", "C", "D", "E", "F", "G"}:
        raise ValueError(f"Invalid BENCH_CONFIG: {config_id!r}")
    return config_id


def payload_self_check() -> str:
    """Return the payload name the request path indicates for diagnostics."""
    return json.dumps(
        {
            "small": len(json.dumps(_SMALL_POST)),
            "large": len(json.dumps(_LARGE_POST)),
            "legit": len(json.dumps(_LEGIT_TEXT)),
            "malicious": len(json.dumps(_MALICIOUS)),
        }
    )
