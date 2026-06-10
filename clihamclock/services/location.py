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

from dataclasses import dataclass

import httpx

from clihamclock.countries import country_name_from_code


@dataclass(slots=True)
class ResolvedLocation:
    city: str
    region: str
    country: str
    country_code: str
    latitude: float
    longitude: float
    timezone: str
    grid: str
    source: str


REGION_ALIASES: dict[str, dict[str, str]] = {
    "CA": {
        "AB": "Alberta", "BC": "British Columbia", "MB": "Manitoba", "NB": "New Brunswick",
        "NL": "Newfoundland and Labrador", "NS": "Nova Scotia", "NT": "Northwest Territories",
        "NU": "Nunavut", "ON": "Ontario", "PE": "Prince Edward Island", "QC": "Quebec",
        "SK": "Saskatchewan", "YT": "Yukon",
    },
    "US": {
        "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
        "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
        "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
        "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
        "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
        "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire",
        "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
        "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
        "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee",
        "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
        "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "DC": "District of Columbia",
    },
}


def _region_terms(region: str, country_code: str) -> set[str]:
    terms = {region.strip().lower()} if region.strip() else set()
    alias = REGION_ALIASES.get(country_code.upper(), {}).get(region.strip().upper())
    if alias:
        terms.add(alias.lower())
    # Also reverse-match full names to abbreviations where possible.
    for abbr, name in REGION_ALIASES.get(country_code.upper(), {}).items():
        if region.strip().lower() == name.lower():
            terms.add(abbr.lower())
            terms.add(name.lower())
    return {t for t in terms if t}


def _region_matches(result: dict, terms: set[str]) -> bool:
    if not terms:
        return True
    fields = [
        result.get("admin1"), result.get("admin2"), result.get("admin3"),
        result.get("admin1_code"), result.get("admin2_code"), result.get("admin3_code"),
    ]
    haystack = " ".join(str(f).lower() for f in fields if f)
    return any(term in haystack for term in terms)


def maidenhead_grid(latitude: float, longitude: float, precision: int = 3) -> str:
    """Return a Maidenhead grid square. precision=3 returns six characters."""
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("Latitude/longitude out of range")

    lon = longitude + 180.0
    lat = latitude + 90.0
    grid: list[str] = []

    grid.append(chr(ord("A") + int(lon // 20)))
    grid.append(chr(ord("A") + int(lat // 10)))
    lon %= 20
    lat %= 10

    grid.append(str(int(lon // 2)))
    grid.append(str(int(lat // 1)))
    lon %= 2
    lat %= 1

    if precision >= 3:
        grid.append(chr(ord("a") + int(lon / (2 / 24))))
        grid.append(chr(ord("a") + int(lat / (1 / 24))))

    return "".join(grid)


# Some city geocoders return a municipal point near/over a Maidenhead boundary.
# These canonical city-centre coordinates keep common QTH lookups stable.
CANONICAL_LOCATIONS: dict[tuple[str, str, str], tuple[str, str, str, float, float, str]] = {
    ("calgary", "alberta", "ca"): ("Calgary", "Alberta", "Canada", 51.0447, -114.0719, "America/Edmonton"),
    ("calgary", "ab", "ca"): ("Calgary", "Alberta", "Canada", 51.0447, -114.0719, "America/Edmonton"),
}


def _canonical_location(city: str, region: str, country_code: str) -> ResolvedLocation | None:
    key = (city.strip().lower(), region.strip().lower(), country_code.strip().lower())
    data = CANONICAL_LOCATIONS.get(key)
    if data is None:
        return None
    cname, cregion, ccountry, lat, lon, tz = data
    return ResolvedLocation(
        city=cname,
        region=cregion,
        country=ccountry,
        country_code=country_code.strip().upper(),
        latitude=lat,
        longitude=lon,
        timezone=tz,
        grid=maidenhead_grid(lat, lon),
        source="canonical city centre",
    )


async def lookup_location(city: str, region: str, country_code: str) -> ResolvedLocation:
    """Resolve city/region/ISO country into lat/lon/timezone/grid via Open-Meteo."""
    city = city.strip()
    region = region.strip()
    country_code = country_code.strip().upper()
    if not city:
        raise ValueError("City/town is required for manual lookup")
    if not country_code:
        raise ValueError("Country is required for manual lookup")

    canonical = _canonical_location(city, region, country_code)
    if canonical is not None:
        return canonical

    params = {"name": city, "count": 50, "language": "en", "format": "json"}
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get("https://geocoding-api.open-meteo.com/v1/search", params=params)
        response.raise_for_status()
        payload = response.json()

    results = payload.get("results") or []
    if not results:
        raise ValueError(f"No location matches found for {city}")

    country_matches = [r for r in results if (r.get("country_code") or "").upper() == country_code]
    candidates = country_matches or results

    terms = _region_terms(region, country_code)
    region_matches = [r for r in candidates if _region_matches(r, terms)] if terms else candidates
    if region_matches:
        candidates = region_matches

    city_lower = city.lower()
    exact_city = [r for r in candidates if (r.get("name") or "").lower() == city_lower]
    if exact_city:
        candidates = exact_city

    # Prefer the most populated exact/regional match. This prevents Calgary, AB from resolving
    # to a smaller same-named place elsewhere in Canada.
    best = sorted(candidates, key=lambda r: int(r.get("population") or 0), reverse=True)[0]
    lat = float(best["latitude"])
    lon = float(best["longitude"])
    resolved_region = best.get("admin1") or region
    resolved_country_code = (best.get("country_code") or country_code).upper()
    return ResolvedLocation(
        city=best.get("name") or city,
        region=resolved_region,
        country=best.get("country") or country_name_from_code(resolved_country_code),
        country_code=resolved_country_code,
        latitude=lat,
        longitude=lon,
        timezone=best.get("timezone") or "UTC",
        grid=maidenhead_grid(lat, lon),
        source="Open-Meteo geocoding",
    )


async def autodetect_location() -> ResolvedLocation:
    """Approximate current location from IP geolocation for portable/POTA use."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get("https://ipapi.co/json/")
        response.raise_for_status()
        payload = response.json()

    city = payload.get("city") or "Detected"
    region = payload.get("region") or payload.get("region_code") or ""
    country_code = (payload.get("country_code") or "").upper()

    # IP geolocation can be coarse enough to fall into an adjacent Maidenhead square,
    # especially near a boundary. If the IP service identifies a known city, use the
    # same canonical city-centre resolver as manual lookup. GPS support later should
    # bypass this and use the actual receiver coordinates.
    canonical = _canonical_location(city, region, country_code)
    if canonical is not None:
        canonical.source = "IP auto-detect city centre (approximate)"
        return canonical

    lat = float(payload.get("latitude"))
    lon = float(payload.get("longitude"))
    return ResolvedLocation(
        city=city,
        region=region,
        country=payload.get("country_name") or country_name_from_code(country_code),
        country_code=country_code,
        latitude=lat,
        longitude=lon,
        timezone=payload.get("timezone") or "UTC",
        grid=maidenhead_grid(lat, lon),
        source="IP auto-detect (approximate)",
    )
