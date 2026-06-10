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

from datetime import datetime, timezone
from typing import Any

import httpx

from clihamclock.models import RadioSpot

POTA_SPOTS_URL = "https://api.pota.app/spot/activator"


def _freq_to_mhz(value: Any) -> float | None:
    try:
        if value in (None, ""):
            return None
        freq = float(value)
        # POTA commonly returns MHz as strings like "14.244".
        if freq > 1000:
            freq = freq / 1000
        return freq
    except (TypeError, ValueError):
        return None


def _time(value: Any) -> str:
    if not value:
        return datetime.now(timezone.utc).strftime("%H%MZ")
    text = str(value)
    # Handles common ISO timestamp forms.
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).strftime("%H%MZ")
    except ValueError:
        return text[:5] + "Z" if len(text) >= 5 else text


async def fetch_pota_spots(limit: int = 8) -> list[RadioSpot]:
    async with httpx.AsyncClient(timeout=12.0) as client:
        response = await client.get(POTA_SPOTS_URL)
        response.raise_for_status()
        data = response.json()

    if not isinstance(data, list):
        return []

    spots: list[RadioSpot] = []
    for item in data[:limit]:
        if not isinstance(item, dict):
            continue
        spot = RadioSpot(
            time_utc=_time(item.get("spotTime") or item.get("lastSpotted") or item.get("date")),
            frequency_mhz=_freq_to_mhz(item.get("frequency")),
            call=str(item.get("activator") or item.get("activatorCallsign") or item.get("callsign") or "--"),
            mode=str(item.get("mode") or "--"),
            source="POTA",
            spotter=str(item.get("spotter") or item.get("spotterCallsign") or ""),
            reference=str(item.get("reference") or item.get("park") or item.get("parkReference") or ""),
            comment=str(item.get("comments") or item.get("comment") or ""),
        )
        spots.append(spot)
    return spots
