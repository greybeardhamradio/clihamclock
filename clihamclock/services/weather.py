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

from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from clihamclock.models import WeatherNow


OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

WEATHER_CODES = {
    0: "Clear",
    1: "Mainly Clear",
    2: "Partly Cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Rime Fog",
    51: "Light Drizzle",
    53: "Drizzle",
    55: "Heavy Drizzle",
    61: "Light Rain",
    63: "Rain",
    65: "Heavy Rain",
    71: "Light Snow",
    73: "Snow",
    75: "Heavy Snow",
    80: "Light Showers",
    81: "Showers",
    82: "Heavy Showers",
    95: "Thunderstorm",
    96: "Thunderstorm/Hail",
    99: "Severe Thunderstorm/Hail",
}


def c_to_f(value_c: float | None) -> float | None:
    if value_c is None:
        return None
    return value_c * 9 / 5 + 32


def weather_code_text(code: int | None) -> str:
    if code is None:
        return "Unknown"
    return WEATHER_CODES.get(code, f"Code {code}")


def wind_compass(degrees: int | None) -> str:
    if degrees is None:
        return "--"
    directions = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
    return directions[round(degrees / 22.5) % 16]


async def fetch_weather(latitude: float, longitude: float, timezone: str) -> WeatherNow:
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": ",".join([
            "temperature_2m",
            "relative_humidity_2m",
            "apparent_temperature",
            "weather_code",
            "surface_pressure",
            "wind_speed_10m",
            "wind_direction_10m",
        ]),
        "wind_speed_unit": "kmh",
        "timezone": timezone,
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(OPEN_METEO_URL, params=params)
        response.raise_for_status()
        data = response.json()

    current = data.get("current", {})
    tz = ZoneInfo(timezone)
    updated_at = datetime.now(tz)

    return WeatherNow(
        temperature_c=current.get("temperature_2m"),
        apparent_c=current.get("apparent_temperature"),
        humidity_percent=current.get("relative_humidity_2m"),
        wind_speed_kmh=current.get("wind_speed_10m"),
        wind_direction_deg=current.get("wind_direction_10m"),
        pressure_hpa=current.get("surface_pressure"),
        weather_code=current.get("weather_code"),
        updated_at=updated_at,
    )
