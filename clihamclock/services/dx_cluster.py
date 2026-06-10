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

import asyncio
from datetime import datetime, timezone
import re

from clihamclock.models import RadioSpot

DX_RE = re.compile(r"DX de\s+(?P<spotter>\S+):\s+(?P<freq>\d+(?:\.\d+)?)\s+(?P<call>\S+)\s+(?P<rest>.*)", re.I)


def _freq_to_mhz(freq_text: str) -> float | None:
    try:
        value = float(freq_text)
    except ValueError:
        return None
    # DX clusters normally use kHz, for example 14074.0.
    if value > 1000:
        return value / 1000
    return value


def _guess_mode(freq_mhz: float | None, comment: str) -> str:
    text = comment.upper()
    for mode in ("FT8", "FT4", "CW", "SSB", "RTTY", "PSK", "SSTV", "AM", "FM"):
        if mode in text:
            return mode
    if freq_mhz is None:
        return "--"
    frac_khz = (freq_mhz * 1000) % 1000
    if abs(frac_khz - 74) < 2:
        return "FT8"
    if abs(frac_khz - 80) < 3:
        return "FT4"
    return "--"


def _parse_dx_line(line: str) -> RadioSpot | None:
    match = DX_RE.search(line)
    if not match:
        return None
    rest = match.group("rest").strip()
    # Many clusters append time at end like 1742Z.
    time_match = re.search(r"(\d{4}Z)", rest)
    time_utc = time_match.group(1) if time_match else datetime.now(timezone.utc).strftime("%H%MZ")
    freq = _freq_to_mhz(match.group("freq"))
    return RadioSpot(
        time_utc=time_utc,
        frequency_mhz=freq,
        call=match.group("call"),
        mode=_guess_mode(freq, rest),
        source="DX Cluster",
        spotter=match.group("spotter").rstrip(":"),
        comment=rest[:80],
    )


async def fetch_dx_spots(host: str, port: int, callsign: str, limit: int = 8) -> list[RadioSpot]:
    """Connect briefly to a public telnet DX cluster and collect fresh-looking lines.

    This is intentionally conservative: if the cluster does not respond quickly,
    it returns an empty list rather than blocking the TUI.
    """
    spots: list[RadioSpot] = []
    reader: asyncio.StreamReader | None = None
    writer: asyncio.StreamWriter | None = None
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=8)
        await asyncio.sleep(0.5)
        writer.write((callsign + "\n").encode())
        await writer.drain()
        end_time = asyncio.get_running_loop().time() + 8
        while len(spots) < limit and asyncio.get_running_loop().time() < end_time:
            try:
                raw = await asyncio.wait_for(reader.readline(), timeout=2)
            except asyncio.TimeoutError:
                break
            if not raw:
                break
            line = raw.decode(errors="ignore").strip()
            spot = _parse_dx_line(line)
            if spot:
                spots.append(spot)
        return spots
    finally:
        if writer is not None:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:  # noqa: BLE001
                pass
