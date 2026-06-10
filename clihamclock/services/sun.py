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

from datetime import date
from zoneinfo import ZoneInfo

from astral import LocationInfo
from astral.sun import sun


def sunrise_sunset(city: str, region: str, latitude: float, longitude: float, timezone: str) -> tuple[str, str]:
    location = LocationInfo(city, region, timezone, latitude, longitude)
    values = sun(location.observer, date=date.today(), tzinfo=ZoneInfo(timezone))
    return values["sunrise"].strftime("%H:%M"), values["sunset"].strftime("%H:%M")
