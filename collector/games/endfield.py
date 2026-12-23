"""Collector for Arknights: Endfield (명일방주: 엔드필드)."""

from __future__ import annotations

import json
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
from ..http_client import fetch_text
from ..models import GameMeta, ScheduleItem
from .base import BaseGameCollector


class EndfieldCollector(BaseGameCollector):
    RSC_HEADERS = {
        "RSC": "1",
        "Next-Router-State-Tree": (
            '%5B%22%22%2C%7B%22children%22%3A%5B%22%5Blang%5D%22%2C%7B%22children%22%3A'
            '%5B%22(main)%22%2C%7B%22children%22%3A%5B%22(subpage)%22%2C%7B%22children%22%3A'
            '%5B%22news%22%2C%7B%22children%22%3A%5B%22__PAGE__%22%2C%7B%7D%5D%7D%5D%7D%5D%7D'
            '%5D%7D%2Cnull%2Cnull%2Ctrue%5D'
        ),
    }

    def __init__(self) -> None:
        self.meta = GameMeta(
            id="endfield",
            name_ko="명일방주: 엔드필드",
            name_en="Arknights: Endfield",
            server="Global / Asia",
            accent_color="#eab308",
            status="live",
            official_url="https://endfield.gryphline.com/ko-kr/news",
            currency_name="오로베릴",
            reset_hour_kst=4,
        )

    def _parse_rsc_news(self, lang: str, tier: int, now: datetime, fetch_detail: bool = True) -> list[ScheduleItem]:
        url = f"https://endfield.gryphline.com/{lang}/news"
        raw = fetch_text(url, headers=self.RSC_HEADERS)

        # Extract JSON objects representing news entries: {"cid":"...","tab":"...","title":"...",...,"displayTime":12345}
        entries: list[dict] = []
        for m in re.finditer(r'\{[^{}]*"cid"\s*:\s*"[^"]+"[^{}]*"title"\s*:\s*"[^"]+"[^{}]*\}', raw):
            try:
                obj = json.loads(m.group(0))
                if obj.get("cid") and obj.get("title"):
                    entries.append(obj)
            except json.JSONDecodeError:
                continue

        items: list[ScheduleItem] = []
        seen_cids: set[str] = set()
        for row in entries:
            cid = str(row["cid"])
            if cid in seen_cids:
                continue
            seen_cids.add(cid)

            title = strip_html(row.get("title", ""))
            if not title:
                continue
            cat = classify_item(title)
            if not is_currency_relevant(title, cat):
                continue

            body = ""
            detail_url = f"https://endfield.gryphline.com/{lang}/news/{cid}"
            if fetch_detail and len(items) < 12:
                try:
                    d_raw = fetch_text(detail_url, headers={"RSC": "1"})
                    decoded = d_raw.replace("\\u003c", "<").replace("\\u003e", ">").replace("\\u0026", "&")
                    p_idx = decoded.find("<p")
                    if p_idx >= 0:
                        decoded = decoded[p_idx:]
                    body = strip_html(decoded)
                except Exception:  # noqa: BLE001
                    pass

            disp_ts = row.get("displayTime")
            post_dt = (
                datetime.fromtimestamp(disp_ts, tz=KST)
                if isinstance(disp_ts, (int, float)) and disp_ts > 0
                else None
            )
            start_dt, end_dt, est = extract_date_range(
                body,
                reference_now=post_dt or now,
                default_tz_hours=9,
                fallback_start=post_dt,
            )
            if not start_dt and post_dt:
                start_dt = post_dt
            if start_dt and end_dt and start_dt > end_dt:
                start_dt = post_dt if (post_dt and post_dt <= end_dt) else None
            if not end_dt and cat == "pickup" and "버전 업데이트 점검 전" in body[:1000]:
                est = True
                if not subtitle:
                    subtitle = "차기 버전 업데이트 점검 전까지"

            disp_title = title
            subtitle = ""
            is_rerun = False
            if cat == "pickup":
                disp_title, subtitle = format_pickup_titles(title, body, "endfield", lang.split("-")[0])
                is_rerun = ("재구축" in title) or ("복각" in title) or ("재구축" in body[:400])

            items.append(
                ScheduleItem(
                    id=f"ef-{lang}-{cid}",
                    game_id="endfield",
                    title=disp_title,
                    subtitle=subtitle,
                    category=cat,
                    start_at=start_dt.isoformat() if start_dt else None,
                    end_at=end_dt.isoformat() if end_dt else None,
                    source_tier=tier,  # type: ignore[arg-type]
                    source_lang=lang.split("-")[0],
                    source_name=f"Gryphline RSC ({lang})",
                    source_url=detail_url,
                    rewards_hint=extract_rewards_hint(title, body),
                    summary=(body[:160] + "…") if len(body) > 160 else body,
                    is_estimated_end=est,
                    is_rerun=is_rerun,
                    banner_url=row.get("cover", ""),
                    confidence="high" if end_dt else "medium",
                )
            )
        return items

    def tier1_korean_api(self, now: datetime) -> list[ScheduleItem]:
        return self._parse_rsc_news("ko-kr", tier=1, now=now, fetch_detail=True)

    def tier2_foreign_api(self, now: datetime) -> list[ScheduleItem]:
        for lang in ("en-us", "ja-jp"):
            try:
                res = self._parse_rsc_news(lang, tier=2, now=now, fetch_detail=True)
                if res:
                    return res
            except Exception:  # noqa: BLE001
                continue
        return []

    def tier3_notice_body_parse(self, now: datetime) -> list[ScheduleItem]:
        # Already parses detail pages in tier1/2; keep explicit fallback on zh-tw
        return self._parse_rsc_news("zh-tw", tier=3, now=now, fetch_detail=True)

    def tier4_html_scrape(self, now: datetime) -> list[ScheduleItem]:
        html = fetch_text(self.meta.official_url)
        items: list[ScheduleItem] = []
        for title in re.findall(r'"title"\s*:\s*"([^"]{5,90})"', html):
            cat = classify_item(title)
            if not is_currency_relevant(title, cat):
                continue
            items.append(
                ScheduleItem(
                    id=f"ef-html-{abs(hash(title)) % 1000000}",
                    game_id="endfield",
                    title=title,
                    category=cat,
                    start_at=None,
                    end_at=None,
                    source_tier=4,
                    source_lang="ko",
                    source_name="엔드필드 공식 HTML",
                    source_url=self.meta.official_url,
                    confidence="low",
                )
            )
        return items[:10]
