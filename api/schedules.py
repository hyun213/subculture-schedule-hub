"""Vercel Python Serverless Function: serves live-collected schedules on request."""

from __future__ import annotations

import json
import sys
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.collect import run_collection

# Warm instance cache (seconds) to avoid hitting upstream APIs on every single page load
CACHE_TTL_SECONDS = 900  # 15 minutes
_CACHE: dict = {"payload": None, "ts": 0.0}


def _load_seed_payload() -> dict | None:
    seed_path = ROOT / "docs" / "data" / "schedules.json"
    if seed_path.exists():
        seed = json.loads(seed_path.read_text(encoding="utf-8"))
        seed["runtime_mode"] = "seed-fallback"
        return seed
    return None


def get_schedules_payload(force_refresh: bool = False) -> tuple[dict, str]:
    """Return (payload_dict, cache_status) using warm cache or live 4-tier collection."""
    now_ts = time.time()
    if not force_refresh and _CACHE["payload"] is not None and (now_ts - _CACHE["ts"]) < CACHE_TTL_SECONDS:
        return _CACHE["payload"], "HIT"

    try:
        payload = run_collection(write_file=False)
        total_live = sum(int(r.get("live_items", 0)) for r in payload.get("reports", []))
        if total_live == 0:
            raise RuntimeError("Upstream collection returned 0 live items")
        payload["runtime_mode"] = "vercel-serverless"
        _CACHE["payload"] = payload
        _CACHE["ts"] = now_ts
        return payload, "REFRESHED" if force_refresh else "MISS"
    except Exception:  # noqa: BLE001
        if _CACHE["payload"] is not None:
            return _CACHE["payload"], "STALE"
        seed = _load_seed_payload()
        if seed is not None:
            return seed, "FALLBACK"
        raise


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        force_refresh = qs.get("refresh", ["0"])[0] in ("1", "true", "yes")

        try:
            payload, cache_status = get_schedules_payload(force_refresh=force_refresh)
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("X-Schedule-Cache", cache_status)
            if force_refresh or cache_status in ("STALE", "FALLBACK"):
                self.send_header("Cache-Control", "no-store")
            else:
                # Edge CDN caches 5m and revalidates in background on visit
                self.send_header(
                    "Cache-Control",
                    "public, max-age=60, s-maxage=300, stale-while-revalidate=900",
                )
            self.end_headers()
            self.wfile.write(body)
        except Exception as exc:  # noqa: BLE001
            err = json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8")
            self.send_response(500)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(err)
