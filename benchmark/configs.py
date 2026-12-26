"""Guard benchmark configuration definitions (config IDs A-G).

Every security-relevant value is explicit here so the report can quote the
exact configuration used for each measured run.
"""
from __future__ import annotations

import os
from typing import Any

from guard import SecurityConfig

REDIS_URL_DEFAULT = "redis://127.0.0.1:6390/0"
REDIS_PREFIX = "guard_bench:"

# Selective penetration detection: high-signal categories for a JSON API.
# Deliberately excludes cms_probing, recon, proto_pollution, http_split, ldap,
# xml, nosql, file_upload, sensitive_file, template, code_injection,
# deserialization (see report for the rationale and default category set).
SELECTED_CATEGORIES = frozenset(
    {
        "sqli",
        "xss",
        "cmd_injection",
        "path_traversal",
        "dir_traversal",
        "file_inclusion",
        "ssrf",
    }
)


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _redis_url() -> str:
    return os.environ.get("BENCH_REDIS_URL", REDIS_URL_DEFAULT)


def _rate_limit() -> int:
    return int(os.environ.get("BENCH_RATE_LIMIT", "1000000"))


def build_security_config(config_id: str) -> SecurityConfig:
    """Return the SecurityConfig for config ID B-G.

    Common baseline for every Guard config (B-G):
      * no hosted Guard agent / dynamic rules
      * per-request logging off (log_request_level=None)
      * suspicious-activity log lines silenced (log_suspicious_level=None) so
        blocked-request runs measure screening, not stdout/file logging
      * security response headers disabled, so we isolate request-screening
        cost from response-header injection
      * auto_ban_threshold raised so a malicious load run does not transition
        to the ban path mid-run (ban check still executes on every request;
        default threshold behavior is covered by functional checks)
    """
    common: dict[str, Any] = dict(
        enable_agent=False,
        enable_dynamic_rules=False,
        log_request_level=None,
        log_suspicious_level=None,
        security_headers={"enabled": False},
        auto_ban_threshold=1_000_000,
    )

    # Minimal: every optional protection off.
    minimal = dict(
        common,
        enable_redis=False,
        enable_ip_banning=False,
        enable_rate_limiting=False,
        enable_penetration_detection=False,
    )

    ip_filtering = dict(
        minimal,
        enable_ip_banning=True,
        blacklist=["203.0.113.0/24", "198.51.100.0/24"],
    )
    if _env_flag("BENCH_DENY_CLIENT"):
        # Test-only rejection variant: blacklist the loopback client range.
        ip_filtering["blacklist"] = list(ip_filtering["blacklist"]) + ["127.0.0.0/8"]

    redis_rate_limit = dict(
        minimal,
        enable_redis=True,
        redis_url=_redis_url(),
        redis_prefix=REDIS_PREFIX,
        enable_rate_limiting=True,
        rate_limit=_rate_limit(),
        rate_limit_window=int(os.environ.get("BENCH_RATE_WINDOW", "60")),
        redis_fail_open=_env_flag("BENCH_REDIS_FAIL_OPEN"),
    )

    penetration = dict(
        minimal,
        enable_ip_banning=True,
        enable_penetration_detection=True,
        enabled_detection_categories=SELECTED_CATEGORIES,
    )

    full = dict(
        minimal,
        enable_ip_banning=True,
        blacklist=["203.0.113.0/24", "198.51.100.0/24"],
        enable_redis=True,
        redis_url=_redis_url(),
        redis_prefix=REDIS_PREFIX,
        enable_rate_limiting=True,
        rate_limit=_rate_limit(),
        rate_limit_window=int(os.environ.get("BENCH_RATE_WINDOW", "60")),
        redis_fail_open=_env_flag("BENCH_REDIS_FAIL_OPEN"),
        enable_penetration_detection=True,
        enabled_detection_categories=SELECTED_CATEGORIES,
    )

    configs = {
        "B": minimal,
        "C": ip_filtering,
        "D": redis_rate_limit,
        "E": penetration,
        "F": full,
        # G is the Pure ASGI middleware with exactly the same SecurityConfig as F.
        "G": full,
    }
    if config_id not in configs:
        raise ValueError(f"No Guard config for ID {config_id!r}")
    return SecurityConfig(**configs[config_id])


def config_summary(config_id: str) -> dict[str, Any]:
    """Small JSON-serializable summary stored with every raw result."""
    if config_id == "A":
        return {"id": "A", "middleware": None, "description": "Plain FastAPI"}
    descriptions = {
        "B": "SecurityMiddleware, minimal checks (no Redis/IP filtering/rate limit/penetration)",
        "C": "SecurityMiddleware, IP filtering (blacklist, ban check)",
        "D": "SecurityMiddleware, Redis-backed rate limiting (fail-closed default)",
        "E": "SecurityMiddleware, selective penetration detection (7 categories)",
        "F": "SecurityMiddleware, IP filtering + Redis rate limiting + selective penetration detection",
        "G": "PureASGISecurityMiddleware, same SecurityConfig as F",
    }
    return {
        "id": config_id,
        "middleware": (
            "PureASGISecurityMiddleware" if config_id == "G" else "SecurityMiddleware"
        ),
        "description": descriptions[config_id],
    }
