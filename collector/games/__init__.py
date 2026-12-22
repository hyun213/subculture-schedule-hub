"""Registry of all configured game collectors."""

from __future__ import annotations

from .ananta import AnantaCollector
from .azur_promilia import AzurPromiliaCollector
from .base import BaseGameCollector
from .endfield import EndfieldCollector
from .hoyo import build_genshin_collector, build_zzz_collector
from .nte import NTECollector
from .silver_palace import SilverPalaceCollector
from .wuthering_waves import WutheringWavesCollector


def get_all_collectors() -> list[BaseGameCollector]:
    return [
        SilverPalaceCollector(),
        build_genshin_collector(),
        WutheringWavesCollector(),
        build_zzz_collector(),
        NTECollector(),
        AzurPromiliaCollector(),
        EndfieldCollector(),
        AnantaCollector(),
    ]
