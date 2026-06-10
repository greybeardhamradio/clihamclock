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

from clihamclock.models import SpaceWeatherNow

KP_URL = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json"
F107_URL = "https://services.swpc.noaa.gov/products/summary/10cm-flux.json"
XRAY_URL = "https://services.swpc.noaa.gov/json/goes/primary/xrays-1-day.json"


def _as_float(value: Any) -> float | None:
    try:
        if value in (None, "", "null"):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _candidate_keys(key_name: str) -> tuple[str, ...]:
    """Common key names used by NOAA/SWPC JSON products.

    SWPC product schemas are not perfectly consistent.  For example, the
    planetary K-index product may expose the value as "Kp" in the table
    header rather than "planetary_k_index".
    """
    return (
        key_name,
        "Kp",
        "kp",
        "kp_index",
        "planetary_k_index",
        "estimated_kp",
        "observed_flux",
        "Flux",
        "flux",
    )


def _latest_from_table(data: Any, key_name: str) -> tuple[str | None, float | None]:
    """Handle old SWPC table JSON and newer object/list JSON variants."""
    if isinstance(data, list) and data:
        # Old format: first row is headers, later rows are values.
        if isinstance(data[0], list):
            headers = data[0]
            rows = data[1:]
            if not rows:
                return None, None
            try:
                time_idx = headers.index("time_tag")
            except ValueError:
                time_idx = 0
            value_idx = None
            for candidate in _candidate_keys(key_name):
                if candidate in headers:
                    value_idx = headers.index(candidate)
                    break
            if value_idx is None:
                value_idx = min(1, len(rows[-1]) - 1)

            # Walk backward so the display uses the newest row that actually
            # contains a numeric value.  NOAA feeds can occasionally include a
            # newest row with a blank/null value while the product updates.
            for latest in reversed(rows):
                value = _as_float(latest[value_idx])
                if value is not None:
                    return str(latest[time_idx]), value
            return None, None

        # Newer format: list of dicts.
        if isinstance(data[-1], dict):
            latest = data[-1]
            time_value = latest.get("time_tag") or latest.get("time") or latest.get("date")
            value = None
            for candidate in _candidate_keys(key_name):
                if candidate in latest:
                    value = latest[candidate]
                    break
            return str(time_value) if time_value else None, _as_float(value)

    if isinstance(data, dict):
        time_value = data.get("time_tag") or data.get("time") or data.get("date")
        value = None
        for candidate in _candidate_keys(key_name):
            if candidate in data:
                value = data[candidate]
                break
        return str(time_value) if time_value else None, _as_float(value)

    return None, None


def _xray_class(flux_w_m2: float | None) -> str | None:
    if flux_w_m2 is None or flux_w_m2 <= 0:
        return None
    classes = [("X", 1e-4), ("M", 1e-5), ("C", 1e-6), ("B", 1e-7), ("A", 1e-8)]
    for label, base in classes:
        if flux_w_m2 >= base:
            return f"{label}{flux_w_m2 / base:.1f}"
    return f"A{flux_w_m2 / 1e-8:.1f}"


async def fetch_space_weather() -> SpaceWeatherNow:
    now = datetime.now(timezone.utc)
    result = SpaceWeatherNow(updated_at=now)
    async with httpx.AsyncClient(timeout=12.0) as client:
        # Each source is independent so a partial NOAA response still displays.
        try:
            kp_resp = await client.get(KP_URL)
            kp_resp.raise_for_status()
            result.kp_time, result.kp = _latest_from_table(kp_resp.json(), "Kp")
        except Exception as exc:  # noqa: BLE001
            result.error = f"Kp: {exc}"

        try:
            f_resp = await client.get(F107_URL)
            f_resp.raise_for_status()
            f_data = f_resp.json()
            if isinstance(f_data, dict):
                result.solar_flux_time = str(f_data.get("Date") or f_data.get("time_tag") or "") or None
                result.solar_flux = _as_float(f_data.get("Flux") or f_data.get("observed_flux") or f_data.get("flux"))
            else:
                result.solar_flux_time, result.solar_flux = _latest_from_table(f_data, "observed_flux")
        except Exception as exc:  # noqa: BLE001
            result.error = (result.error + " | " if result.error else "") + f"SFI: {exc}"

        try:
            x_resp = await client.get(XRAY_URL)
            x_resp.raise_for_status()
            x_data = x_resp.json()
            # Prefer the long wavelength channel used for flare class.
            samples = [row for row in x_data if isinstance(row, dict) and row.get("energy") == "0.1-0.8nm"]
            if not samples and isinstance(x_data, list):
                samples = [row for row in x_data if isinstance(row, dict)]
            if samples:
                latest = samples[-1]
                flux = _as_float(latest.get("flux"))
                result.xray_time = str(latest.get("time_tag") or "") or None
                result.xray_class = _xray_class(flux)
        except Exception as exc:  # noqa: BLE001
            result.error = (result.error + " | " if result.error else "") + f"Xray: {exc}"

    return result
