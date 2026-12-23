"""Multilingual date-range parser, KST normalizer, and event classifier."""

from __future__ import annotations

import html
import re
from datetime import datetime, timedelta, timezone
from typing import Literal

from .models import CategoryType

KST = timezone(timedelta(hours=9), name="KST")

# Timezone hint -> offset in hours from UTC
TZ_OFFSETS = {
    "KST": 9,
    "JST": 9,
    "UTC+9": 9,
    "GMT+9": 9,
    "UTC+8": 8,
    "GMT+8": 8,
    "CST": 8,
    "SGT": 8,
    "서버 시간": 8,   # Asia server in HoYo / WuWa / etc. is typically UTC+8
    "아시아 서버": 8,
    "SERVER TIME": 8,
    "UTC": 0,
}

# Patterns matching a full or partial date+time token
DATE_TOKEN = (
    r"(?:"
    r"(?P<y>\d{4})\s*[./년-]\s*(?P<m>\d{1,2})\s*[./월-]\s*(?P<d>\d{1,2})\s*일?"
    r"|(?P<m2>\d{1,2})\s*[./월-]\s*(?P<d2>\d{1,2})\s*일?"
    r")"
    r"(?:\s*(?:\([가-힣A-Za-z]{1,3}\))?\s*(?P<hh>\d{1,2}):(?P<mm>\d{2})(?::(?P<ss>\d{2}))?)?"
    r"(?:\s*\(?(?P<tz>KST|JST|UTC\s*[+-]\s*\d+|GMT\s*[+-]\s*\d+|서버\s*시간|Server\s*Time)\)?)?"
)

RANGE_PATTERN = re.compile(
    rf"(?P<start>{DATE_TOKEN.replace('?P<', '?P<s_')})"
    r"\s*(?:~|～|-|–|—|부터|to)\s*"
    rf"(?P<end>{DATE_TOKEN.replace('?P<', '?P<e_')})",
    re.IGNORECASE,
)

SAME_DAY_TIME_RANGE_PATTERN = re.compile(
    rf"(?P<start>{DATE_TOKEN.replace('?P<', '?P<s_')})"
    r"\s*(?:~|～|-|–|—|부터|to)\s*"
    r"(?P<e_hh>\d{1,2}):(?P<e_mm>\d{2})(?::(?P<e_ss>\d{2}))?"
    r"(?:\s*\(?(?P<e_tz>KST|JST|UTC\s*[+-]\s*\d+|GMT\s*[+-]\s*\d+|서버\s*시간|Server\s*Time)\)?)?",
    re.IGNORECASE,
)

MONTH_MAP = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6,
    "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}

EN_DATE_PATTERN = re.compile(
    r"(?P<mon>Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
    r"\s+(?P<d>\d{1,2})(?:st|nd|rd|th)?,?\s*(?P<y>\d{4})?"
    r"(?:\s+(?P<hh>\d{1,2}):(?P<mm>\d{2}))?",
    re.IGNORECASE,
)


def strip_html(raw: str) -> str:
    """Convert HTML snippet to clean plain text preserving line breaks."""
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<\s*br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</\s*(?:p|div|li|tr|h[1-6])\s*>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"<[^>]*$", "", text)
    text = re.sub(r"[ \t\r]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def _resolve_tz_offset(tz_str: str | None, default_offset: int = 9) -> timezone:
    if not tz_str:
        return timezone(timedelta(hours=default_offset))
    norm = re.sub(r"\s+", "", tz_str).upper()
    if norm in ("KST", "JST"):
        return KST
    if "서버시간" in norm or "SERVERTIME" in norm:
        return timezone(timedelta(hours=8))
    m = re.match(r"^(?:UTC|GMT)([+-]\d+)$", norm)
    if m:
        return timezone(timedelta(hours=int(m.group(1))))
    return timezone(timedelta(hours=default_offset))


def parse_single_datetime(
    raw: str,
    reference_now: datetime | None = None,
    default_tz_hours: int = 9,
    default_hour: int = 0,
    default_minute: int = 0,
) -> datetime | None:
    """Parse a single date/datetime string and convert to KST."""
    if not raw:
        return None
    ref = reference_now or datetime.now(KST)

    m = re.search(
        r"(?:(?P<y>\d{4})\s*[./년-]\s*)?(?P<m>\d{1,2})\s*[./월-]\s*(?P<d>\d{1,2})\s*일?"
        r"(?:\s*(?:\([가-힣A-Za-z]{1,3}\))?\s*(?P<hh>\d{1,2}):(?P<mm>\d{2})(?::(?P<ss>\d{2}))?)?"
        r"(?:\s*\(?(?P<tz>KST|JST|UTC\s*[+-]\s*\d+|GMT\s*[+-]\s*\d+|서버\s*시간|Server\s*Time)\)?)?",
        raw,
        re.IGNORECASE,
    )
    if m:
        year = int(m.group("y")) if m.group("y") else ref.year
        month = int(m.group("m"))
        day = int(m.group("d"))
        hour = int(m.group("hh")) if m.group("hh") else default_hour
        minute = int(m.group("mm")) if m.group("mm") else default_minute
        second = int(m.group("ss")) if m.group("ss") else 0
        if not m.group("y") and month < ref.month - 6:
            year += 1
        try:
            tz = _resolve_tz_offset(m.group("tz"), default_tz_hours)
            return datetime(year, month, day, hour, minute, second, tzinfo=tz).astimezone(KST)
        except ValueError:
            return None

    m_en = EN_DATE_PATTERN.search(raw)
    if m_en:
        month = MONTH_MAP[m_en.group("mon").lower()]
        day = int(m_en.group("d"))
        year = int(m_en.group("y")) if m_en.group("y") else ref.year
        hour = int(m_en.group("hh")) if m_en.group("hh") else default_hour
        minute = int(m_en.group("mm")) if m_en.group("mm") else default_minute
        try:
            tz = timezone(timedelta(hours=default_tz_hours))
            return datetime(year, month, day, hour, minute, tzinfo=tz).astimezone(KST)
        except ValueError:
            return None
    return None


def _build_dt_from_match(
    m: re.Match[str],
    prefix: str,
    ref: datetime,
    fallback_year: int | None,
    default_tz: int,
    is_end: bool,
) -> datetime | None:
    y_raw = m.group(f"{prefix}y")
    mon_raw = m.group(f"{prefix}m") or m.group(f"{prefix}m2")
    day_raw = m.group(f"{prefix}d") or m.group(f"{prefix}d2")
    if not mon_raw or not day_raw:
        return None
    month = int(mon_raw)
    day = int(day_raw)
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return None

    year = int(y_raw) if y_raw else (fallback_year or ref.year)
    if not y_raw and month < ref.month - 6:
        year += 1

    hh_raw = m.group(f"{prefix}hh")
    mm_raw = m.group(f"{prefix}mm")
    ss_raw = m.group(f"{prefix}ss")
    hour = int(hh_raw) if hh_raw else (23 if is_end else 0)
    minute = int(mm_raw) if mm_raw else (59 if is_end else 0)
    second = int(ss_raw) if ss_raw else 0

    tz_raw = m.group(f"{prefix}tz")
    tz = _resolve_tz_offset(tz_raw, default_tz)
    try:
        return datetime(year, month, day, hour, minute, second, tzinfo=tz).astimezone(KST)
    except ValueError:
        return None


def extract_date_range(
    text: str,
    reference_now: datetime | None = None,
    default_tz_hours: int = 9,
    fallback_start: datetime | None = None,
) -> tuple[datetime | None, datetime | None, bool]:
    """
    Extract (start_kst, end_kst, is_estimated_end) from notice/event text.
    Prioritizes lines containing period/schedule keywords.
    """
    if not text:
        return None, None, False
    ref = (reference_now or datetime.now(KST)).astimezone(KST)

    # Check if whole text mentions UTC+8 / UTC+9 / KST as default context
    context_tz = default_tz_hours
    if re.search(r"\b(?:KST|JST|UTC\+9)\b", text, re.I):
        context_tz = 9
    elif re.search(r"(?:UTC\+8|서버\s*시간|Server\s*Time)", text, re.I):
        context_tz = 8

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    priority_lines = [
        ln for ln in lines
        if re.search(r"(?:이벤트\s*기간|진행\s*기간|기원\s*기간|모집\s*기간|개방\s*기간|점검\s*기간|점검\s*시간|일정|기간|Duration|Event\s*Period|Schedule|期間)", ln, re.I)
    ]
    ordered_chunks = priority_lines + ["\n".join(lines)]

    for chunk in ordered_chunks:
        candidates: list[tuple[int, datetime, datetime]] = []

        for m in RANGE_PATTERN.finditer(chunk):
            end_tz_str = m.group("e_tz") or m.group("s_tz")
            start_tz_str = m.group("s_tz") or m.group("e_tz")
            s_tz = _resolve_tz_offset(start_tz_str, context_tz).utcoffset(None)
            e_tz = _resolve_tz_offset(end_tz_str, context_tz).utcoffset(None)
            s_offset = int(s_tz.total_seconds() // 3600) if s_tz else context_tz
            e_offset = int(e_tz.total_seconds() // 3600) if e_tz else context_tz

            start_dt = _build_dt_from_match(m, "s_", ref, None, s_offset, is_end=False)
            if not start_dt:
                continue
            end_dt = _build_dt_from_match(m, "e_", ref, start_dt.year, e_offset, is_end=True)
            if not end_dt:
                continue
            if end_dt < start_dt and not m.group("e_y"):
                try:
                    end_dt = end_dt.replace(year=start_dt.year + 1)
                except ValueError:
                    pass
            if end_dt >= start_dt and (end_dt - start_dt).days <= 365:
                candidates.append((m.start(), start_dt, end_dt))

        for m in SAME_DAY_TIME_RANGE_PATTERN.finditer(chunk):
            if not m.group("s_hh"):
                continue
            end_tz_str = m.group("e_tz") or m.group("s_tz")
            start_tz_str = m.group("s_tz") or m.group("e_tz")
            s_tz = _resolve_tz_offset(start_tz_str, context_tz).utcoffset(None)
            e_tz = _resolve_tz_offset(end_tz_str, context_tz).utcoffset(None)
            s_offset = int(s_tz.total_seconds() // 3600) if s_tz else context_tz
            e_offset = int(e_tz.total_seconds() // 3600) if e_tz else context_tz

            start_dt = _build_dt_from_match(m, "s_", ref, None, s_offset, is_end=False)
            if not start_dt:
                continue
            e_hh = int(m.group("e_hh"))
            e_mm = int(m.group("e_mm"))
            e_ss = int(m.group("e_ss")) if m.group("e_ss") else 0
            if not (0 <= e_hh <= 23 and 0 <= e_mm <= 59):
                continue
            tz = timezone(timedelta(hours=e_offset))
            # Build on start date in its local timezone, then convert to KST
            s_local = start_dt.astimezone(tz)
            end_local = s_local.replace(hour=e_hh, minute=e_mm, second=e_ss)
            if end_local < s_local:
                end_local += timedelta(days=1)
            end_dt = end_local.astimezone(KST)
            candidates.append((m.start(), start_dt, end_dt))

        if candidates:
            candidates.sort(key=lambda x: x[0])
            _, s_dt, e_dt = candidates[0]
            return s_dt, e_dt, False

    # Fallback: "... 버전 업데이트 후 ~ YYYY/MM/DD HH:MM" or "서버 오픈 후 ~ YYYY/MM/DD HH:MM"
    end_only = re.search(
        r"(?:버전\s*업데이트\s*(?:이후|후)|서버\s*오픈\s*(?:이후|후)|업데이트\s*(?:이후|후)|점검\s*(?:이후|후)|개방\s*(?:이후|후)|오픈\s*(?:이후|후)|(?:After\s+the\s+)?Version\s+[\d.]+\s+update|After\s+the\s+update)\s*(?:~|～|-|–|to)\s*"
        rf"(?P<end>{DATE_TOKEN.replace('?P<', '?P<e_')})",
        text,
        re.IGNORECASE,
    )
    if end_only:
        end_dt = _build_dt_from_match(end_only, "e_", ref, ref.year, context_tz, is_end=True)
        if end_dt:
            start_cand = fallback_start.astimezone(KST) if fallback_start else ref
            if start_cand > end_dt:
                start_cand = min(ref, end_dt) if ref <= end_dt else None
            return start_cand, end_dt, False

    return None, None, False


def clean_title(title: str) -> str:
    """Remove parenthetical English tags and awkward raw board separators from titles."""
    if not title:
        return ""
    cleaned = title.strip()
    # Remove parenthetical English-only / timezone labels like (Imaginarium Theater), (ANANTA), (KST), (UTC+8)
    cleaned = re.sub(r"\s*\([A-Za-z0-9\s:+\-./&']*[A-Za-z]{2,}[A-Za-z0-9\s:+\-./&']*\)", "", cleaned)
    # Clean raw board underscore prefixes like "이벤트_새싹의 여정" or "테마 이벤트_..."
    cleaned = re.sub(r"^((?:[가-힣A-Za-z0-9\s]+)?이벤트)\s*_\s*", r"\1 · ", cleaned)
    cleaned = re.sub(r"\s*_\s*", " · ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned.strip()


GAME_KO_NAMES = {
    "wuwa": "명조",
    "nte": "이환",
    "genshin": "원신",
    "zzz": "젠레스 존 제로",
    "silver_palace": "실버 팰리스",
    "azur_promilia": "아주르 프로밀리아",
    "endfield": "엔드필드",
    "ananta": "무한대",
}


def localize_foreign_title(title: str, game_id: str, lang: str) -> str:
    """Convert common Tier-2 foreign official titles into natural Korean."""
    if lang in ("ko", "kr", "recurring"):
        return clean_title(title)

    t = clean_title(title)
    gname = GAME_KO_NAMES.get(game_id, "")

    # Wuthering Waves EN -> natural Korean
    m_convene = re.search(
        r"\[?Version\s*([\d.]+)\s+Featured\s+Resonator/Weapon\s+Convene(?::\s*Phase\s*([ⅠⅡI12]+))?\]?",
        t,
        re.I,
    )
    if m_convene:
        ver = m_convene.group(1)
        phase = m_convene.group(2)
        phase_ko = " 전반기" if phase in ("Ⅰ", "I", "1") else (" 후반기" if phase in ("Ⅱ", "II", "2") else "")
        return f"{gname} {ver} 버전{phase_ko} 캐릭터·무기 이벤트 튜닝".strip()

    if re.search(r"Collab\s+Convene", t, re.I):
        return f"{gname} × 사이버펑크: 엣지러너 콜라보 이벤트 튜닝".strip()

    m_maint = re.search(r"Version\s*([\d.]+)\s+Update\s+Maintenance\s+Notice", t, re.I)
    if m_maint:
        return f"{gname} {m_maint.group(1)} 버전 업데이트 점검 안내".strip()

    m_up = re.search(r"Upcoming\s+Events\s+in\s+Wuthering\s+Waves\s+Version\s*([\d.]+)", t, re.I)
    if m_up:
        return f"{gname} {m_up.group(1)} 버전 신규 이벤트 미리보기".strip()

    if re.search(r"Event\s+Preview\s*\|\s*\[", t, re.I):
        return f"{gname} 신규 기간 한정 이벤트 예고".strip()

    m_rush = re.search(r"V([\d.]+)\s+Wuthering\s+Waves\s+Battle\s+Rush", t, re.I)
    if m_rush:
        return f"{gname} {m_rush.group(1)} 버전 배틀 러시 이벤트".strip()

    if re.search(r"Fan\s+Creation\s+Event", t, re.I):
        m_ver = re.search(r"V([\d.]+)", t, re.I)
        ver_str = f" {m_ver.group(1)} 버전" if m_ver else ""
        return f"{gname}{ver_str} 창작 작품 공모전".strip()

    # NTE / generic EN -> Korean
    if re.search(r"Server\s+Maintenance\s+Notice", t, re.I):
        return f"{gname} 서버 점검 공지".strip()

    m_pre = re.search(r"Version\s*([\d.]+)\s+PC\s+Pre-?Download\s+Available", t, re.I)
    if m_pre:
        return f"{gname} {m_pre.group(1)} 버전 PC 사전 다운로드 오픈".strip()

    return t


EN_CHAR_MAP = {
    "Anna": "안나",
    "Lucilla": "루시엘",
    "Lynae": "린네",
    "Mornye": "모니에",
    "David": "데이비드",
    "Lucy": "루시",
    "Rebecca": "레베카",
    "Bulante": "브란트",
    "Phoebe": "페비",
    "Zani": "젠니",
}


def extract_pickup_character(title: str, body: str = "") -> str:
    """Extract featured character/agent/operator/resonator name(s) for pickup cards."""
    # 1. Azur Promilia style: "치요 「월하가인」 운명 관측"
    m_az = re.match(r"^\s*([가-힣]{2,10})\s*[「\[]([^」\]]+)[」\]]\s*(?:운명\s*관측|모집|픽업)", title)
    if m_az:
        return m_az.group(1).strip()

    # 2. Title explicit character quote: "에이전트 「태양을 가져온 자」"
    m_t = re.search(r"(?:에이전트|오퍼레이터|공명자|캐릭터)\s*[「\[]([^」\]]{1,20})[」\]]", title)
    if m_t:
        return m_t.group(1).strip()

    # 3. Body explicit Korean rarity + role + [Name] / 「Name」
    names: list[str] = []
    ko_pats = [
        r"(?:한정\s*)?(?:★\s*[56]|[56]성|S급)\s*(?:오퍼레이터|에이전트|공명자|캐릭터|동기)\s*(?:[「\[](?:[^」\]]+·)?([^」\]()]+)(?:\([^)]*\))?[」\]]|[\[「]([^\]」]+)[\]」])",
        r"확률이\s*증가하는\s*(?:★\s*[56]|[56]성|S급)\s*(?:오퍼레이터|에이전트|공명자|캐릭터)(?:는|은)\s*[\[「]([^\]」]{1,24})[\]」]",
        r"픽업\s*(?:캐릭터|오퍼레이터|에이전트|공명자)\s*[:：]?\s*[\[「]?([가-힣A-Za-z0-9\s]{2,18})[\]」]?",
    ]
    for pat in ko_pats:
        for m in re.finditer(pat, body[:2500]):
            raw_cand = m.group(1) or (m.group(2) if m.lastindex and m.lastindex >= 2 else "")
            cand = clean_title(raw_cand or "").strip()
            # Clean Genshin style "부활한 얼음 왕관·아나스타샤(얼음)" -> "아나스타샤"
            if "·" in cand:
                cand = cand.split("·")[-1].strip()
            cand = re.sub(r"\([^)]*\)$", "", cand).strip()
            if cand and cand not in names and not re.search(r"(?:무기|W-엔진|광추|튜닝|변조|헤드헌팅)", cand):
                names.append(cand)
        if names:
            break

    if names:
        return " · ".join(names[:2])

    # 4. English Resonator/Character fallback (WuWa EN etc.)
    m_en = re.search(r"5-Star\s+(?:Resonator|Character|Agent|Operator)\s*:\s*([A-Z][a-zA-Z]+)", body[:1500])
    if m_en:
        raw_en = m_en.group(1).strip()
        return EN_CHAR_MAP.get(raw_en, raw_en)

    return ""


def format_pickup_titles(title: str, body: str, game_id: str, lang: str) -> tuple[str, str]:
    """Return (display_title, gray_subtitle) for pickup banners."""
    banner_title = localize_foreign_title(clean_title(title), game_id, lang)
    char = extract_pickup_character(title, body)
    if not char:
        return banner_title, ""
    sub = re.sub(rf"^{re.escape(char)}\s+", "", banner_title).strip()
    if sub == char:
        sub = ""
    return char, sub


def _match_category_text(txt: str) -> CategoryType | None:
    if any(k in txt for k in (
        "발견한 문제", "오류 수정", "오류 안내", "확인 중 오류", "수정 안내", "알려진 문제",
        "게임 최적화", "패치 안내", "무중단 패치", "점검", "업데이트 안내", "업데이트 설명",
        "사전 다운로드", "pre-download", "maintenance", "known issues", "개발자 통신",
        "최소 요구 시스템", "코스튬", "구매 관련 문제",
    )):
        return "maintenance"

    if any(k in txt for k in (
        "특별 방송", "프리뷰 방송", "공식 방송", "생방송", "special program", "livestream",
        "공개 미리보기",
    )):
        return "livestream"

    if any(k in txt for k in (
        "나선 비경", "환상극", "지맥 제압전", "역경의 탑", "바닷속 폐허", "시유 방어전",
        "위험한 강습전", "강습전", "사고 실험", "브레인스토밍", "변화의 고리", "궤도 너머",
        "프로토콜 공간", "엔드 콘텐츠", "엔드콘텐츠", "shiyu", "spiral abyss",
        "imaginarium", "tower of adversity", "whimpering wastes", "deadly assault",
    )):
        return "endgame"

    if any(k in txt for k in (
        "리두 펀드", "기행", "패스",
    )):
        return "event"

    if any(k in txt for k in (
        "픽업", "기원", "튜닝", "변조", "헤드헌팅", "모집", "확률 업", "출현 확률",
        "한정 캐릭터", "한정 무기", "한정 채널", "운명 관측",
        "기간 한정 공연", "기간 한정 독백", "기간 한정 보드",
        "convene", "banner", "event wish", "signal search", "headhunting", "무기 공명",
    )):
        return "pickup"

    if any(k in txt for k in (
        "이벤트", "출석", "웹이벤트", "웹 이벤트", "보상", "증정", "공모전", "콜라보",
        "할인", "패스", "기행", "event", "web event", "giveaway", "campaign",
        "초대", "선물", "페스티벌", "설문", "특별 보급", "편지", "배틀 러시", "battle rush",
    )):
        return "event"

    if any(k in txt for k in ("버전 업데이트",)):
        return "maintenance"

    if any(k in txt for k in ("주간", "weekly", "숙제")):
        return "weekly"

    return None


def classify_item(title: str, body: str = "") -> CategoryType:
    """Classify a schedule/notice, prioritizing title keywords before body text."""
    title_match = _match_category_text(title.lower())
    if title_match is not None:
        return title_match

    body_match = _match_category_text(body[:600].lower())
    if body_match is not None:
        return body_match

    return "notice"


def extract_rewards_hint(title: str, body: str = "") -> str:
    """Extract currency/reward keywords from text so users immediately see what's at stake."""
    text = f"{title}\n{body[:1500]}"
    found: list[str] = []
    reward_patterns = [
        (r"원석", "원석"),
        (r"뒤얽힌\s*인연|만남의\s*인연", "기원 인연"),
        (r"폴리크롬", "폴리크롬"),
        (r"기밀\s*마스터\s*테이프|마스터\s*테이프|Bangboo\s*티켓", "변조 티켓"),
        (r"별의\s*소리", "별의 소리"),
        (r"금빛\s*파도의\s*무늬|울린\s*조수의\s*무늬", "튜닝 재화"),
        (r"오로베릴|오리지늄", "오로베릴/오리지늄"),
        (r"스텔라|다이아|성옥|보석|티켓|뽑기|소환권|쿠폰|리딤|이모티콘", None),
        (r"Polychrome|Primogem|Astrite|Oroberyl", None),
    ]
    for pat, label in reward_patterns:
        m = re.search(pat, text, re.I)
        if m:
            tok = label or m.group(0).strip()
            if tok not in found:
                found.append(tok)
    return ", ".join(found[:4])


def is_currency_relevant(title: str, category: CategoryType, body: str = "") -> bool:
    """Filter out pure legal/ban-list/cosmetic/bug-fix/promo noise so currency-focused items stay clear."""
    lower = title.lower()
    noise_keywords = (
        "비인가", "제재", "운영정책", "개인정보", "불법 프로그램", "사기 주의",
        "당첨자 발표", "이용약관", "punishment", "violation", "banned", "terms of service",
        "privacy policy",
        "생일 축하", "월페이퍼", "독점 기사", "개발자 통신", "개발자 노트",
        "코스튬", "구매 관련 문제", "최소 요구 시스템",
        "특가 패키지", "패키지 신규", "보상 규칙",
        "충전센터", "충전 센터", "토픽 토론", "토론방", "댓글 장식",
        "현장 만족도", "미리보기 토론", "크리에이터 이벤트",
        "발견한 문제", "확인 중 오류", "오류 안내", "무중단 패치", "알려진 문제",
        "게임 최적화", "known issues",
    )
    if any(k in lower for k in noise_keywords):
        return False
    return category in ("event", "pickup", "endgame", "weekly", "maintenance") or bool(
        extract_rewards_hint(title, body)
    )
