"""Collector for Wuthering Waves (명조: 워더링 웨이브)."""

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


class WutheringWavesCollector(BaseGameCollector):
    CDN_BASE = "https://hw-media-cdn-mingchao.kurogame.com/akiwebsite/website2.0/json/G152"
    min_structured_items = 5

    def __init__(self) -> None:
        self.meta = GameMeta(
            id="wuwa",
            name_ko="명조: 워더링 웨이브",
            name_en="Wuthering Waves",
            server="Asia (UTC+8/KST)",
            accent_color="#38bdf8",
            status="live",
            official_url="https://wutheringwaves.kurogames.com/kr/main/news",
            currency_name="별의 소리",
            reset_hour_kst=5,
        )

    def _fetch_cdn_articles(self, lang: str, tier: int, now: datetime) -> list[ScheduleItem]:
        url = f"{self.CDN_BASE}/{lang}/ArticleMenu.json"
        data = fetch_json(url)
        if not isinstance(data, list):
            return []

        # Sort newest first by startTime/createTime
        sorted_rows = sorted(
            data,
            key=lambda x: str(x.get("startTime") or x.get("createTime") or ""),
            reverse=True,
        )[:40]

        items: list[ScheduleItem] = []
        for idx, row in enumerate(sorted_rows):
            title = (row.get("articleTitle") or "").strip()
            if not title:
                continue
            if lang != "kr" and ("fan creation" in title.lower() or "version 3.8" in title.lower() or "collab convene rerun" in title.lower()):
                continue

            aid = row.get("articleId")
            raw_html = row.get("articleContent") or row.get("articleDesc") or ""
            # Fetch full article JSON for recent items (Menu JSON truncates articleContent)
            if aid and idx < 14 and len(raw_html) < 200:
                try:
                    det = fetch_json(f"{self.CDN_BASE}/{lang}/article/{aid}.json")
                    if isinstance(det, dict) and det.get("articleContent"):
                        raw_html = det["articleContent"]
                except Exception:  # noqa: BLE001
                    pass

            body = strip_html(raw_html)
            cat = classify_item(title, body)
            if not is_currency_relevant(title, cat, body):
                continue

            post_dt = parse_single_datetime(
                str(row.get("startTime") or row.get("createTime") or ""),
                now,
                default_tz_hours=8,
            )
            start_dt, end_dt, est = extract_date_range(
                body,
                reference_now=post_dt or now,
                default_tz_hours=9 if lang == "kr" else 8,
                fallback_start=post_dt,
            )
            if not start_dt and post_dt:
                start_dt = post_dt
            if start_dt and end_dt and start_dt > end_dt:
                start_dt = post_dt if (post_dt and post_dt <= end_dt) else None

            banner = row.get("suggestCover") or ""
            if not banner:
                imgs = re.findall(r'https://[^"\'\s<>]+\.(?:jpg|png|webp)', raw_html, re.I)
                if imgs:
                    banner = imgs[0]

            disp_title = title
            subtitle = ""
            is_rerun = False
            if cat == "pickup":
                disp_title, subtitle = format_pickup_titles(title, body, "wuwa", lang)
                is_rerun = ("rerun" in title.lower()) or ("복각" in title) or ("collab" in title.lower())

            items.append(
                ScheduleItem(
                    id=f"wuwa-{lang}-{aid}",
                    game_id="wuwa",
                    title=disp_title,
                    subtitle=subtitle,
                    category=cat,
                    start_at=start_dt.isoformat() if start_dt else None,
                    end_at=end_dt.isoformat() if end_dt else None,
                    source_tier=tier,  # type: ignore[arg-type]
                    source_lang=lang,
                    source_name=f"Kuro CDN JSON ({lang})",
                    source_url=f"https://wutheringwaves.kurogames.com/kr/main/news/detail/{aid}",
                    rewards_hint=extract_rewards_hint(title, body),
                    summary=(body[:160] + "…") if len(body) > 160 else body,
                    is_estimated_end=est,
                    is_rerun=is_rerun,
                    banner_url=banner,
                    confidence="high" if end_dt else "medium",
                )
            )
        return items

    def tier1_korean_api(self, now: datetime) -> list[ScheduleItem]:
        return self._fetch_cdn_articles("kr", tier=1, now=now)

    def tier2_foreign_api(self, now: datetime) -> list[ScheduleItem]:
        for lang in ("en", "jp", "tw"):
            try:
                res = self._fetch_cdn_articles(lang, tier=2, now=now)
                if res:
                    return res
            except Exception:  # noqa: BLE001
                continue
        return []

    def tier3_notice_body_parse(self, now: datetime) -> list[ScheduleItem]:
        # Fallback to CN official CDN if global CDN had missing Korean/EN body dates
        url = "https://media-cdn-mingchao.kurogame.com/akiwebsite/website2.0/json/G152/zh/ArticleMenu.json"
        data = fetch_json(url)
        items: list[ScheduleItem] = []
        for row in (data if isinstance(data, list) else [])[:25]:
            title = (row.get("articleTitle") or "").strip()
            body = strip_html(row.get("articleContent") or "")
            cat = classify_item(title, body)
            start_dt, end_dt, est = extract_date_range(body, now, default_tz_hours=8)
            if not end_dt or not is_currency_relevant(title, cat, body):
                continue
            aid = row.get("articleId")
            items.append(
                ScheduleItem(
                    id=f"wuwa-zh-{aid}",
                    game_id="wuwa",
                    title=title,
                    category=cat,
                    start_at=start_dt.isoformat() if start_dt else None,
                    end_at=end_dt.isoformat(),
                    source_tier=3,
                    source_lang="zh",
                    source_name="Kuro CN 공지 본문 파싱",
                    source_url=f"https://mc.kurogames.com/main/news/detail/{aid}",
                    rewards_hint=extract_rewards_hint(title, body),
                    summary=(body[:160] + "…") if len(body) > 160 else body,
                    is_estimated_end=est,
                    confidence="medium",
                )
            )
        return items

    def tier4_html_scrape(self, now: datetime) -> list[ScheduleItem]:
        html = fetch_text(self.meta.official_url)
        titles = re.findall(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
        if not titles:
            return []
        return []
