#!/usr/bin/env python3
"""Launch one benchmark configuration (A-G) with Uvicorn.

Usage:
    uv run python scripts/launch.py --config A [--port 8090] [--workers 1]
    uv run python scripts/launch.py --config F --app db --port 8090
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, choices=list("ABCDEFG"))
    parser.add_argument("--app", default="isolated", choices=["isolated", "db"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()

    env = os.environ.copy()
    env["BENCH_CONFIG"] = args.config
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")

    target = (
        "benchmark.db.server:app" if args.app == "db"
        else "benchmark.apps.server:app"
    )
    cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        target,
        "--host",
        args.host,
        "--port",
        str(args.port),
        "--loop",
        "asyncio",
        "--http",
        "httptools",
        "--no-access-log",
        "--no-proxy-headers",
        "--log-level",
        "warning",
    ]
    if args.workers > 1:
        cmd.extend(["--workers", str(args.workers)])
    os.chdir(ROOT)
    os.execvpe(cmd[0], cmd, env)


if __name__ == "__main__":
    main()
