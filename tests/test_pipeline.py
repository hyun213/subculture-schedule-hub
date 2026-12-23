"""Unit tests for the 4-tier fallback orchestrator and recurring scheduler."""

from __future__ import annotations

import unittest
from datetime import datetime

from collector.date_parser import KST
from collector.games.base import BaseGameCollector
from collector.models import GameMeta, ScheduleItem
from collector.recurring import generate_recurring_items


class _DummyFallbackCollector(BaseGameCollector):
    min_structured_items = 2

    def __init__(self, fail_t1: bool = False, fail_t2: bool = False) -> None:
        self.fail_t1 = fail_t1
        self.fail_t2 = fail_t2
        self.meta = GameMeta(
            id="dummy",
            name_ko="더미 게임",
            name_en="Dummy",
            server="Asia",
            accent_color="#ffffff",
            status="live",
            official_url="https://example.com",
            currency_name="재화",
        )

    def tier1_korean_api(self, now: datetime) -> list[ScheduleItem]:
        if self.fail_t1:
            raise RuntimeError("KR API down")
        return [
            ScheduleItem(
                id="d1", game_id="dummy", title="한국어 이벤트", category="event",
                start_at=now.isoformat(), end_at=now.isoformat(),
                source_tier=1, source_lang="ko", source_name="T1", source_url="https://example.com",
            )
        ]

    def tier2_foreign_api(self, now: datetime) -> list[ScheduleItem]:
        if self.fail_t2:
            raise RuntimeError("EN API down")
        return [
            ScheduleItem(
                id="d2", game_id="dummy", title="EN Event", category="event",
                start_at=now.isoformat(), end_at=now.isoformat(),
                source_tier=2, source_lang="en", source_name="T2", source_url="https://example.com",
            )
        ]

    def tier3_notice_body_parse(self, now: datetime) -> list[ScheduleItem]:
        return [
            ScheduleItem(
                id="d3", game_id="dummy", title="공지 본문 이벤트", category="event",
                start_at=now.isoformat(), end_at=now.isoformat(),
                source_tier=3, source_lang="ko", source_name="T3", source_url="https://example.com",
            )
        ]

    def tier4_html_scrape(self, now: datetime) -> list[ScheduleItem]:
        return [
            ScheduleItem(
                id="d4", game_id="dummy", title="HTML 이벤트", category="event",
                start_at=None, end_at=None,
                source_tier=4, source_lang="ko", source_name="T4", source_url="https://example.com",
            )
        ]


class TestPipeline(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 22, 19, 0, tzinfo=KST)

    def test_escalates_from_partial_tier1_to_tier2_and_skips_3_4(self) -> None:
        c = _DummyFallbackCollector(fail_t1=False, fail_t2=False)
        items, report = c.collect(self.now)
        self.assertEqual(len(items), 2)
        self.assertEqual(report.used_tiers, [1, 2])
        statuses = {a.tier: a.status for a in report.attempts}
        self.assertEqual(statuses[1], "partial")
        self.assertEqual(statuses[2], "success")
        self.assertEqual(statuses[3], "skipped")
        self.assertEqual(statuses[4], "skipped")

    def test_escalates_to_tier3_and_tier4_when_t1_and_t2_fail(self) -> None:
        c = _DummyFallbackCollector(fail_t1=True, fail_t2=True)
        items, report = c.collect(self.now)
        self.assertEqual(len(items), 2)
        self.assertEqual(report.used_tiers, [3, 4])
        statuses = {a.tier: a.status for a in report.attempts}
        self.assertEqual(statuses[1], "failed")
        self.assertEqual(statuses[2], "failed")
        self.assertEqual(statuses[3], "partial")

    def test_recurring_items_cover_live_games(self) -> None:
        items = generate_recurring_items(self.now)
        live_games = ("genshin", "wuwa", "zzz", "nte", "silver_palace", "azur_promilia", "endfield")
        for gid in live_games:
            cats = {i.category for i in items if i.game_id == gid}
            self.assertIn("weekly", cats, f"{gid} missing weekly")
            self.assertIn("endgame", cats, f"{gid} missing endgame")
        for item in items:
            self.assertIsNotNone(item.end_at)
            self.assertNotRegex(item.title, r"\([A-Za-z]{2,}")

    def test_serverless_cache_hit_and_fallback(self) -> None:
        from unittest.mock import patch
        import api.schedules as sched_api

        sched_api._CACHE["payload"] = None
        sched_api._CACHE["ts"] = 0.0
        fake_payload = {
            "items": [],
            "games": [],
            "reports": [{"game_id": "genshin", "live_items": 3}],
            "generated_at": self.now.isoformat(),
        }
        with patch.object(sched_api, "run_collection", return_value=dict(fake_payload)) as mocked:
            p1, st1 = sched_api.get_schedules_payload(force_refresh=False)
            p2, st2 = sched_api.get_schedules_payload(force_refresh=False)
            p3, st3 = sched_api.get_schedules_payload(force_refresh=True)
            self.assertEqual(st1, "MISS")
            self.assertEqual(st2, "HIT")
            self.assertEqual(st3, "REFRESHED")
            self.assertEqual(mocked.call_count, 2)
            self.assertEqual(p1["runtime_mode"], "vercel-serverless")

        # When upstream yields 0 live items, return stale cache instead of overwriting with empty data
        empty_payload = {"items": [], "games": [], "reports": [{"game_id": "genshin", "live_items": 0}]}
        with patch.object(sched_api, "run_collection", return_value=empty_payload):
            p4, st4 = sched_api.get_schedules_payload(force_refresh=True)
            self.assertEqual(st4, "STALE")
            self.assertEqual(p4["runtime_mode"], "vercel-serverless")

    def test_dedup_recurring_against_live_endgame(self) -> None:
        from scripts.collect import _merge_recurring_items

        live = [
            ScheduleItem(
                id="live-gi-leyline",
                game_id="genshin",
                title="「지맥 제압전」 이벤트: 혼돈의 지맥을 향한 도전",
                category="endgame",
                start_at=self.now.isoformat(),
                end_at=self.now.isoformat(),
                source_tier=1,
                source_lang="ko",
                source_name="HoYoLAB",
                source_url="https://example.com",
            )
        ]
        recurring = generate_recurring_items(self.now)
        kept, counts = _merge_recurring_items(live, recurring)
        leyline_kept = [it for it in kept if it.game_id == "genshin" and "지맥 제압전" in it.title]
        self.assertEqual(leyline_kept, [])
        self.assertEqual(counts["genshin"], 3)


if __name__ == "__main__":
    unittest.main()
