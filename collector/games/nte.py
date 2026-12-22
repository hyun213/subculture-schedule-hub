"""Collector for Neverness to Everness (이환 - 아시아섭)."""

from __future__ import annotations

import json
import re
from datetime import datetime

from ..date_parser import (
    classify_item,
    extract_date_range,
    extract_rewards_hint,
    is_currency_relevant,
    parse_single_datetime,
    strip_html,
)
from ..http_client import fetch_text
from ..models import GameMeta, ScheduleItem
from .base import BaseGameCollector


class NTECollector(BaseGameCollector):
    NEWS_DATA_URL = "https://nte.perfectworld.com/include/newsData20260112.js"

    def __init__(self) -> None:
        self.meta = GameMeta(
            id="nte",
            name_ko="이환 (아시아섭)",
            name_en="Neverness to Everness",
            server="Asia",
            accent_color="#a78bfa",
            status="live",
            official_url="https://nte.perfectworld.com/kr/article/news/index.html",
            currency_name="가챠/이환 재화",
            reset_hour_kst=5,
        )
        self._cached_obj: dict | None = None

    def _load_news_obj(self) -> dict:
        if self._cached_obj is not None:
            return self._cached_obj
        raw = fetch_text(self.NEWS_DATA_URL)
        # Strip `var newsdataObj = `, trailing `;`, and JS trailing commas
        m = re.search(r"newsdataObj\s*=\s*(\{.*\})\s*;?\s*$", raw, re.S)
        if not m:
            raise ValueError("Failed to parse newsdataObj JS payload")
        cleaned = re.sub(r",\s*([}\]])", r"\1", m.group(1))
        self._cached_obj = json.loads(cleaned)
        return self._cached_obj

    def _collect_lang(self, lang: str, tier: int, now: datetime, fetch_body: bool = True) -> list[ScheduleItem]:
        obj = self._load_news_obj()
        lang_bucket = obj.get(lang, {})
        entries: list[dict] = []
        for channel in ("gameevent", "gamebroad", "news", "gamenews"):
            entries.extend(lang_bucket.get(channel, []) or [])

        # Deduplicate by url and keep latest 20
        seen_urls: set[str] = set()
        unique_entries: list[dict] = []
        for e in sorted(entries, key=lambda x: str(x.get("time", "")), reverse=True):
            u = e.get("url", "")
            if u and u not in seen_urls:
                seen_urls.add(u)
                unique_entries.append(e)

        items: list[ScheduleItem] = []
        for row in unique_entries[:18]:
            title = (row.get("title") or "").strip()
            if not title:
                continue
            rel_url = row.get("url", "")
            full_url = rel_url if rel_url.startswith("http") else f"https://nte.perfectworld.com{rel_url}"
            body = ""
            if fetch_body and rel_url:
                try:
                    html = fetch_text(full_url)
                    # Extract main article text
                    m_art = re.search(r'<div[^>]+class="[^"]*(?:article|content|news_con|detail)[^"]*"[^>]*>(.*?)</div>', html, re.S | re.I)
                    body = strip_html(m_art.group(1) if m_art else html)
                except Exception:  # noqa: BLE001
                    pass

            cat = classify_item(title, body)
            if not is_currency_relevant(title, cat, body):
                continue

            start_dt, end_dt, est = extract_date_range(body, now, default_tz_hours=9 if lang in ("kr", "jp") else 8)
            if not start_dt and row.get("time"):
                start_dt = parse_single_datetime(str(row.get("time")), now, default_tz_hours=9)

            items.append(
                ScheduleItem(
                    id=f"nte-{lang}-{abs(hash(rel_url)) % 10000000}",
                    game_id="nte",
                    title=title,
                    category=cat,
                    start_at=start_dt.isoformat() if start_dt else None,
                    end_at=end_dt.isoformat() if end_dt else None,
                    source_tier=tier,  # type: ignore[arg-type]
                    source_lang=lang,
                    source_name=f"PerfectWorld newsData ({lang})",
                    source_url=full_url,
                    rewards_hint=extract_rewards_hint(title, body),
                    summary=(body[:160] + "…") if len(body) > 160 else body,
                    is_estimated_end=est,
                    confidence="high" if end_dt else "medium",
                )
            )
        return items

    def tier1_korean_api(self, now: datetime) -> list[ScheduleItem]:
        return self._collect_lang("kr", tier=1, now=now, fetch_body=True)

    def tier2_foreign_api(self, now: datetime) -> list[ScheduleItem]:
        for lang in ("en", "jp", "cn"):
            try:
                res = self._collect_lang(lang, tier=2, now=now, fetch_body=True)
                if res:
                    return res
            except Exception:  # noqa: BLE001
                continue
        return []

    def tier3_notice_body_parse(self, now: datetime) -> list[ScheduleItem]:
        # Force full body scan on CN/EN event announcements
        return self._collect_lang("cn", tier=3, now=now, fetch_body=True)

    def tier4_html_scrape(self, now: datetime) -> list[ScheduleItem]:
        html = fetch_text("https://nte.perfectworld.com/kr/article/news/gameevent/index.html")
        items: list[ScheduleItem] = []
        for url, title in re.findall(r'href="([^"]+\.html)"[^>]*>([^<]{4,80})<', html):
            cat = classify_item(title)
            if not is_currency_relevant(title, cat):
                continue
            full = url if url.startswith("http") else f"https://nte.perfectworld.com{url}"
            items.append(
                ScheduleItem(
                    id=f"nte-html-{abs(hash(full)) % 1000000}",
                    game_id="nte",
                    title=title.strip(),
                    category=cat,
                    start_at=None,
                    end_at=None,
                    source_tier=4,
                    source_lang="ko",
                    source_name="이환 공지 HTML",
                    source_url=full,
                    confidence="low",
                )
            )
        return items[:10]
