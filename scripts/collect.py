"""CLI entrypoint to collect live + recurring game schedules into docs/data/schedules.json."""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collector.date_parser import KST
from collector.games import get_all_collectors
from collector.models import GameMeta, ScheduleItem, build_output_payload
from collector.recurring import generate_recurring_items


def run_collection(output_path: Path | None = None) -> dict:
    now = datetime.now(KST)
    collectors = get_all_collectors()
    games: list[GameMeta] = []
    for c in collectors:
        c.meta.icon_url = f"assets/icons/{c.meta.id}.jpg"
        games.append(c.meta)
    all_items: list[ScheduleItem] = []
    reports = []

    for collector in collectors:
        items, report = collector.collect(now=now)
        all_items.extend(items)
        reports.append(report)

    recurring_items = generate_recurring_items(now=now)
    recurring_count_by_game: dict[str, int] = {}
    for item in recurring_items:
        recurring_count_by_game[item.game_id] = recurring_count_by_game.get(item.game_id, 0) + 1
    all_items.extend(recurring_items)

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
    payload = build_output_payload(games=games, items=all_items, reports=reports, generated_at=now)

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
