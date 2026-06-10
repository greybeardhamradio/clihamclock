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

from dataclasses import dataclass, asdict, fields
from pathlib import Path
try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

import tomli_w
from platformdirs import user_config_dir


APP_NAME = "clihamclock"


@dataclass(slots=True)
class StationConfig:
    callsign: str = ""
    grid: str = "DO21xb"
    city: str = "Calgary"
    region: str = "AB"
    country: str = "Canada"
    country_code: str = "CA"
    latitude: float = 51.0447
    longitude: float = -114.0719
    timezone: str = "America/Edmonton"
    auto_detect_location: bool = False


@dataclass(slots=True)
class WeatherConfig:
    refresh_minutes: int = 10
    show_celsius: bool = True
    show_fahrenheit: bool = True


@dataclass(slots=True)
class DataSourceConfig:
    space_weather_refresh_minutes: int = 10
    pota_refresh_minutes: int = 5
    dx_refresh_minutes: int = 5
    dx_cluster_host: str = "dx.middlebrook.ca"
    dx_cluster_port: int = 8000
    dx_cluster_enabled: bool = True
    pota_enabled: bool = True
    band_activity_enabled: bool = True


@dataclass(slots=True)
class DisplayConfig:
    unicode_bars: bool = True
    compact_mode: bool = False


@dataclass(slots=True)
class AppConfig:
    station: StationConfig
    weather: WeatherConfig
    datasources: DataSourceConfig
    display: DisplayConfig


def default_config() -> AppConfig:
    return AppConfig(
        station=StationConfig(),
        weather=WeatherConfig(),
        datasources=DataSourceConfig(),
        display=DisplayConfig(),
    )


def config_path() -> Path:
    path = Path(user_config_dir(APP_NAME)) / "config.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def save_config(config: AppConfig) -> None:
    data = {
        "station": asdict(config.station),
        "weather": asdict(config.weather),
        "datasources": asdict(config.datasources),
        "display": asdict(config.display),
    }
    config_path().write_text(tomli_w.dumps(data), encoding="utf-8")


def _merge_dataclass(cls, default_obj, raw_section: dict):
    allowed = {field.name for field in fields(cls)}
    merged = {**asdict(default_obj), **{k: v for k, v in raw_section.items() if k in allowed}}
    return cls(**merged)


def load_config() -> AppConfig:
    path = config_path()
    if not path.exists():
        config = default_config()
        save_config(config)
        return config

    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    default = default_config()

    station = _merge_dataclass(StationConfig, default.station, raw.get("station", {}))
    weather = _merge_dataclass(WeatherConfig, default.weather, raw.get("weather", {}))
    datasources = _merge_dataclass(DataSourceConfig, default.datasources, raw.get("datasources", {}))
    display = _merge_dataclass(DisplayConfig, default.display, raw.get("display", {}))

    return AppConfig(station=station, weather=weather, datasources=datasources, display=display)
