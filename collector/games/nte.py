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
        raw = ""
        try:
            raw = fetch_text(self.NEWS_DATA_URL)
        except Exception:  # noqa: BLE001
            # Discover updated newsData*.js path from index page if filename changed
            index_html = fetch_text(self.meta.official_url)
            m_js = re.search(r'["\']([^"\']*newsData[^"\']*\.js)["\']', index_html)
            if not m_js:
                raise
            js_url = m_js.group(1)
            if not js_url.startswith("http"):
                js_url = f"https://nte.perfectworld.com{js_url if js_url.startswith('/') else '/' + js_url}"
            raw = fetch_text(js_url)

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
                    m_art = re.search(
                        r'<div[^>]+class="[^"]*(?:article|content|news_con|detail)[^"]*"[^>]*>(.*)',
                        html,
                        re.S | re.I,
                    )
                    chunk_html = m_art.group(1) if m_art else html
                    chunk_html = re.split(
                        r"<footer\b|<div[^>]+class=\"[^\"]*(?:footer|related|next-prev|sidebar)[^\"]*\"",
                        chunk_html,
                        maxsplit=1,
                        flags=re.I,
                    )[0]
                    body = strip_html(chunk_html)
                except Exception:  # noqa: BLE001
                    pass

            cat = classify_item(title, body)
            if not is_currency_relevant(title, cat, body):
                continue

            post_dt = (
                parse_single_datetime(str(row.get("time")), now, default_tz_hours=9)
                if row.get("time")
                else None
            )
            start_dt, end_dt, est = extract_date_range(
                body,
                reference_now=post_dt or now,
                default_tz_hours=9 if lang in ("kr", "jp") else 8,
                fallback_start=post_dt,
            )
            if not start_dt and post_dt:
                start_dt = post_dt
            if start_dt and end_dt and start_dt > end_dt:
                start_dt = post_dt if (post_dt and post_dt <= end_dt) else None

            # Extract embedded character pickup / rerun banners inside version update notices
            if lang == "kr" and "업데이트 공지" in title and body:
                items.extend(self._extract_embedded_pickups(body, full_url, now, post_dt))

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

    @staticmethod
    def _extract_embedded_pickups(
        body: str,
        source_url: str,
        now: datetime,
        post_dt: datetime | None = None,
    ) -> list[ScheduleItem]:
        """Extract character pickup & rerun blocks embedded inside NTE KR patch notes."""
        extracted: list[ScheduleItem] = []
        pattern = re.compile(
            r"(?:신규\s*한정\s*S급\s*캐릭터|캐릭터)\s*「([^」]{1,16})」\s*(복각)?[^●]{0,240}?"
            r"오픈\s*기간\s*[:：]\s*([^\n●]{8,80})",
            re.I,
        )
        for m in pattern.finditer(body):
            char_name = m.group(1).strip()
            is_rerun = bool(m.group(2))
            period_line = m.group(3).strip()
            start_dt, end_dt, _ = extract_date_range(
                period_line,
                reference_now=post_dt or now,
                default_tz_hours=9,
                fallback_start=post_dt,
            )
            if not end_dt:
                continue
            # Look nearby for board name 「...」
            ctx = body[m.start():min(len(body), m.end() + 450)]
            board_m = re.search(r"한정\s*보드\s*「([^」]+)」|보드\s*설명\s*[:：]\s*「([^」]+)」", ctx)
            board_name = (board_m.group(1) or board_m.group(2)) if board_m else ""
            sub = f"「{board_name}」 한정 보드" if board_name else "기간 한정 캐릭터 모집"
            extracted.append(
                ScheduleItem(
                    id=f"nte-pickup-{abs(hash(char_name + period_line)) % 1000000}",
                    game_id="nte",
                    title=char_name,
                    subtitle=sub,
                    category="pickup",
                    start_at=start_dt.isoformat() if start_dt else None,
                    end_at=end_dt.isoformat(),
                    source_tier=3,
                    source_lang="ko",
                    source_name="이환 업데이트 공지 본문 파싱",
                    source_url=source_url,
                    rewards_hint="환석·주사위 모집",
                    is_rerun=is_rerun,
                    confidence="high",
                )
            )
        return extracted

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
