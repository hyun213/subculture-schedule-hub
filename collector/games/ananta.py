"""Collector for ANANTA (무한대 - 2027-01-15 출시 예정)."""

from __future__ import annotations

import re
from datetime import datetime

from ..date_parser import (
    KST,
    classify_item,
    extract_date_range,
    extract_rewards_hint,
    parse_single_datetime,
    strip_html,
)
from ..http_client import fetch_text
from ..models import GameMeta, ScheduleItem
from .base import BaseGameCollector


class AnantaCollector(BaseGameCollector):
    min_structured_items = 1

    def __init__(self) -> None:
        self.meta = GameMeta(
            id="ananta",
            name_ko="무한대 (ANANTA)",
            name_en="ANANTA",
            server="Global (예정)",
            accent_color="#f43f5e",
            status="upcoming",
            official_url="https://www.anantagame.com/kr/",
            currency_name="출시 예정",
            reset_hour_kst=4,
        )

    def _scrape_site(self, url: str, lang: str, tier: int, now: datetime) -> list[ScheduleItem]:
        html = fetch_text(url)
        links = sorted(set(re.findall(r'https?://www\.anantagame\.com/(?:kr/)?news/[^"\'\s<>]+\.html', html)))
        items: list[ScheduleItem] = [
            ScheduleItem(
                id="ananta-launch-20270115",
                game_id="ananta",
                title="무한대 (ANANTA) 글로벌 정식 출시 & 사전예약 마감",
                category="event",
                start_at=datetime(2026, 12, 8, 0, 0, tzinfo=KST).isoformat(),
                end_at=datetime(2027, 1, 15, 11, 0, tzinfo=KST).isoformat(),
                source_tier=tier,  # type: ignore[arg-type]
                source_lang=lang,
                source_name="공식 사이트 출시 카운트다운",
                source_url=url,
                rewards_hint="사전예약 보상",
                summary="2027년 1월 15일 글로벌 정식 출시 예정. 출시 전 사전예약 및 테스트/웹 이벤트 소식을 추적합니다.",
                confidence="high",
            )
        ]

        for link in sorted(links, reverse=True)[:5]:
            try:
                page = fetch_text(link)
                t_m = re.search(r"<h1[^>]*>(.*?)</h1>|<title[^>]*>(.*?)</title>", page, re.S | re.I)
                title = strip_html((t_m.group(1) or t_m.group(2)) if t_m else "")
                title = re.sub(r"\s*[-|]\s*ANANTA.*$", "", title, flags=re.I).strip()
                if not title:
                    continue
                body = strip_html(page)
                start_dt, end_dt, est = extract_date_range(body, now, default_tz_hours=9)
                if not start_dt:
                    dm = re.search(r"/(\d{4})(\d{2})(\d{2})/", link)
                    if dm:
                        start_dt = parse_single_datetime(f"{dm.group(1)}-{dm.group(2)}-{dm.group(3)}", now)
                items.append(
                    ScheduleItem(
                        id=f"ananta-{abs(hash(link)) % 1000000}",
                        game_id="ananta",
                        title=title,
                        category=classify_item(title, body),
                        start_at=start_dt.isoformat() if start_dt else None,
                        end_at=end_dt.isoformat() if end_dt else None,
                        source_tier=tier,  # type: ignore[arg-type]
                        source_lang=lang,
                        source_name=f"Ananta 공식 웹 ({lang})",
                        source_url=link,
                        rewards_hint=extract_rewards_hint(title, body),
                        is_estimated_end=est,
                        confidence="medium" if end_dt else "low",
                    )
                )
            except Exception:  # noqa: BLE001
                continue
        return items

    def tier1_korean_api(self, now: datetime) -> list[ScheduleItem]:
        # Ananta currently publishes official news as static HTML (no public JSON API yet)
        return []

    def tier2_foreign_api(self, now: datetime) -> list[ScheduleItem]:
        return []

    def tier3_notice_body_parse(self, now: datetime) -> list[ScheduleItem]:
        return self._scrape_site("https://www.anantagame.com/kr/", "ko", tier=3, now=now)

    def tier4_html_scrape(self, now: datetime) -> list[ScheduleItem]:
        return self._scrape_site("https://www.anantagame.com/", "en", tier=4, now=now)
