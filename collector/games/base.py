"""Base 4-tier pipeline orchestrator for every game collector."""

from __future__ import annotations

from abc import ABC
from datetime import datetime

from ..date_parser import KST, clean_title, localize_foreign_title
from ..models import GameCollectionReport, GameMeta, ScheduleItem, TierAttempt


class BaseGameCollector(ABC):
    """
    Executes the 4-tier collection pipeline:
      Tier 1: Korean structured API
      Tier 2: Foreign structured API fallback (when Tier 1 fails or has missing schedules)
      Tier 3: Official announcement API + body text parsing
      Tier 4: Official webpage HTML scraping fallback
    """

    meta: GameMeta
    min_structured_items: int = 2

    def tier1_korean_api(self, now: datetime) -> list[ScheduleItem]:
        return []

    def tier2_foreign_api(self, now: datetime) -> list[ScheduleItem]:
        return []

    def tier3_notice_body_parse(self, now: datetime) -> list[ScheduleItem]:
        return []

    def tier4_html_scrape(self, now: datetime) -> list[ScheduleItem]:
        return []

    def _has_dated_active_items(self, items: list[ScheduleItem]) -> bool:
        return any(item.end_at is not None for item in items)

    def _merge_unique(self, existing: list[ScheduleItem], incoming: list[ScheduleItem]) -> list[ScheduleItem]:
        import re

        seen_keys = {self._dedup_key(i) for i in existing}
        kr_maint_days = {
            (i.game_id, (i.start_at or "")[:10])
            for i in existing
            if i.source_lang in ("ko", "kr") and i.category == "maintenance" and i.start_at
        }
        merged = list(existing)
        for item in incoming:
            item.title = localize_foreign_title(clean_title(item.title), item.game_id, item.source_lang)
            if item.subtitle:
                item.subtitle = localize_foreign_title(clean_title(item.subtitle), item.game_id, item.source_lang)
            if item.start_at and item.end_at and item.start_at > item.end_at:
                item.start_at = None
            key = self._dedup_key(item)
            if item.source_lang not in ("ko", "kr"):
                if item.category == "maintenance" and item.start_at and (item.game_id, item.start_at[:10]) in kr_maint_days:
                    continue
                if self._has_same_version_or_day(existing, item):
                    continue
            if key not in seen_keys:
                seen_keys.add(key)
                merged.append(item)
        return merged

    @staticmethod
    def _dedup_key(item: ScheduleItem) -> str:
        norm_title = "".join(ch for ch in item.title.lower() if ch.isalnum())
        return f"{item.game_id}:{norm_title[:36]}"

    @staticmethod
    def _has_same_version_or_day(existing: list[ScheduleItem], item: ScheduleItem) -> bool:
        import re

        vm = re.search(r"(\d+\.\d+)", item.title)
        if vm:
            ver = vm.group(1)
            for ex in existing:
                if ex.source_lang in ("ko", "kr") and ex.game_id == item.game_id and ex.category == item.category:
                    if ver in ex.title:
                        return True
        return False

    def _is_fresh(self, item: ScheduleItem, now: datetime) -> bool:
        if item.end_at:
            try:
                end_dt = datetime.fromisoformat(item.end_at)
                if (now - end_dt).total_seconds() > 5 * 86400:
                    return False
            except ValueError:
                pass
        elif item.start_at:
            try:
                start_dt = datetime.fromisoformat(item.start_at)
                if (now - start_dt).total_seconds() > 45 * 86400:
                    return False
            except ValueError:
                pass
        return True

    def collect(self, now: datetime | None = None) -> tuple[list[ScheduleItem], GameCollectionReport]:
        cur = (now or datetime.now(KST)).astimezone(KST)
        report = GameCollectionReport(game_id=self.meta.id, game_name=self.meta.name_ko)
        collected: list[ScheduleItem] = []

        tiers = [
            (1, "한국어 구조화 API", self.tier1_korean_api),
            (2, "외국어 구조화 API 보완", self.tier2_foreign_api),
            (3, "공식 공지 API 본문 파싱", self.tier3_notice_body_parse),
            (4, "공식 웹페이지 HTML 파싱", self.tier4_html_scrape),
        ]

        for tier_num, label, fn in tiers:
            # Stop escalating once we already have rich fresh Korean dated items
            if tier_num > 1 and len(collected) >= self.min_structured_items and self._has_dated_active_items(collected):
                report.attempts.append(
                    TierAttempt(
                        tier=tier_num,
                        label=label,
                        status="skipped",
                        items_found=0,
                        detail="상위 단계에서 충분한 한국어 일정 수집 완료",
                    )
                )
                continue

            try:
                raw_found = fn(cur)
                found = [it for it in raw_found if self._is_fresh(it, cur)]
                if found:
                    before = len(collected)
                    collected = self._merge_unique(collected, found)
                    added = len(collected) - before
                    if tier_num not in report.used_tiers and added > 0:
                        report.used_tiers.append(tier_num)
                    status = (
                        "success"
                        if len(collected) >= self.min_structured_items and self._has_dated_active_items(collected)
                        else "partial"
                    )
                    report.attempts.append(
                        TierAttempt(
                            tier=tier_num,
                            label=label,
                            status=status,
                            items_found=len(found),
                            detail=f"{len(found)}건 탐지 (신규 {added}건 반영)",
                        )
                    )
                else:
                    report.attempts.append(
                        TierAttempt(
                            tier=tier_num,
                            label=label,
                            status="empty",
                            items_found=0,
                            detail="유효한 일정 항목 없음",
                        )
                    )
            except Exception as exc:  # noqa: BLE001
                report.attempts.append(
                    TierAttempt(
                        tier=tier_num,
                        label=label,
                        status="failed",
                        items_found=0,
                        detail=str(exc)[:180],
                    )
                )

        filtered = collected
        report.live_items = len(filtered)
        report.total_items = len(filtered)
        if not filtered and all(a.status == "failed" for a in report.attempts):
            report.error = "모든 자동 수집 단계 실패 (네트워크 또는 사이트 구조 변경 확인 필요)"
        return filtered, report
