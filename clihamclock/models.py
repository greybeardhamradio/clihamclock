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

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(slots=True)
class WeatherNow:
    temperature_c: float | None
    apparent_c: float | None
    humidity_percent: int | None
    wind_speed_kmh: float | None
    wind_direction_deg: int | None
    pressure_hpa: float | None
    weather_code: int | None
    updated_at: datetime
    source: str = "Open-Meteo"

    @property
    def temperature_f(self) -> float | None:
        if self.temperature_c is None:
            return None
        return self.temperature_c * 9 / 5 + 32

    @property
    def apparent_f(self) -> float | None:
        if self.apparent_c is None:
            return None
        return self.apparent_c * 9 / 5 + 32


@dataclass(slots=True)
class SpaceWeatherNow:
    kp: float | None = None
    kp_time: str | None = None
    solar_flux: float | None = None
    solar_flux_time: str | None = None
    xray_class: str | None = None
    xray_time: str | None = None
    updated_at: datetime | None = None
    source: str = "NOAA SWPC"
    error: str | None = None


@dataclass(slots=True)
class RadioSpot:
    time_utc: str
    frequency_mhz: float | None
    call: str
    mode: str
    source: str
    spotter: str = ""
    reference: str = ""
    comment: str = ""

    @property
    def band(self) -> str:
        return frequency_to_band(self.frequency_mhz)


def frequency_to_band(freq_mhz: float | None) -> str:
    if freq_mhz is None:
        return "--"
    bands = [
        (1.8, 2.0, "160m"),
        (3.5, 4.0, "80m"),
        (5.0, 5.5, "60m"),
        (7.0, 7.3, "40m"),
        (10.1, 10.15, "30m"),
        (14.0, 14.35, "20m"),
        (18.068, 18.168, "17m"),
        (21.0, 21.45, "15m"),
        (24.89, 24.99, "12m"),
        (28.0, 29.7, "10m"),
        (50.0, 54.0, "6m"),
    ]
    for low, high, band in bands:
        if low <= freq_mhz <= high:
            return band
    return "--"


@dataclass(slots=True)
class BandActivity:
    counts_by_band: dict[str, int] = field(default_factory=dict)
    top_band: str = "--"
    most_common_mode: str = "--"
    recent_regions: str = "--"
    total_spots: int = 0
    updated_at: datetime | None = None
    source: str = "Observed spots"
