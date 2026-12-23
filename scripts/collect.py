"""CLI entrypoint to collect live + recurring game schedules into docs/data/schedules.json."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collector.date_parser import KST
from collector.games import get_all_collectors
from collector.intel import (
    GAME_REDEEM_URLS,
    get_curated_banners_and_predictions,
    get_livestream_schedules,
    get_redeem_codes,
)
from collector.models import GameMeta, ScheduleItem, build_output_payload
from collector.recurring import generate_recurring_items


def _merge_intel_items(all_items: list[ScheduleItem], intel_items: list[ScheduleItem]) -> list[ScheduleItem]:
    existing_keys = {
        (it.game_id, it.category, "".join(ch for ch in it.title.lower() if ch.isalnum())[:20])
        for it in all_items
    }
    merged = list(all_items)
    for it in intel_items:
        norm = "".join(ch for ch in it.title.lower() if ch.isalnum())[:20]
        if (it.game_id, it.category, norm) in existing_keys:
            continue
        existing_keys.add((it.game_id, it.category, norm))
        merged.append(it)
    return merged


_ENDGAME_CANONICAL_KEYWORDS = (
    "지맥 제압전",
    "나선 비경",
    "환상극",
    "역경의 탑",
    "바닷속 폐허",
    "시유 방어전",
    "강습전",
    "사고 실험",
    "궤도 너머",
    "변화의 고리",
    "프로토콜 공간",
)


def _merge_recurring_items(
    live_items: list[ScheduleItem],
    recurring_items: list[ScheduleItem],
) -> tuple[list[ScheduleItem], dict[str, int]]:
    """Skip recurring estimates when a live official dated item already covers the same endgame mode."""
    live_endgame_sigs: set[tuple[str, str]] = set()
    for it in live_items:
        if it.end_at and it.category in ("endgame", "event"):
            for kw in _ENDGAME_CANONICAL_KEYWORDS:
                if kw in it.title:
                    live_endgame_sigs.add((it.game_id, kw))

    kept: list[ScheduleItem] = []
    counts: dict[str, int] = {}
    for rec in recurring_items:
        matched_kw = next((kw for kw in _ENDGAME_CANONICAL_KEYWORDS if kw in rec.title), None)
        if matched_kw and (rec.game_id, matched_kw) in live_endgame_sigs:
            continue
        kept.append(rec)
        counts[rec.game_id] = counts.get(rec.game_id, 0) + 1
    return kept, counts


def run_collection(output_path: Path | None = None, write_file: bool = True) -> dict:
    now = datetime.now(KST)
    collectors = get_all_collectors()
    games: list[GameMeta] = []
    for c in collectors:
        c.meta.icon_url = f"assets/icons/{c.meta.id}.jpg"
        c.meta.redeem_url = GAME_REDEEM_URLS.get(c.meta.id, c.meta.official_url)
        games.append(c.meta)
    all_items: list[ScheduleItem] = []
    reports_by_id = {}

    # Run all 8 game collectors in parallel for fast serverless execution (~3-5s)
    with ThreadPoolExecutor(max_workers=len(collectors)) as pool:
        future_map = {pool.submit(c.collect, now): c for c in collectors}
        for fut in as_completed(future_map):
            c = future_map[fut]
            items, report = fut.result()
            all_items.extend(items)
            reports_by_id[c.meta.id] = report

    reports = [reports_by_id[c.meta.id] for c in collectors]

    recurring_items = generate_recurring_items(now=now)
    kept_recurring, recurring_count_by_game = _merge_recurring_items(all_items, recurring_items)
    all_items.extend(kept_recurring)

    # Merge curated reruns, pickup predictions, and livestream schedules
    all_items = _merge_intel_items(all_items, get_curated_banners_and_predictions(now))
    all_items = _merge_intel_items(all_items, get_livestream_schedules(now))
    redeem_codes = get_redeem_codes(all_items)

    for rep in reports:
        rec_cnt = recurring_count_by_game.get(rep.game_id, 0)
        rep.recurring_items = rec_cnt
        rep.total_items = rep.live_items + rec_cnt

    # Sort: items with known end_at soonest first, then undated/ongoing items
    def sort_key(item: ScheduleItem) -> tuple[int, str, str]:
        if item.end_at:
            return (0, item.end_at, item.game_id)
        return (1, item.start_at or "9999", item.game_id)

    all_items.sort(key=sort_key)
    payload = build_output_payload(
        games=games,
        items=all_items,
        reports=reports,
        generated_at=now,
        redeem_codes=redeem_codes,
    )

    if write_file:
        target = output_path or (ROOT / "docs" / "data" / "schedules.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def main() -> int:
    payload = run_collection()
    print(f"Generated {len(payload['items'])} schedule items across {len(payload['games'])} games.")
    for rep in payload["reports"]:
        tiers = ",".join(f"T{t}" for t in rep["used_tiers"]) or "none"
        print(
            f" - {rep['game_name']}: live={rep['live_items']}, recurring={rep['recurring_items']}, "
            f"tiers=[{tiers}]"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
