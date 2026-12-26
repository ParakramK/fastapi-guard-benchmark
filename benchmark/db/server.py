"""ASGI entrypoint: uvicorn benchmark.db.server:app"""
from __future__ import annotations

from benchmark.apps.common import config_id_from_env
from benchmark.db.app import create_db_app

app = create_db_app(config_id_from_env())
