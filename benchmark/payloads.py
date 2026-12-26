"""Deterministic payloads shared by the k6 scripts and verification tests."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PAYLOAD_DIR = Path(__file__).resolve().parent.parent / "k6" / "payloads"


def get_data_response() -> dict[str, Any]:
    """Representative GET /api/data payload; identical for A-G."""
    items = []
    for i in range(1, 26):
        items.append(
            {
                "id": i,
                "sku": f"SKU-{1000 + i}",
                "name": f"Business Widget {i}",
                "category": ["hardware", "software", "service"][i % 3],
                "status": "active" if i % 5 else "backorder",
                "unit_price": round(19.99 + i * 1.25, 2),
                "quantity": (i * 7) % 40 + 1,
                "updated_at": "2026-12-20T12:00:00Z",
                "description": "Standard catalogue line item for a typical business order.",
            }
        )
    return {"items": items, "count": len(items), "page": 1, "page_size": len(items)}


def small_post_payload() -> dict[str, Any]:
    return {
        "user_id": 42,
        "action": "update_profile",
        "email": "alex.morgan@example.com",
        "display_name": "Alex Morgan",
        "notes": "Please update the shipping address for the next order.",
    }


def large_post_payload() -> dict[str, Any]:
    """~45-55 KB ordinary business payload (no attack-like strings)."""
    lines = []
    for i in range(1, 241):
        lines.append(
            {
                "line_id": i,
                "sku": f"SKU-{2000 + i}",
                "description": "Replacement filter cartridge, standard duty, box of four",
                "quantity": (i % 9) + 1,
                "unit_price": round(12.5 + (i % 17) * 0.75, 2),
                "warehouse": ["AMS", "FRA", "SIN"][i % 3],
                "expected_delivery": "2027-01-15",
            }
        )
    return {
        "order_id": 900001,
        "customer": {
            "id": 42,
            "name": "Alex Morgan",
            "email": "alex.morgan@example.com",
            "segment": "enterprise",
        },
        "currency": "EUR",
        "lines": lines,
        "memo": "Quarterly replenishment order for the regional maintenance team.",
    }


def legit_suspicious_text_payload() -> dict[str, Any]:
    """Legitimate business prose containing words that security signatures watch.

    No SQL syntax, no markup, no shell syntax, no traversal. Words such as
    "select", "update", "drop", "script", "template", "from" and "where" are
    ordinary English/CRM vocabulary here.
    """
    return {
        "user_id": 42,
        "action": "update_profile",
        "subject": "Quarterly account review",
        "notes": (
            "Please select a contact from the customer list and update their "
            "preferred delivery window. We will drop the old draft from the "
            "template after the review; the script for the onboarding call "
            "will search where the order status changed. Customer asked "
            "about the return policy and gift wrapping options."
        ),
    }


def malicious_payload() -> dict[str, Any]:
    """Genuinely malicious payload; should be rejected by penetration detection."""
    return {
        "user_id": 42,
        "action": "search",
        "query": "' OR 1=1 --",
        "notes": "<script>alert(1)</script> ../../../../etc/passwd ; cat /etc/passwd",
    }


def write_payload_files() -> None:
    PAYLOAD_DIR.mkdir(parents=True, exist_ok=True)
    files: dict[str, Any] = {
        "get_data.json": get_data_response(),
        "small_post.json": small_post_payload(),
        "large_post.json": large_post_payload(),
        "legit_suspicious_text.json": legit_suspicious_text_payload(),
        "malicious.json": malicious_payload(),
    }
    for name, payload in files.items():
        (PAYLOAD_DIR / name).write_text(
            json.dumps(payload, separators=(",", ":"), sort_keys=True)
        )


if __name__ == "__main__":
    write_payload_files()
    for path in sorted(PAYLOAD_DIR.glob("*.json")):
        print(f"{path.name}: {path.stat().st_size} bytes")
