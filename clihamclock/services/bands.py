# CLIHamClock
# Copyright (c) 2026 Chris Pawelko (VE6TNO)
# GreyBeard Ham Radio
#
# Licensed under the CLIHamClock Personal Use License.
# See LICENSE.txt for details.
#
# Repository:
# https://github.com/greybeardhamradio/clihamclock

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from clihamclock.models import BandActivity, RadioSpot

BAND_ORDER = ["160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m", "6m"]
BAR_LEVELS = ["▁", "▂", "▃", "▄", "▅", "▆", "▇", "█"]


def summarize_band_activity(spots: list[RadioSpot]) -> BandActivity:
    band_counts = Counter(spot.band for spot in spots if spot.band != "--")
    mode_counts = Counter(spot.mode.upper() for spot in spots if spot.mode and spot.mode != "--")
    top_band = band_counts.most_common(1)[0][0] if band_counts else "--"
    most_common_mode = mode_counts.most_common(1)[0][0] if mode_counts else "--"
    counts = {band: band_counts.get(band, 0) for band in BAND_ORDER}
    return BandActivity(
        counts_by_band=counts,
        top_band=top_band,
        most_common_mode=most_common_mode,
        recent_regions="Observed spot data only",
        total_spots=len(spots),
        updated_at=datetime.now(timezone.utc),
    )


def _activity_style(count: int, max_count: int) -> str:
    if max_count <= 0 or count <= 0:
        return "dim"
    ratio = count / max_count
    if ratio >= 0.66:
        return "green"
    if ratio >= 0.33:
        return "yellow"
    return "red"


def render_band_bars(activity: BandActivity, unicode_bars: bool = True) -> str:
    max_count = max(activity.counts_by_band.values(), default=0)
    parts: list[str] = []
    for band in BAND_ORDER:
        count = activity.counts_by_band.get(band, 0)
        style = _activity_style(count, max_count)
        if unicode_bars:
            if max_count <= 0 or count <= 0:
                level = "·"
            else:
                idx = max(0, min(len(BAR_LEVELS) - 1, round((count / max_count) * (len(BAR_LEVELS) - 1))))
                level = BAR_LEVELS[idx]
            parts.append(f"[{style}]{band} {level}[/]")
        else:
            label = "--"
            if max_count > 0:
                ratio = count / max_count
                label = "HIGH" if ratio >= 0.66 else "MED" if ratio >= 0.33 else "LOW" if count else "--"
            parts.append(f"[{style}]{band} {label}[/]")
    return "  ".join(parts)
