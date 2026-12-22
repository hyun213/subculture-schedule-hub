"""Deterministic recurring endgame and weekly chore schedules (KST)."""

from __future__ import annotations

from datetime import datetime, timedelta

from .date_parser import KST
from .models import ScheduleItem


def _next_weekly_window(now: datetime, reset_weekday: int = 0, reset_hour: int = 4) -> tuple[datetime, datetime]:
    """Return current weekly cycle (start_kst, end_kst) resetting on reset_weekday (0=Mon) at reset_hour."""
    today_reset = now.replace(hour=reset_hour, minute=0, second=0, microsecond=0)
    days_since = (now.weekday() - reset_weekday) % 7
    start = today_reset - timedelta(days=days_since)
    if now < start:
        start -= timedelta(days=7)
    end = start + timedelta(days=7) - timedelta(minutes=1)
    return start, end


def _monthly_day_window(now: datetime, reset_day: int, reset_hour: int = 5) -> tuple[datetime, datetime]:
    """Return current monthly cycle starting on reset_day of month."""
    if now.day > reset_day or (now.day == reset_day and now.hour >= reset_hour):
        start_month = now.replace(day=reset_day, hour=reset_hour, minute=0, second=0, microsecond=0)
    else:
        first_of_this = now.replace(day=1, hour=reset_hour, minute=0, second=0, microsecond=0)
        prev_month_last = first_of_this - timedelta(days=1)
        start_month = prev_month_last.replace(day=reset_day)

    if start_month.month == 12:
        next_month = start_month.replace(year=start_month.year + 1, month=1)
    else:
        next_month = start_month.replace(month=start_month.month + 1)
    return start_month, next_month - timedelta(minutes=1)


def _epoch_cycle_window(
    now: datetime,
    anchor_kst: datetime,
    period_days: int,
) -> tuple[datetime, datetime]:
    """Return current fixed-N-day cycle window aligned to an official anchor timestamp."""
    elapsed = (now - anchor_kst).total_seconds()
    period_sec = period_days * 86400
    cycle_idx = int(elapsed // period_sec)
    start = anchor_kst + timedelta(seconds=cycle_idx * period_sec)
    end = start + timedelta(seconds=period_sec) - timedelta(minutes=1)
    return start, end


def generate_recurring_items(now: datetime | None = None) -> list[ScheduleItem]:
    """Generate recurring endgame & weekly chore schedules for all games."""
    cur = (now or datetime.now(KST)).astimezone(KST)
    items: list[ScheduleItem] = []

    w_mon_5 = _next_weekly_window(cur, reset_weekday=0, reset_hour=5)
    w_mon_4 = _next_weekly_window(cur, reset_weekday=0, reset_hour=4)

    # 1. 원신 (매주 월 05:00 / 환상극 매월 1일 / 나선 비경 매월 16일 / 지맥 제압전 버전 주기)
    gi_theater = _monthly_day_window(cur, reset_day=1, reset_hour=5)
    gi_abyss = _monthly_day_window(cur, reset_day=16, reset_hour=5)
    gi_leyline = _epoch_cycle_window(cur, datetime(2026, 12, 9, 5, 0, tzinfo=KST), 42)
    items.extend([
        ScheduleItem(
            id=f"gi-weekly-{w_mon_5[0].strftime('%Y%m%d')}",
            game_id="genshin",
            title="주간 보스 3회 & 선계·평판 주간 숙제",
            category="weekly",
            start_at=w_mon_5[0].isoformat(),
            end_at=w_mon_5[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="고정 주기 계산기",
            source_url="https://genshin.hoyoverse.com/ko/news",
            rewards_hint="육성 재료·선계 화폐",
            summary="매주 월요일 05:00 초기화. 영역 토벌 레진 반값 3회와 매개 변수 변환기를 확인하세요.",
            is_recurring=True,
            confidence="high",
        ),
        ScheduleItem(
            id=f"gi-theater-{gi_theater[0].strftime('%Y%m%d')}",
            game_id="genshin",
            title="현실 속 환상극 시즌 초기화",
            category="endgame",
            start_at=gi_theater[0].isoformat(),
            end_at=gi_theater[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="매월 1일 초기화",
            source_url="https://genshin.hoyoverse.com/ko/news",
            rewards_hint="원석 최대 800+",
            summary="매월 1일 05:00 초기화. 월말 마감 전 공연 보상을 꼭 수령하세요.",
            is_recurring=True,
            confidence="high",
        ),
        ScheduleItem(
            id=f"gi-abyss-{gi_abyss[0].strftime('%Y%m%d')}",
            game_id="genshin",
            title="나선 비경 9~12층 시즌 초기화",
            category="endgame",
            start_at=gi_abyss[0].isoformat(),
            end_at=gi_abyss[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="매월 16일 초기화",
            source_url="https://genshin.hoyoverse.com/ko/news",
            rewards_hint="원석 최대 800",
            summary="매월 16일 05:00 초기화. 마감 전 36별 원석을 챙기세요.",
            is_recurring=True,
            confidence="high",
        ),
        ScheduleItem(
            id=f"gi-leyline-{gi_leyline[0].strftime('%Y%m%d')}",
            game_id="genshin",
            title="지맥 제압전 시즌 도전",
            category="endgame",
            start_at=gi_leyline[0].isoformat(),
            end_at=gi_leyline[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="버전 주기 초기화",
            source_url="https://genshin.hoyoverse.com/ko/news",
            rewards_hint="깨달음의 가루·성유물",
            summary="버전 단위로 갱신되는 상시 전투 엔컨. 원석 보상은 없으나 성유물 파밍 및 변환 재료를 얻습니다.",
            is_recurring=True,
            is_estimated_end=True,
            confidence="medium",
        ),
    ])

    # 2. 명조: 워더링 웨이브
    wuwa_tower = _epoch_cycle_window(cur, datetime(2026, 1, 5, 5, 0, tzinfo=KST), 28)
    wuwa_wastes = _epoch_cycle_window(cur, datetime(2026, 1, 19, 5, 0, tzinfo=KST), 28)
    items.extend([
        ScheduleItem(
            id=f"wuwa-weekly-{w_mon_5[0].strftime('%Y%m%d')}",
            game_id="wuwa",
            title="주간 강적 3회 & 천개의 문 주간 보상",
            category="weekly",
            start_at=w_mon_5[0].isoformat(),
            end_at=w_mon_5[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="고정 주기 계산기",
            source_url="https://wutheringwaves.kurogames.com/kr/main/news",
            rewards_hint="별의 소리·에코 재료",
            summary="매주 월요일 05:00 초기화. 주간 보스 3회와 선약 방송국 주간 임무를 확인하세요.",
            is_recurring=True,
            confidence="high",
        ),
        ScheduleItem(
            id=f"wuwa-tower-{wuwa_tower[0].strftime('%Y%m%d')}",
            game_id="wuwa",
            title="역경의 탑 심경 구역 시즌 초기화",
            category="endgame",
            start_at=wuwa_tower[0].isoformat(),
            end_at=wuwa_tower[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="4주 주기 초기화",
            source_url="https://wutheringwaves.kurogames.com/kr/main/news",
            rewards_hint="별의 소리",
            summary="주기 마감 시 미수령 별의 소리가 소멸됩니다. 마감 전 목표 별 보상을 수령하세요.",
            is_recurring=True,
            confidence="medium",
        ),
        ScheduleItem(
            id=f"wuwa-wastes-{wuwa_wastes[0].strftime('%Y%m%d')}",
            game_id="wuwa",
            title="죽음의 노래와 바닷속 폐허 시즌 초기화",
            category="endgame",
            start_at=wuwa_wastes[0].isoformat(),
            end_at=wuwa_wastes[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="4주 주기 초기화",
            source_url="https://wutheringwaves.kurogames.com/kr/main/news",
            rewards_hint="별의 소리",
            summary="역경의 탑과 교차 로테이션되는 엔드 콘텐츠. 마감 전 점수 보상을 수령하세요.",
            is_recurring=True,
            confidence="medium",
        ),
    ])

    # 3. 젠레스 존 제로
    zzz_shiyu = _epoch_cycle_window(cur, datetime(2026, 1, 2, 5, 0, tzinfo=KST), 14)
    zzz_assault = _epoch_cycle_window(cur, datetime(2026, 1, 9, 5, 0, tzinfo=KST), 14)
    items.extend([
        ScheduleItem(
            id=f"zzz-weekly-{w_mon_5[0].strftime('%Y%m%d')}",
            game_id="zzz",
            title="제로 공동 주간 현상금 & 노토리우스 사냥",
            category="weekly",
            start_at=w_mon_5[0].isoformat(),
            end_at=w_mon_5[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="고정 주기 계산기",
            source_url="https://zenless.hoyoverse.com/ko-kr/news",
            rewards_hint="폴리크롬·변조 티켓",
            summary="매주 월요일 05:00 초기화. 제로 공동 현상금 8,000점과 노토리우스 사냥 무료 3회를 챙기세요.",
            is_recurring=True,
            confidence="high",
        ),
        ScheduleItem(
            id=f"zzz-shiyu-{zzz_shiyu[0].strftime('%Y%m%d')}",
            game_id="zzz",
            title="시유 방어전 격변 노드 시즌 초기화",
            category="endgame",
            start_at=zzz_shiyu[0].isoformat(),
            end_at=zzz_shiyu[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="격주 금요일 초기화",
            source_url="https://zenless.hoyoverse.com/ko-kr/news",
            rewards_hint="폴리크롬 720+",
            summary="2주 주기로 초기화되는 시유 방어전. 마감 전 S등급 폴리크롬을 챙기세요.",
            is_recurring=True,
            confidence="high",
        ),
        ScheduleItem(
            id=f"zzz-assault-{zzz_assault[0].strftime('%Y%m%d')}",
            game_id="zzz",
            title="위험한 강습전 시즌 초기화",
            category="endgame",
            start_at=zzz_assault[0].isoformat(),
            end_at=zzz_assault[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="격주 금요일 초기화",
            source_url="https://zenless.hoyoverse.com/ko-kr/news",
            rewards_hint="폴리크롬 300+",
            summary="6별만 달성해도 폴리크롬 보상을 전부 수령할 수 있습니다.",
            is_recurring=True,
            confidence="high",
        ),
    ])

    # 4. 실버 팰리스 (사고 실험 엔컨 + 힐베르트 호텔 주간 공적)
    sp_thought = _epoch_cycle_window(cur, datetime(2026, 12, 14, 5, 0, tzinfo=KST), 28)
    items.extend([
        ScheduleItem(
            id=f"sp-weekly-{w_mon_5[0].strftime('%Y%m%d')}",
            game_id="silver_palace",
            title="힐베르트 호텔 주간 공적 & 실버니아 토벌",
            category="weekly",
            start_at=w_mon_5[0].isoformat(),
            end_at=w_mon_5[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="매주 월 05:00 초기화",
            source_url="https://silverpalace.elementagames.com/ko-kr/news",
            rewards_hint="리액터 결정·추리 탄환",
            summary="매주 월요일 오전 5시 초기화. 힐베르트 호텔 공적 3,000점 및 주간 보상을 챙기세요.",
            is_recurring=True,
            confidence="high",
        ),
        ScheduleItem(
            id=f"sp-thought-{sp_thought[0].strftime('%Y%m%d')}",
            game_id="silver_palace",
            title="사고 실험 브레인스토밍 2파티 엔컨",
            category="endgame",
            start_at=sp_thought[0].isoformat(),
            end_at=sp_thought[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="시즌 주기 추정",
            source_url="https://silverpalace.elementagames.com/ko-kr/news",
            rewards_hint="추리 탄환·리액터 결정",
            summary="2개 파티 총 8명으로 도전하는 고난도 전투 엔드 콘텐츠. 시즌 마감 전 보상을 수령하세요.",
            is_recurring=True,
            is_estimated_end=True,
            confidence="medium",
        ),
    ])

    # 5. 이환 아시아섭 (궤도 너머/고리 엔컨 + 이상 순례/금고런 주간 숙제)
    nte_orbit = _epoch_cycle_window(cur, datetime(2026, 12, 7, 5, 0, tzinfo=KST), 28)
    items.extend([
        ScheduleItem(
            id=f"nte-weekly-{w_mon_5[0].strftime('%Y%m%d')}",
            game_id="nte",
            title="이상 순례 주간 보스 & 실버·골드 금고런",
            category="weekly",
            start_at=w_mon_5[0].isoformat(),
            end_at=w_mon_5[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="매주 월 05:00 초기화",
            source_url="https://nte.perfectworld.com/kr/main.html",
            rewards_hint="폰즈·육성 재료",
            summary="매주 월요일 오전 5시 초기화. 이상 순례 보스 토벌과 주간 필드 금고 루트를 확인하세요.",
            is_recurring=True,
            confidence="high",
        ),
        ScheduleItem(
            id=f"nte-orbit-{nte_orbit[0].strftime('%Y%m%d')}",
            game_id="nte",
            title="궤도 너머 · 고리 심화 전투 엔컨",
            category="endgame",
            start_at=nte_orbit[0].isoformat(),
            end_at=nte_orbit[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="시즌 주기 추정",
            source_url="https://nte.perfectworld.com/kr/main.html",
            rewards_hint="환석·한정 재화",
            summary="다파티 편성으로 도전하는 주기별 심화 전투 엔드 콘텐츠. 초기화 전 환석 보상을 챙기세요.",
            is_recurring=True,
            is_estimated_end=True,
            confidence="medium",
        ),
    ])

    # 6. 아주르 프로밀리아 (변화의 고리 엔컨 + 위기 토벌/재앙의 잔영 주간)
    azur_ring = _epoch_cycle_window(cur, datetime(2026, 11, 30, 4, 0, tzinfo=KST), 28)
    items.extend([
        ScheduleItem(
            id=f"azur-weekly-{w_mon_4[0].strftime('%Y%m%d')}",
            game_id="azur_promilia",
            title="위기 토벌 키스톤 & 재앙의 잔영 주간 초기화",
            category="weekly",
            start_at=w_mon_4[0].isoformat(),
            end_at=w_mon_4[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="매주 월요일 초기화",
            source_url="https://azurpromilia.nexon.com/news/event",
            rewards_hint="주간 재화·상점 교환",
            summary="매주 월요일 리셋 전 위기 토벌 입장권 소진, 재앙의 잔영 및 주간 상점을 챙기세요.",
            is_recurring=True,
            confidence="high",
        ),
        ScheduleItem(
            id=f"azur-ring-{azur_ring[0].strftime('%Y%m%d')}",
            game_id="azur_promilia",
            title="차원의 유적: 변화의 고리 시즌 도전",
            category="endgame",
            start_at=azur_ring[0].isoformat(),
            end_at=azur_ring[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="시즌 주기 추정",
            source_url="https://azurpromilia.nexon.com/news/event",
            rewards_hint="소환 재화·성장 자원",
            summary="2개 파티로 보스를 공략하는 시즌제 고난도 전투 엔드 콘텐츠. 시즌 종료 전 보상을 수령하세요.",
            is_recurring=True,
            is_estimated_end=True,
            confidence="medium",
        ),
    ])

    # 7. 명일방주: 엔드필드 (프로토콜 공간 엔컨 + 주간 작전)
    ef_proto = _epoch_cycle_window(cur, datetime(2026, 12, 7, 4, 0, tzinfo=KST), 28)
    items.extend([
        ScheduleItem(
            id=f"endfield-weekly-{w_mon_4[0].strftime('%Y%m%d')}",
            game_id="endfield",
            title="주간 작전 임무 & 웹 출석 보상",
            category="weekly",
            start_at=w_mon_4[0].isoformat(),
            end_at=w_mon_4[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="매주 월 04:00 초기화",
            source_url="https://endfield.gryphline.com/ko-kr/news",
            rewards_hint="오로베릴·육성 자원",
            summary="매주 월요일 초기화되는 주간 작전 목표와 웹 출석 체크 보상을 확인하세요.",
            is_recurring=True,
            confidence="high",
        ),
        ScheduleItem(
            id=f"endfield-proto-{ef_proto[0].strftime('%Y%m%d')}",
            game_id="endfield",
            title="프로토콜 공간: 위험한 재현 · 리허설 도전",
            category="endgame",
            start_at=ef_proto[0].isoformat(),
            end_at=ef_proto[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="반복 도전 콘텐츠",
            source_url="https://endfield.gryphline.com/ko-kr/news",
            rewards_hint="오로베릴·오퍼레이터 육성",
            summary="싱글 중심 구조의 고난도 반복 전투 콘텐츠입니다. 미클리어 스테이지 보상을 확인하세요.",
            is_recurring=True,
            is_estimated_end=True,
            confidence="medium",
        ),
    ])

    return items
