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
    """Generate recurring endgame & weekly chore schedules for all active games."""
    cur = (now or datetime.now(KST)).astimezone(KST)
    items: list[ScheduleItem] = []

    w_mon_5 = _next_weekly_window(cur, reset_weekday=0, reset_hour=5)
    w_mon_4 = _next_weekly_window(cur, reset_weekday=0, reset_hour=4)

    # 1. 원신 (Genshin Impact - Asia Server resets 05:00 KST)
    # 환상극: 매월 1일 05:00 KST / 나선 비경: 매월 16일 05:00 KST
    gi_theater = _monthly_day_window(cur, reset_day=1, reset_hour=5)
    gi_abyss = _monthly_day_window(cur, reset_day=16, reset_hour=5)
    items.extend([
        ScheduleItem(
            id=f"gi-weekly-{w_mon_5[0].strftime('%Y%m%d')}",
            game_id="genshin",
            title="주간 보스 3회(레진 반값) & 선계/평판 주간 숙제",
            category="weekly",
            start_at=w_mon_5[0].isoformat(),
            end_at=w_mon_5[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="고정 주기 계산기 (Asia 05:00 KST)",
            source_url="https://genshin.hoyoverse.com/ko/news",
            rewards_hint="원석/육성 재료/선계 화폐",
            summary="매주 월요일 05:00 KST 초기화. 영역 토벌 반값 3회, 매개 변수 변환기, 진주 기행 주간 임무를 확인하세요.",
            is_recurring=True,
            confidence="high",
        ),
        ScheduleItem(
            id=f"gi-theater-{gi_theater[0].strftime('%Y%m%d')}",
            game_id="genshin",
            title="환상극 (Imaginarium Theater) 시즌 초기화",
            category="endgame",
            start_at=gi_theater[0].isoformat(),
            end_at=gi_theater[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="고정 주기 계산기 (매월 1일 05:00 KST)",
            source_url="https://genshin.hoyoverse.com/ko/news",
            rewards_hint="원석 최대 800+",
            summary="매월 1일 05:00 KST 초기화. 월말 마감 전 공연 보상을 꼭 수령하세요.",
            is_recurring=True,
            confidence="high",
        ),
        ScheduleItem(
            id=f"gi-abyss-{gi_abyss[0].strftime('%Y%m%d')}",
            game_id="genshin",
            title="나선 비경 (Spiral Abyss) 9~12층 시즌",
            category="endgame",
            start_at=gi_abyss[0].isoformat(),
            end_at=gi_abyss[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="고정 주기 계산기 (매월 16일 05:00 KST)",
            source_url="https://genshin.hoyoverse.com/ko/news",
            rewards_hint="원석 최대 800",
            summary="매월 16일 05:00 KST 초기화. 15일/16일 새벽 전에 36별 원석을 챙기세요.",
            is_recurring=True,
            confidence="high",
        ),
    ])

    # 2. 명조 (Wuthering Waves - Asia Server resets 05:00 KST)
    # 역경의 탑 / 죽음의 노래와 바닷속 폐허 (4주 주기 교차 또는 2주 주기)
    wuwa_tower = _epoch_cycle_window(cur, datetime(2026, 1, 5, 5, 0, tzinfo=KST), 28)
    wuwa_wastes = _epoch_cycle_window(cur, datetime(2026, 1, 19, 5, 0, tzinfo=KST), 28)
    items.extend([
        ScheduleItem(
            id=f"wuwa-weekly-{w_mon_5[0].strftime('%Y%m%d')}",
            game_id="wuwa",
            title="주간 강적(3회) & 천개의 문/판타지아 주간 보상",
            category="weekly",
            start_at=w_mon_5[0].isoformat(),
            end_at=w_mon_5[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="고정 주기 계산기 (Asia 05:00 KST)",
            source_url="https://wutheringwaves.kurogames.com/kr/main/news",
            rewards_hint="별의 소리/에코 육성 재료",
            summary="매주 월요일 05:00 KST 초기화. 주간 보스 3회와 선약 방송국/주간 콘텐츠 보상을 확인하세요.",
            is_recurring=True,
            confidence="high",
        ),
        ScheduleItem(
            id=f"wuwa-tower-{wuwa_tower[0].strftime('%Y%m%d')}",
            game_id="wuwa",
            title="역경의 탑 (심경 구역) 시즌 초기화",
            category="endgame",
            start_at=wuwa_tower[0].isoformat(),
            end_at=wuwa_tower[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="고정 주기 계산기 (4주 주기 월 05:00 KST)",
            source_url="https://wutheringwaves.kurogames.com/kr/main/news",
            rewards_hint="별의 소리",
            summary="주기 마감 시 미수령 별의 소리가 소멸됩니다. 마감 전 30별/오버클럭 보상을 확인하세요.",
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
            source_name="고정 주기 계산기 (4주 주기 월 05:00 KST)",
            source_url="https://wutheringwaves.kurogames.com/kr/main/news",
            rewards_hint="별의 소리",
            summary="역경의 탑과 교차 로테이션되는 엔드 콘텐츠. 마감 전 점수 보상을 수령하세요.",
            is_recurring=True,
            confidence="medium",
        ),
    ])

    # 3. 젠레스 존 제로 (ZZZ - Asia Server resets 05:00 KST)
    # 시유 방어전 (2주), 위험한 강습전 (2주 교차)
    zzz_shiyu = _epoch_cycle_window(cur, datetime(2026, 1, 2, 5, 0, tzinfo=KST), 14)
    zzz_assault = _epoch_cycle_window(cur, datetime(2026, 1, 9, 5, 0, tzinfo=KST), 14)
    items.extend([
        ScheduleItem(
            id=f"zzz-weekly-{w_mon_5[0].strftime('%Y%m%d')}",
            game_id="zzz",
            title="제로 공동 주간 현상금 & 노토리우스 사냥(3회)",
            category="weekly",
            start_at=w_mon_5[0].isoformat(),
            end_at=w_mon_5[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="고정 주기 계산기 (Asia 05:00 KST)",
            source_url="https://zenless.hoyoverse.com/ko-kr/news",
            rewards_hint="폴리크롬/조사 실적/Bangboo 티켓",
            summary="매주 월요일 05:00 KST 초기화. 제로 공동 현상금 8000점 & 노토리우스 무료 3회를 놓치지 마세요.",
            is_recurring=True,
            confidence="high",
        ),
        ScheduleItem(
            id=f"zzz-shiyu-{zzz_shiyu[0].strftime('%Y%m%d')}",
            game_id="zzz",
            title="시유 방어전 격변 노드 시즌",
            category="endgame",
            start_at=zzz_shiyu[0].isoformat(),
            end_at=zzz_shiyu[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="고정 주기 계산기 (격주 금 05:00 KST)",
            source_url="https://zenless.hoyoverse.com/ko-kr/news",
            rewards_hint="폴리크롬 720+",
            summary="2주 주기로 초기화되는 시유 방어전. 마감 전 S등급 폴리크롬을 챙기세요.",
            is_recurring=True,
            confidence="high",
        ),
        ScheduleItem(
            id=f"zzz-assault-{zzz_assault[0].strftime('%Y%m%d')}",
            game_id="zzz",
            title="위험한 강습전 (Deadly Assault) 시즌",
            category="endgame",
            start_at=zzz_assault[0].isoformat(),
            end_at=zzz_assault[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="고정 주기 계산기 (격주 금 05:00 KST)",
            source_url="https://zenless.hoyoverse.com/ko-kr/news",
            rewards_hint="폴리크롬 300+",
            summary="6별만 달성해도 폴리크롬 보상을 전부 수령할 수 있습니다.",
            is_recurring=True,
            confidence="high",
        ),
    ])

    # 4. 이환 아시아섭 (NTE)
    items.append(
        ScheduleItem(
            id=f"nte-weekly-{w_mon_5[0].strftime('%Y%m%d')}",
            game_id="nte",
            title="주간 의뢰 & 이상 구역/보스 주간 숙제",
            category="weekly",
            start_at=w_mon_5[0].isoformat(),
            end_at=w_mon_5[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="고정 주기 계산기 (Asia 주간)",
            source_url="https://nte.perfectworld.com/kr/main.html",
            rewards_hint="주간 가챠/육성 재화",
            summary="매주 월요일 초기화되는 주간 의뢰 및 제한 횟수 보상을 확인하세요.",
            is_recurring=True,
            confidence="medium",
        )
    )

    # 5. 실버 팰리스 (Silver Palace)
    items.append(
        ScheduleItem(
            id=f"sp-weekly-{w_mon_4[0].strftime('%Y%m%d')}",
            game_id="silver_palace",
            title="실버니아 주간 의뢰 & 주간 토벌 보상",
            category="weekly",
            start_at=w_mon_4[0].isoformat(),
            end_at=w_mon_4[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="고정 주기 계산기 (주간 초기화)",
            source_url="https://silverpalace.elementagames.com/ko-kr/news",
            rewards_hint="주간 재화/강화 재료",
            summary="정식 오픈 초기 주간 임무 및 이벤트 상점 주간 구매 제한을 확인하세요.",
            is_recurring=True,
            confidence="medium",
        )
    )

    # 6. 아주르 프로밀리아 (Azur Promilia KR)
    items.append(
        ScheduleItem(
            id=f"azur-weekly-{w_mon_4[0].strftime('%Y%m%d')}",
            game_id="azur_promilia",
            title="주간 탐험/키보 의뢰 & 주간 상점 리셋",
            category="weekly",
            start_at=w_mon_4[0].isoformat(),
            end_at=w_mon_4[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="고정 주기 계산기 (주간 초기화)",
            source_url="https://azurpromilia.nexon.com/news/event",
            rewards_hint="주간 재화/키보 육성 자원",
            summary="매주 월요일 리셋 전 주간 미션 및 교환 상점 물품을 챙기세요.",
            is_recurring=True,
            confidence="medium",
        )
    )

    # 7. 명일방주: 엔드필드 (Arknights: Endfield)
    items.append(
        ScheduleItem(
            id=f"endfield-weekly-{w_mon_4[0].strftime('%Y%m%d')}",
            game_id="endfield",
            title="주간 작전/프로토콜 임무 & SKPORT 출석 점검",
            category="weekly",
            start_at=w_mon_4[0].isoformat(),
            end_at=w_mon_4[1].isoformat(),
            source_tier=0,
            source_lang="recurring",
            source_name="고정 주기 계산기 (월 04:00 KST)",
            source_url="https://endfield.gryphline.com/ko-kr/news",
            rewards_hint="오로베릴/육성 자원",
            summary="매주 월요일 초기화되는 주간 작전 목표 및 SKPORT 웹 출석 보상을 확인하세요.",
            is_recurring=True,
            confidence="medium",
        )
    )

    return items
