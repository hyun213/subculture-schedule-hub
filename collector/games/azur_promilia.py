"""Collector for Azur Promilia (아주르 프로밀리아 - 넥슨)."""

from __future__ import annotations

import re
from datetime import datetime

from ..date_parser import (
    KST,
    classify_item,
    extract_date_range,
    extract_rewards_hint,
    format_pickup_titles,
    is_currency_relevant,
    strip_html,
)
from ..http_client import fetch_json, fetch_text
from ..models import GameMeta, ScheduleItem
from .base import BaseGameCollector


class AzurPromiliaCollector(BaseGameCollector):
    BOARDS_URL = "https://azurpromilia.nexon.com/api/community/boards"
    STICKY_URL = "https://azurpromilia.nexon.com/api/home/sticky-news"

    def __init__(self) -> None:
        self.meta = GameMeta(
            id="azur_promilia",
            name_ko="아주르 프로밀리아",
            name_en="Azur Promilia",
            server="KR (Nexon)",
            accent_color="#60a5fa",
            status="live",
            official_url="https://azurpromilia.nexon.com/news/event",
            currency_name="별빛/소환 재화",
            reset_hour_kst=4,
        )

    def tier1_korean_api(self, now: datetime) -> list[ScheduleItem]:
        items: list[ScheduleItem] = []

        # 1. Sticky news threads (event/update/notice)
        try:
            sticky = fetch_json(self.STICKY_URL)
            for row in sticky.get("stickyThreads", []):
                title = (row.get("title") or "").strip()
                if not title:
                    continue
                summary = strip_html(row.get("summary") or "")
                cat = classify_item(title, summary)
                if not is_currency_relevant(title, cat, summary):
                    continue
                start_dt, end_dt, est = extract_date_range(f"{title}\n{summary}", now, default_tz_hours=9)
                tid = row.get("threadId", "")
                board_title = row.get("boardTitle", "")
                board_slug = "event" if "이벤트" in board_title else ("update" if "업데이트" in board_title else "notice")
                items.append(
                    ScheduleItem(
                        id=f"azur-st-{tid}",
                        game_id="azur_promilia",
                        title=title,
                        category=cat,
                        start_at=start_dt.isoformat() if start_dt else None,
                        end_at=end_dt.isoformat() if end_dt else None,
                        source_tier=1,
                        source_lang="ko",
                        source_name="Nexon Sticky News API",
                        source_url=f"https://azurpromilia.nexon.com/news/{board_slug}/{tid}",
                        rewards_hint=extract_rewards_hint(title, summary),
                        summary=(summary[:160] + "…") if len(summary) > 160 else summary,
                        is_estimated_end=est,
                        confidence="high" if end_dt else "medium",
                    )
                )
        except Exception:  # noqa: BLE001
            pass

        # 2. Community home banners (often include pickups and surveys with exact dates)
        boards = fetch_json(self.BOARDS_URL)
        banners = boards.get("communityHome", {}).get("place1", {}).get("banners", [])
        for b in banners:
            title = (b.get("title") or "").strip()
            if not title:
                continue
            cat = classify_item(title)
            if not is_currency_relevant(title, cat):
                continue
            link = b.get("linkValue") or self.meta.official_url
            detail_text = title
            m_tid = re.search(r"/news/[^/]+/(\d+)", link)
            if m_tid:
                try:
                    t_data = fetch_json(f"https://azurpromilia.nexon.com/api/community/thread/{m_tid.group(1)}")
                    t_title = (t_data.get("title") or "").strip()
                    t_content = strip_html(t_data.get("content") or "")
                    detail_text = f"{title}\n{t_title}\n{t_content[:1200]}"
                except Exception:  # noqa: BLE001
                    pass

            created = b.get("createDate")
            post_dt = (
                datetime.fromtimestamp(created, tz=KST)
                if isinstance(created, (int, float)) and created > 0
                else None
            )
            start_dt, end_dt, est = extract_date_range(
                detail_text,
                reference_now=post_dt or now,
                default_tz_hours=9,
                fallback_start=post_dt,
            )
            if not start_dt and post_dt:
                start_dt = post_dt
            if start_dt and end_dt and start_dt > end_dt:
                start_dt = post_dt if (post_dt and post_dt <= end_dt) else None
            disp_title = title
            subtitle = ""
            if cat == "pickup":
                disp_title, subtitle = format_pickup_titles(title, detail_text, "azur_promilia", "ko")
            items.append(
                ScheduleItem(
                    id=f"azur-bn-{abs(hash(title)) % 1000000}",
                    game_id="azur_promilia",
                    title=disp_title,
                    subtitle=subtitle,
                    category=cat,
                    start_at=start_dt.isoformat() if start_dt else None,
                    end_at=end_dt.isoformat() if end_dt else None,
                    source_tier=1,
                    source_lang="ko",
                    source_name="Nexon Community Banners API",
                    source_url=link,
                    rewards_hint=extract_rewards_hint(title, detail_text),
                    banner_url=b.get("horizontalImageUrl") or b.get("verticalImageUrl") or "",
                    is_estimated_end=est,
                    confidence="high" if end_dt else "medium",
                )
            )
        return items

    def tier2_foreign_api(self, now: datetime) -> list[ScheduleItem]:
        # Global/TW site HTML metadata fallback
        html = fetch_text("https://azurpromilia.com")
        m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
        if not m:
            return []
        title = strip_html(m.group(1))
        return [
            ScheduleItem(
                id="azur-global-site",
                game_id="azur_promilia",
                title=title,
                category="notice",
                start_at=None,
                end_at=None,
                source_tier=2,
                source_lang="zh",
                source_name="Azur Global Web",
                source_url="https://azurpromilia.com",
                confidence="low",
            )
        ]

    def tier3_notice_body_parse(self, now: datetime) -> list[ScheduleItem]:
        # Fetch board threads directly for boardId 6811 (이벤트) & notice if sticky/banners lacked coverage
        items: list[ScheduleItem] = []
        for board_id in (6811,):
            data = fetch_json(
                f"https://azurpromilia.nexon.com/api/community/board/{board_id}/threads?pageSize=10"
            )
            for t in data.get("threads", []):
                title = (t.get("title") or "").strip()
                summary = strip_html(t.get("summary") or "")
                cat = classify_item(title, summary)
                if not is_currency_relevant(title, cat, summary):
                    continue
                start_dt, end_dt, est = extract_date_range(f"{title}\n{summary}", now, default_tz_hours=9)
                tid = t.get("threadId", "")
                items.append(
                    ScheduleItem(
                        id=f"azur-th-{tid}",
                        game_id="azur_promilia",
                        title=title,
                        category=cat,
                        start_at=start_dt.isoformat() if start_dt else None,
                        end_at=end_dt.isoformat() if end_dt else None,
                        source_tier=3,
                        source_lang="ko",
                        source_name="Nexon 게시판 공지 파싱",
                        source_url=f"https://azurpromilia.nexon.com/news/event/{tid}",
                        rewards_hint=extract_rewards_hint(title, summary),
                        summary=(summary[:160] + "…") if len(summary) > 160 else summary,
                        is_estimated_end=est,
                        confidence="high" if end_dt else "low",
                    )
                )
        return items

    def tier4_html_scrape(self, now: datetime) -> list[ScheduleItem]:
        html = fetch_text(self.meta.official_url)
        items: list[ScheduleItem] = []
        for m in re.finditer(r'href="(/news/(?:event|update|notice)/\d+)"[^>]*>([^<]{4,90})<', html):
            path, title = m.group(1), m.group(2).strip()
            cat = classify_item(title)
            if not is_currency_relevant(title, cat):
                continue
            items.append(
                ScheduleItem(
                    id=f"azur-html-{abs(hash(path)) % 1000000}",
                    game_id="azur_promilia",
                    title=title,
                    category=cat,
                    start_at=None,
                    end_at=None,
                    source_tier=4,
                    source_lang="ko",
                    source_name="아주르 프로밀리아 HTML",
                    source_url=f"https://azurpromilia.nexon.com{path}",
                    confidence="low",
                )
            )
        return items[:10]
