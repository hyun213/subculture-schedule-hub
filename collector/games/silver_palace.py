"""Collector for Silver Palace (실버 팰리스)."""

from __future__ import annotations

import re
from datetime import datetime

from ..date_parser import (
    classify_item,
    extract_date_range,
    extract_rewards_hint,
    format_pickup_titles,
    is_currency_relevant,
    parse_single_datetime,
    strip_html,
)
from ..http_client import fetch_json, fetch_text
from ..models import GameMeta, ScheduleItem
from .base import BaseGameCollector


class SilverPalaceCollector(BaseGameCollector):
    API_BASE = "https://silverpalace.elementagames.com/server/index.php"

    def __init__(self) -> None:
        self.meta = GameMeta(
            id="silver_palace",
            name_ko="실버 팰리스",
            name_en="Silver Palace",
            server="Global / Asia",
            accent_color="#cbd5e1",
            status="live",
            official_url="https://silverpalace.elementagames.com/ko-kr/news",
            currency_name="재화/실버",
            reset_hour_kst=4,
        )

    def _fetch_news(self, lang: str, tier: int, now: datetime, fetch_details: bool = True) -> list[ScheduleItem]:
        rows: list[dict] = []
        for page in (1, 2):
            url = f"{self.API_BASE}/home/news_list?lang={lang}&page={page}&size=15"
            payload = fetch_json(url)
            page_rows = payload.get("data", {}).get("list", [])
            if not page_rows:
                break
            rows.extend(page_rows)
        items: list[ScheduleItem] = []

        for row in rows:
            nid = row.get("id")
            title = (row.get("title") or "").strip()
            if not title or not nid:
                continue
            desc = strip_html(row.get("desc") or "")
            cat = classify_item(title, desc)
            if not is_currency_relevant(title, cat, desc):
                continue

            body = desc
            if fetch_details:
                try:
                    det = fetch_json(f"{self.API_BASE}/home/news_detail?id={nid}")
                    content_html = det.get("data", {}).get("content", "")
                    if content_html:
                        body = strip_html(content_html)
                except Exception:  # noqa: BLE001
                    pass

            # Re-classify using full body when title was generic
            cat = classify_item(title, body)
            if not is_currency_relevant(title, cat, body):
                continue
            post_dt = (
                parse_single_datetime(str(row.get("publish_date")), now, default_tz_hours=9)
                if row.get("publish_date")
                else None
            )
            start_dt, end_dt, est = extract_date_range(
                body,
                reference_now=post_dt or now,
                default_tz_hours=8,
                fallback_start=post_dt,
            )
            if not start_dt and post_dt:
                start_dt = post_dt
            if start_dt and end_dt and start_dt > end_dt:
                start_dt = post_dt if (post_dt and post_dt <= end_dt) else None

            disp_title = title
            subtitle = ""
            if cat == "pickup":
                disp_title, subtitle = format_pickup_titles(title, body, "silver_palace", lang.split("-")[0])

            items.append(
                ScheduleItem(
                    id=f"sp-{lang}-{nid}",
                    game_id="silver_palace",
                    title=disp_title,
                    subtitle=subtitle,
                    category=cat,
                    start_at=start_dt.isoformat() if start_dt else None,
                    end_at=end_dt.isoformat() if end_dt else None,
                    source_tier=tier,  # type: ignore[arg-type]
                    source_lang=lang.split("-")[0],
                    source_name=f"Elementa API ({lang})",
                    source_url=f"https://silverpalace.elementagames.com/{lang}/newsDetail?id={nid}",
                    rewards_hint=extract_rewards_hint(title, body),
                    summary=(body[:160] + "…") if len(body) > 160 else body,
                    is_estimated_end=est,
                    banner_url=row.get("cover") or row.get("banner_img") or "",
                    confidence="high" if end_dt else "medium",
                )
            )
        return items

    def tier1_korean_api(self, now: datetime) -> list[ScheduleItem]:
        return self._fetch_news("ko-kr", tier=1, now=now, fetch_details=True)

    def tier2_foreign_api(self, now: datetime) -> list[ScheduleItem]:
        for lang in ("en-us", "ja-jp"):
            try:
                res = self._fetch_news(lang, tier=2, now=now, fetch_details=True)
                if res:
                    return res
            except Exception:  # noqa: BLE001
                continue
        return []

    def tier3_notice_body_parse(self, now: datetime) -> list[ScheduleItem]:
        # Retry with detail body parsing on Chinese feed if Korean/EN lacked dates
        return self._fetch_news("zh-cn", tier=3, now=now, fetch_details=True)

    def tier4_html_scrape(self, now: datetime) -> list[ScheduleItem]:
        html = fetch_text(self.meta.official_url)
        items: list[ScheduleItem] = []
        for m in re.finditer(r'title["\']?\s*:\s*["\']([^"\']{4,90})["\']', html):
            title = m.group(1)
            cat = classify_item(title)
            if is_currency_relevant(title, cat):
                items.append(
                    ScheduleItem(
                        id=f"sp-html-{abs(hash(title)) % 1000000}",
                        game_id="silver_palace",
                        title=title,
                        category=cat,
                        start_at=None,
                        end_at=None,
                        source_tier=4,
                        source_lang="ko",
                        source_name="실버 팰리스 HTML",
                        source_url=self.meta.official_url,
                        confidence="low",
                    )
                )
        return items[:10]
