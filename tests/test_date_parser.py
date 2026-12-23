"""Unit tests for multilingual date parsing and classification."""

from __future__ import annotations

import unittest
from datetime import datetime

from collector.date_parser import (
    KST,
    classify_item,
    clean_title,
    extract_date_range,
    extract_rewards_hint,
    format_pickup_titles,
    is_currency_relevant,
    localize_foreign_title,
)


class TestDateParser(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 22, 19, 0, tzinfo=KST)

    def test_zzz_kst_range(self) -> None:
        text = "[이벤트 기간] 2026/12/23 11:00(KST) ~ 2027/01/12 04:59(KST)\n폴리크롬 보상"
        start, end, est = extract_date_range(text, reference_now=self.now)
        self.assertFalse(est)
        self.assertEqual(start, datetime(2026, 12, 23, 11, 0, tzinfo=KST))
        self.assertEqual(end, datetime(2027, 1, 12, 4, 59, tzinfo=KST))

    def test_genshin_utc8_conversion_to_kst(self) -> None:
        text = "[이벤트 기간] 2026년 12월 18일 ~ 2027년 1월 26일 23:59 (UTC+8)"
        start, end, _ = extract_date_range(text, reference_now=self.now)
        self.assertIsNotNone(start)
        self.assertIsNotNone(end)
        # 23:59 UTC+8 == 00:59 next day KST
        self.assertEqual(end, datetime(2027, 1, 27, 0, 59, tzinfo=KST))

    def test_endfield_update_after_range(self) -> None:
        text = "시간: 「뜻밖의 만남, 버섯 동산 대모험」 버전 업데이트 후 ~ 2026/12/23 11:59(서버 시간)"
        start, end, _ = extract_date_range(text, reference_now=self.now)
        self.assertIsNotNone(start)
        # 서버 시간 (UTC+8) 11:59 == 12:59 KST
        self.assertEqual(end, datetime(2026, 12, 23, 12, 59, tzinfo=KST))

    def test_short_mm_dd_range_year_rollover(self) -> None:
        text = "설문 조사 안내 (12/21 ~ 01/05)"
        start, end, _ = extract_date_range(text, reference_now=self.now)
        self.assertEqual(start.year, 2026)
        self.assertEqual(end.year, 2027)
        self.assertEqual((end.month, end.day), (1, 5))

    def test_classification_title_priority(self) -> None:
        self.assertEqual(
            classify_item("「신규 프로그램」 이벤트 설명", "버전 업데이트 후 개방"),
            "event",
        )
        self.assertEqual(
            classify_item("「모루, 배낭, 그리고 벌꿀」 특별 허가 헤드헌팅", "이벤트 출석 포함"),
            "pickup",
        )
        self.assertEqual(
            classify_item("시유 방어전 격변 노드 시즌", ""),
            "endgame",
        )

    def test_rewards_extraction(self) -> None:
        hint = extract_rewards_hint("이벤트", "완료 시 폴리크롬 및 Bangboo 티켓을 드립니다.")
        self.assertIn("폴리크롬", hint)
        self.assertIn("변조 티켓", hint)

    def test_clean_and_localize_titles(self) -> None:
        self.assertEqual(clean_title("환상극 (Imaginarium Theater) 시즌"), "환상극 시즌")
        self.assertEqual(clean_title("무한대 (ANANTA)"), "무한대")
        self.assertEqual(clean_title("이벤트_새싹의 여정"), "이벤트 · 새싹의 여정")
        self.assertEqual(
            localize_foreign_title("[Version 4.0 Featured Resonator/Weapon Convene: Phase Ⅰ]", "wuwa", "en"),
            "명조 4.0 버전 전반기 캐릭터·무기 이벤트 튜닝",
        )
        self.assertEqual(
            classify_item("3.4 버전 발견한 문제 및 게임 최적화", "시유 방어전 관련 수정"),
            "maintenance",
        )

    def test_pickup_character_title_and_subtitle(self) -> None:
        t1, s1 = format_pickup_titles("치요 「월하가인」 운명 관측", "", "azur_promilia", "ko")
        self.assertEqual(t1, "치요")
        self.assertEqual(s1, "「월하가인」 운명 관측")

        t2, s2 = format_pickup_titles(
            "「모루, 배낭, 그리고 벌꿀」 특별 허가 헤드헌팅",
            "6성 오퍼레이터 [케르]의 획득 확률이 증가합니다.",
            "endfield",
            "ko",
        )
        self.assertEqual(t2, "케르")
        self.assertEqual(s2, "「모루, 배낭, 그리고 벌꿀」 특별 허가 헤드헌팅")

        t3, s3 = format_pickup_titles(
            "[Version 4.0 Featured Resonator/Weapon Convene: Phase Ⅰ]",
            "During the event, 5-Star Resonator: Anna receives boosted drop rates!",
            "wuwa",
            "en",
        )
        self.assertEqual(t3, "안나")
        self.assertEqual(s3, "명조 4.0 버전 전반기 캐릭터·무기 이벤트 튜닝")

        t4, s4 = format_pickup_titles(
            "7.3 버전 이벤트 기원 알림 제1회",
            "● 이벤트 기간에 한정 ★5 캐릭터 「부활한 얼음 왕관·아나스타샤(얼음)」의 기원 획득 확률 대폭 증가!",
            "genshin",
            "ko",
        )
        self.assertEqual(t4, "아나스타샤")
        self.assertEqual(s4, "7.3 버전 이벤트 기원 알림 제1회")

        t5, s5 = format_pickup_titles(
            "「개미의 복수」 기간 한정 공연 오프닝",
            "한정 5성 캐릭터 「신데렐라」가 기간 한정으로 등장합니다!",
            "silver_palace",
            "ko",
        )
        self.assertEqual(t5, "신데렐라")
        self.assertEqual(s5, "「개미의 복수」 기간 한정 공연 오프닝")

    def test_same_day_time_range_and_no_inverted_end_only(self) -> None:
        maint = "● 점검 기간: 2026년 12월 2일 07:00 ~ 12:00(KST)\n보상: 환석×300"
        s, e, _ = extract_date_range(maint, reference_now=self.now)
        self.assertEqual(s, datetime(2026, 12, 2, 7, 0, tzinfo=KST))
        self.assertEqual(e, datetime(2026, 12, 2, 12, 0, tzinfo=KST))

        # When collection runs after end_dt, start_dt must not be set after end_dt
        late_now = datetime(2026, 12, 23, 18, 50, tzinfo=KST)
        post_created = datetime(2026, 11, 24, 13, 0, tzinfo=KST)
        end_only_txt = "기간: 버전 업데이트 후 ~ 2026/12/23 11:59(서버 시간)"
        s2, e2, _ = extract_date_range(
            end_only_txt,
            reference_now=late_now,
            fallback_start=post_created,
        )
        self.assertEqual(s2, post_created)
        self.assertEqual(e2, datetime(2026, 12, 23, 12, 59, tzinfo=KST))
        self.assertLessEqual(s2, e2)

    def test_noise_filtering_and_battle_rush_classification(self) -> None:
        self.assertFalse(is_currency_relevant("생일 축하해, 프로미아", "event"))
        self.assertFalse(is_currency_relevant("코스튬 [로빈·은하의 리듬] 출시!", "maintenance"))
        self.assertFalse(is_currency_relevant("별을 줍는 밤 보상 규칙", "event"))
        self.assertFalse(is_currency_relevant("특가 패키지 신규 일람", "event"))
        self.assertTrue(is_currency_relevant("「별을 줍는 밤」 이벤트 안내", "event"))
        self.assertEqual(classify_item("명조 4.0 버전 배틀 러시 이벤트", ""), "event")


if __name__ == "__main__":
    unittest.main()
