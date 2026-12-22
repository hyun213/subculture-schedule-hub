"""Data models and JSON serialization for the subculture schedule hub."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Literal

CategoryType = Literal["event", "pickup", "endgame", "weekly", "maintenance", "livestream", "notice"]
TierLevel = Literal[1, 2, 3, 4, 0]  # 0 = deterministic recurring / curated intel


@dataclass
class GameMeta:
    id: str
    name_ko: str
    name_en: str
    server: str
    accent_color: str
    status: Literal["live", "upcoming"]
    official_url: str
    currency_name: str
    reset_hour_kst: int = 4
    icon_url: str = ""
    redeem_url: str = ""


@dataclass
class ScheduleItem:
    id: str
    game_id: str
    title: str
    category: CategoryType
    start_at: str | None  # ISO-8601 with +09:00 offset (KST)
    end_at: str | None    # ISO-8601 with +09:00 offset (KST)
    source_tier: TierLevel
    source_lang: str      # ko, en, ja, zh, recurring
    source_name: str
    source_url: str
    subtitle: str = ""
    rewards_hint: str = ""
    summary: str = ""
    is_recurring: bool = False
    is_estimated_end: bool = False
    is_rerun: bool = False
    is_prediction: bool = False
    prediction_note: str = ""
    confidence: Literal["high", "medium", "low"] = "high"
    banner_url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RedeemCodeItem:
    id: str
    game_id: str
    code: str
    rewards: str
    status: Literal["active", "expired"]
    expires_at: str | None = None
    source_label: str = ""
    redeem_url: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TierAttempt:
    tier: int
    label: str
    status: Literal["success", "partial", "empty", "failed", "skipped"]
    items_found: int = 0
    detail: str = ""


@dataclass
class GameCollectionReport:
    game_id: str
    game_name: str
    used_tiers: list[int] = field(default_factory=list)
    attempts: list[TierAttempt] = field(default_factory=list)
    total_items: int = 0
    live_items: int = 0
    recurring_items: int = 0
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "game_id": self.game_id,
            "game_name": self.game_name,
            "used_tiers": self.used_tiers,
            "attempts": [asdict(a) for a in self.attempts],
            "total_items": self.total_items,
            "live_items": self.live_items,
            "recurring_items": self.recurring_items,
            "error": self.error,
        }


def build_output_payload(
    games: list[GameMeta],
    items: list[ScheduleItem],
    reports: list[GameCollectionReport],
    generated_at: datetime,
    redeem_codes: list[RedeemCodeItem] | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": "1.1",
        "generated_at": generated_at.isoformat(),
        "timezone": "Asia/Seoul (UTC+9)",
        "games": [asdict(g) for g in games],
        "items": [item.to_dict() for item in items],
        "redeem_codes": [c.to_dict() for c in (redeem_codes or [])],
        "reports": [r.to_dict() for r in reports],
    }
