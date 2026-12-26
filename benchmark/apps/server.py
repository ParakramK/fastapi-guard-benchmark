"""ASGI entrypoint: uvicorn benchmark.apps.server:app"""
from __future__ import annotations

from benchmark.apps.common import build_app, config_id_from_env

app = build_app(config_id_from_env())
