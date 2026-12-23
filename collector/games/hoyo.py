"""Collectors for HoYoverse games: Genshin Impact & Zenless Zone Zero."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ..date_parser import (
    KST,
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


class HoYoCollector(BaseGameCollector):
    """Shared 4-tier collector for HoYoverse games (Genshin Impact, ZZZ)."""

    def __init__(
        self,
        meta: GameMeta,
        gids: int,
        ann_api_url_template: str | None = None,
        ann_content_url_template: str | None = None,
        news_page_url: str = "",
    ) -> None:
        self.meta = meta
        self.gids = gids
        self.ann_api_url_template = ann_api_url_template
        self.ann_content_url_template = ann_content_url_template
        self.news_page_url = news_page_url

    def _collect_ann_api(self, lang_code: str, tier: int, now: datetime) -> list[ScheduleItem]:
        if not self.ann_api_url_template:
            return []
        list_url = self.ann_api_url_template.format(lang=lang_code)
        payload = fetch_json(list_url)
        if payload.get("retcode") != 0:
            return []

        content_by_id: dict[int, str] = {}
        if self.ann_content_url_template:
            try:
                c_payload = fetch_json(self.ann_content_url_template.format(lang=lang_code))
                for entry in c_payload.get("data", {}).get("list", []):
                    aid = entry.get("ann_id")
                    if aid:
                        content_by_id[int(aid)] = strip_html(entry.get("content", ""))
            except Exception:  # noqa: BLE001
                pass

        items: list[ScheduleItem] = []
        for group in payload.get("data", {}).get("list", []):
            for ann in group.get("list", []):
                title = strip_html(ann.get("title") or ann.get("subtitle") or "")
                if not title:
                    continue
                ann_id = ann.get("ann_id")
                body = content_by_id.get(int(ann_id), "") if ann_id else ""
                # Ignore permanent community/system links (end year >= 2029)
                end_raw = ann.get("end_time", "")
                start_raw = ann.get("start_time", "")
                start_dt = parse_single_datetime(start_raw, now, default_tz_hours=8)
                end_dt = parse_single_datetime(end_raw, now, default_tz_hours=8)
                if end_dt and end_dt.year >= now.year + 2:
                    continue

                cat = classify_item(title, body)
                if not is_currency_relevant(title, cat, body):
                    continue

                # Prefer body-extracted exact period if announcement list end_time is missing
                if body and not end_dt:
                    b_start, b_end, _ = extract_date_range(body, now, default_tz_hours=8)
                    start_dt = start_dt or b_start
                    end_dt = end_dt or b_end

                items.append(
                    ScheduleItem(
                        id=f"{self.meta.id}-ann-{ann_id}",
                        game_id=self.meta.id,
                        title=title,
                        category=cat,
                        start_at=start_dt.isoformat() if start_dt else None,
                        end_at=end_dt.isoformat() if end_dt else None,
                        source_tier=tier,  # type: ignore[arg-type]
                        source_lang=lang_code,
                        source_name=f"HoYo 공지 API ({lang_code})",
                        source_url=self.meta.official_url,
                        rewards_hint=extract_rewards_hint(title, body),
                        summary=(body[:160] + "…") if len(body) > 160 else body,
                        banner_url=ann.get("banner", ""),
                        confidence="high" if end_dt else "medium",
                    )
                )
        return items

    def _collect_hoyolab_news(
        self,
        lang_hdr: str,
        tier: int,
        now: datetime,
        require_dates: bool = False,
    ) -> list[ScheduleItem]:
        items: list[ScheduleItem] = []
        for post_type in (1, 2, 3):  # 1=Notices, 2=Events, 3=Info (Genshin banners live in 3!)
            url = (
                f"https://bbs-api-os.hoyolab.com/community/post/wapi/getNewsList"
                f"?gids={self.gids}&page_size=25&type={post_type}"
            )
            data = fetch_json(url, headers={"x-rpc-language": lang_hdr})
            if data.get("retcode") != 0:
                continue
            for row in data.get("data", {}).get("list", []):
                post: dict[str, Any] = row.get("post", {})
                title = (post.get("subject") or "").strip()
                if not title:
                    continue
                body = strip_html(post.get("content", ""))
                cat = classify_item(title, body)
                if not is_currency_relevant(title, cat, body):
                    continue

                created_ts = post.get("created_at")
                post_dt = (
                    datetime.fromtimestamp(created_ts, tz=KST)
                    if isinstance(created_ts, (int, float)) and created_ts > 0
                    else None
                )
                if post_dt and (now - post_dt).days > 60:
                    continue

                start_dt, end_dt, est = extract_date_range(
                    body,
                    reference_now=post_dt or now,
                    default_tz_hours=9,
                    fallback_start=post_dt,
                )
                if require_dates and not end_dt:
                    continue

                if not start_dt and post_dt:
                    start_dt = post_dt
                if start_dt and end_dt and start_dt > end_dt:
                    start_dt = post_dt if (post_dt and post_dt <= end_dt) else None

                post_id = post.get("post_id", "")
                cover_url = post.get("cover") or ""
                if not cover_url:
                    img_list = row.get("image_list") or []
                    if isinstance(img_list, list) and img_list:
                        cover_url = img_list[0].get("url", "")
                if not cover_url and isinstance(row.get("cover"), dict):
                    cover_url = row["cover"].get("url", "")

                disp_title = title
                subtitle = ""
                is_rerun = False
                if cat == "pickup":
                    disp_title, subtitle = format_pickup_titles(title, body, self.meta.id, lang_hdr.split("-")[0])
                    is_rerun = ("복각" in title) or ("복각" in body[:600])

                items.append(
                    ScheduleItem(
                        id=f"{self.meta.id}-hl-{post_id}",
                        game_id=self.meta.id,
                        title=disp_title,
                        subtitle=subtitle,
                        category=cat,
                        start_at=start_dt.isoformat() if start_dt else None,
                        end_at=end_dt.isoformat() if end_dt else None,
                        source_tier=tier,  # type: ignore[arg-type]
                        source_lang=lang_hdr.split("-")[0],
                        source_name=f"HoYoLAB API ({lang_hdr})",
                        source_url=f"https://www.hoyolab.com/article/{post_id}",
                        rewards_hint=extract_rewards_hint(title, body),
                        summary=(body[:160] + "…") if len(body) > 160 else body,
                        is_estimated_end=est,
                        is_rerun=is_rerun,
                        banner_url=cover_url,
                        confidence="high" if end_dt else "low",
                    )
                )
        return items

    def tier1_korean_api(self, now: datetime) -> list[ScheduleItem]:
        items: list[ScheduleItem] = []
        if self.ann_api_url_template:
            try:
                items.extend(self._collect_ann_api("ko", tier=1, now=now))
            except Exception:  # noqa: BLE001
                pass
        try:
            hl_items = self._collect_hoyolab_news("ko-kr", tier=1, now=now, require_dates=False)
            items = self._merge_unique(items, hl_items)
        except Exception:  # noqa: BLE001
            if not items:
                raise
        return items

    def tier2_foreign_api(self, now: datetime) -> list[ScheduleItem]:
        items: list[ScheduleItem] = []
        for lang in ("en", "ja"):
            if self.ann_api_url_template:
                try:
                    items = self._merge_unique(items, self._collect_ann_api(lang, tier=2, now=now))
                except Exception:  # noqa: BLE001
                    pass
        for hl_lang in ("en-us", "ja-jp"):
            try:
                items = self._merge_unique(
                    items,
                    self._collect_hoyolab_news(hl_lang, tier=2, now=now, require_dates=False),
                )
            except Exception:  # noqa: BLE001
                pass
            if len(items) >= self.min_structured_items:
                break
        return items

    def tier3_notice_body_parse(self, now: datetime) -> list[ScheduleItem]:
        # Deep body parse from HoYoLAB official notices across post types
        return self._collect_hoyolab_news("ko-kr", tier=3, now=now, require_dates=True)

    def tier4_html_scrape(self, now: datetime) -> list[ScheduleItem]:
        if not self.news_page_url:
            return []
        import re

        html = fetch_text(self.news_page_url)
        items: list[ScheduleItem] = []
        for title in re.findall(r'"title"\s*:\s*"([^"]{5,90})"', html):
            cat = classify_item(title)
            if not is_currency_relevant(title, cat):
                continue
            items.append(
                ScheduleItem(
                    id=f"{self.meta.id}-html-{abs(hash(title)) % 1000000}",
                    game_id=self.meta.id,
                    title=title,
                    category=cat,
                    start_at=None,
                    end_at=None,
                    source_tier=4,
                    source_lang="ko",
                    source_name="공식 웹페이지 HTML",
                    source_url=self.news_page_url,
                    rewards_hint=extract_rewards_hint(title),
                    confidence="low",
                )
            )
        return items[:12]


def build_genshin_collector() -> HoYoCollector:
    return HoYoCollector(
        meta=GameMeta(
            id="genshin",
            name_ko="원신",
            name_en="Genshin Impact",
            server="Asia (UTC+8/KST)",
            accent_color="#4ecdc4",
            status="live",
            official_url="https://genshin.hoyoverse.com/ko/news",
            currency_name="원석",
            reset_hour_kst=5,
        ),
        gids=2,
        ann_api_url_template=(
            "https://sg-hk4e-api.hoyoverse.com/common/hk4e_global/announcement/api/getAnnList"
            "?game=hk4e&game_biz=hk4e_global&lang={lang}&bundle_id=hk4e_global"
            "&platform=pc&region=os_asia&level=60&uid=0"
        ),
        ann_content_url_template=(
            "https://sg-hk4e-api.hoyoverse.com/common/hk4e_global/announcement/api/getAnnContent"
            "?game=hk4e&game_biz=hk4e_global&lang={lang}&bundle_id=hk4e_global"
            "&platform=pc&region=os_asia&level=60"
        ),
        news_page_url="https://genshin.hoyoverse.com/ko/news",
    )


def build_zzz_collector() -> HoYoCollector:
    return HoYoCollector(
        meta=GameMeta(
            id="zzz",
            name_ko="젠레스 존 제로",
            name_en="Zenless Zone Zero",
            server="Asia (UTC+8/KST)",
            accent_color="#f7b731",
            status="live",
            official_url="https://zenless.hoyoverse.com/ko-kr/news",
            currency_name="폴리크롬",
            reset_hour_kst=5,
        ),
        gids=8,
        news_page_url="https://zenless.hoyoverse.com/ko-kr/news",
    )
