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
from zoneinfo import ZoneInfo

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical
from textual.reactive import reactive
from textual.widgets import Button, Checkbox, Header, Input, Select, Static

from clihamclock.config import AppConfig, config_path, load_config, save_config
from clihamclock.countries import COUNTRIES, country_name_from_code
from clihamclock.models import RadioSpot
from clihamclock.services.bands import render_band_bars, summarize_band_activity
from clihamclock.services.dx_cluster import fetch_dx_spots
from clihamclock.services.pota import fetch_pota_spots
from clihamclock.services.space_weather import fetch_space_weather
from clihamclock.services.location import autodetect_location, lookup_location, maidenhead_grid
from clihamclock.services.sun import sunrise_sunset
from clihamclock.services.weather import fetch_weather, weather_code_text, wind_compass


class InfoPanel(Static):
    """Simple bordered panel used by the dashboard."""


class CLIHamClockApp(App):
    TITLE = "CLIHamClock"
    CSS = """
    Screen {
        background: $surface;
    }

    #time {
        height: 4;
        border: round $primary;
        border-title-color: $accent;
        border-title-style: bold;
        padding: 0 1;
        margin: 0 0 1 0;
    }

    #upper {
        height: 9;
    }

    InfoPanel {
        border: round $primary;
        border-title-color: $accent;
        border-title-style: bold;
        padding: 0 1;
        margin: 0 1 0 0;
        height: 100%;
    }

    #weather, #space, #station {
        width: 1fr;
    }

    #bands {
        height: 7;
        border: round $accent;
        padding: 0 1;
        margin: 1 0 0 0;
    }

    #dx, #alerts {
        border: round $secondary;
        padding: 0 1;
        margin: 1 0 0 0;
    }

    #dx {
        height: 8;
    }

    #alerts {
        height: 6;
    }

    #settings {
        border: round $primary;
        padding: 1 2;
        overflow-y: auto;
        height: 1fr;
    }

    #app_footer {
        height: 1;
        padding: 0 1;
        background: $surface;
    }

    .footer-action {
        width: auto;
        height: 1;
        margin: 0 2 0 0;
        color: $accent;
        text-style: bold;
    }

    .footer-action:hover {
        color: $warning;
    }

    .settings-title {
        text-style: bold;
        color: $accent;
        margin: 1 0 0 0;
    }

    Input {
        margin: 0 0 1 0;
    }

    Checkbox {
        margin: 0 0 1 0;
    }

    """

    BINDINGS = [
        ("ctrl+q", "quit", "Quit"),
        ("q", "quit", "Quit"),
        ("r", "refresh", "Refresh"),
        ("s", "settings", "Settings"),
        ("h", "help", "Help"),
        ("a", "about", "About"),
        ("l", "license", "License"),
        Binding("ctrl+s", "save_settings", "Save Settings", show=False),
        Binding("escape", "dashboard", "Dashboard", show=False),
    ]

    config: AppConfig
    last_manual_lookup = None
    weather_text: reactive[str] = reactive("Loading real weather data...")
    space_text: reactive[str] = reactive("Loading NOAA/SWPC data...")
    station_text: reactive[str] = reactive("Loading...")
    bands_text: reactive[str] = reactive("Loading observed spot data...")
    dx_text: reactive[str] = reactive("Loading real DX cluster data...")
    alerts_text: reactive[str] = reactive("Loading real POTA data...")
    clock_text: reactive[str] = reactive("")

    pota_spots: list[RadioSpot]
    dx_spots: list[RadioSpot]
    service_status: dict[str, str]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield InfoPanel(id="time")
        yield Container(id="dashboard")
        yield Horizontal(id="app_footer")

    async def on_mount(self) -> None:
        self.config = load_config()
        self.pota_spots = []
        self.dx_spots = []
        self.service_status = {"WX": "LOAD", "NOAA": "LOAD", "DX": "LOAD", "POTA": "LOAD"}
        await self.action_dashboard()
        self.set_interval(1.0, self.update_clock)
        self.set_interval(self.config.weather.refresh_minutes * 60, self.refresh_weather)
        self.set_interval(self.config.datasources.space_weather_refresh_minutes * 60, self.refresh_space_weather)
        self.set_interval(self.config.datasources.pota_refresh_minutes * 60, self.refresh_pota)
        self.set_interval(self.config.datasources.dx_refresh_minutes * 60, self.refresh_dx)
        self.set_dashboard_titles()
        self.update_static_panels()
        self.update_clock()
        await self.refresh_all()

    def update_clock(self) -> None:
        station = self.config.station
        local_now = datetime.now(ZoneInfo(station.timezone))
        utc_now = datetime.now(timezone.utc)
        status = " | ".join(f"{key} {value}" for key, value in self.service_status.items())
        self.clock_text = (
            f"Local: [bold]{local_now:%H:%M:%S} {local_now:%Z}[/bold]    "
            f"UTC: [bold]{utc_now:%H:%M:%SZ}[/bold]    "
            f"Online: {'✓' if any(v == 'OK' for v in self.service_status.values()) else '…'}\n"
            f"Date: {local_now:%a %Y-%m-%d}    TZ: {station.timezone}    {status}"
        )
        try:
            self.query_one("#time", InfoPanel).update(self.clock_text)
        except Exception:  # noqa: BLE001
            pass

    def update_static_panels(self) -> None:
        station = self.config.station
        try:
            sunrise, sunset = sunrise_sunset(
                station.city,
                station.region,
                station.latitude,
                station.longitude,
                station.timezone,
            )
        except Exception as exc:  # noqa: BLE001
            sunrise, sunset = "--", "--"
            self.notify(f"Sun calculation error: {exc}", severity="warning")

        self.station_text = (
            f"Callsign: {station.callsign}\n"
            f"Grid: {station.grid}\n"
            f"QTH: {station.city}, {station.region}\n"
            f"Sunrise: {sunrise}\n"
            f"Sunset: {sunset}\n"
            f"Location: {'Auto/Approx' if station.auto_detect_location else 'Manual QTH'}"
        )
        self.safe_update("#station", self.station_text)

    async def refresh_all(self) -> None:
        await asyncio.gather(
            self.refresh_weather(),
            self.refresh_space_weather(),
            self.refresh_pota(),
            self.refresh_dx(),
            return_exceptions=True,
        )
        self.refresh_band_activity()

    async def refresh_weather(self) -> None:
        station = self.config.station
        try:
            wx = await fetch_weather(station.latitude, station.longitude, station.timezone)
            temp_f = wx.temperature_f
            feels_f = wx.apparent_f
            temp_line = "Temp: "
            temp_line += f"{wx.temperature_c:.1f}°C" if wx.temperature_c is not None else "--°C"
            if temp_f is not None:
                temp_line += f" / {temp_f:.1f}°F"

            feels_line = "Feels: "
            feels_line += f"{wx.apparent_c:.1f}°C" if wx.apparent_c is not None else "--°C"
            if feels_f is not None:
                feels_line += f" / {feels_f:.1f}°F"

            self.weather_text = (
                f"{station.city}, {station.region}\n"
                f"{temp_line}\n"
                f"Condition: {weather_code_text(wx.weather_code)}\n"
                f"{feels_line}\n"
                f"Wind: {wind_compass(wx.wind_direction_deg)} {wx.wind_speed_kmh or 0:.0f} km/h\n"
                f"Humidity: {wx.humidity_percent if wx.humidity_percent is not None else '--'}%\n"
                f"Pressure: {wx.pressure_hpa or 0:.1f} hPa\n"
                f"Updated: {wx.updated_at:%H:%M} | {wx.source}"
            )
            self.service_status["WX"] = "OK"
        except Exception as exc:  # noqa: BLE001 - UI should not crash on network failure.
            self.service_status["WX"] = "ERR"
            self.weather_text = (
                "Offline/Error\n"
                "Could not load Open-Meteo data.\n"
                f"Error: {str(exc)[:70]}"
            )
        self.safe_update("#weather", self.weather_text)
        self.update_clock()

    async def refresh_space_weather(self) -> None:
        try:
            sw = await fetch_space_weather()
            sfi = f"{sw.solar_flux:.0f}" if sw.solar_flux is not None else "--"
            kp = f"{sw.kp:.1f}" if sw.kp is not None else "--"
            xray = sw.xray_class or "--"
            updated = sw.updated_at.strftime("%H:%MZ") if sw.updated_at else "--"
            note = ""
            if sw.error:
                note = f"\nPartial: {sw.error[:55]}"
            self.space_text = (
                f"SFI: {sfi}\n"
                f"Kp: {kp}\n"
                f"X-Ray: {xray}\n"
                "Source: NOAA SWPC\n"
                f"Updated: {updated}"
                f"{note}"
            )
            self.service_status["NOAA"] = "OK"
        except Exception as exc:  # noqa: BLE001
            self.service_status["NOAA"] = "ERR"
            self.space_text = "Offline/Error\nCould not load NOAA/SWPC data.\n" f"Error: {str(exc)[:70]}"
        self.safe_update("#space", self.space_text)
        self.update_clock()

    async def refresh_pota(self) -> None:
        if not getattr(self.config.datasources, "pota_enabled", True) and not getattr(self.config.datasources, "band_activity_enabled", True):
            self.service_status["POTA"] = "OFF"
            self.pota_spots = []
            self.alerts_text = ""
            self.safe_update("#alerts", self.alerts_text)
            self.update_clock()
            self.refresh_band_activity()
            return
        try:
            self.pota_spots = await fetch_pota_spots(limit=5)
            if not self.pota_spots:
                self.alerts_text = "No current POTA spots returned.\nSource: POTA"
            else:
                lines = []
                for spot in self.pota_spots[:4]:
                    freq = f"{spot.frequency_mhz:.3f}" if spot.frequency_mhz else "--"
                    ref = f" {spot.reference}" if spot.reference else ""
                    lines.append(f"{spot.time_utc} {freq} {spot.call} {spot.mode}{ref}")
                lines.append("Source: POTA active spots")
                self.alerts_text = "\n".join(lines)
            self.service_status["POTA"] = "OK"
        except Exception as exc:  # noqa: BLE001
            self.service_status["POTA"] = "ERR"
            self.pota_spots = []
            self.alerts_text = "Offline/Error\nCould not load POTA spots.\n" f"Error: {str(exc)[:70]}"
        self.safe_update("#alerts", self.alerts_text)
        self.update_clock()
        self.refresh_band_activity()

    async def refresh_dx(self) -> None:
        ds = self.config.datasources
        station = self.config.station
        if not ds.dx_cluster_enabled and not getattr(ds, "band_activity_enabled", True):
            self.service_status["DX"] = "OFF"
            self.dx_spots = []
            self.dx_text = ""
            self.safe_update("#dx", self.dx_text)
            self.update_clock()
            self.refresh_band_activity()
            return
        try:
            self.dx_spots = await fetch_dx_spots(ds.dx_cluster_host, ds.dx_cluster_port, station.callsign, limit=50)
            if not self.dx_spots:
                self.dx_text = "DX Cluster: No spots received"
            else:
                lines = []
                for spot in self.dx_spots[:5]:
                    freq = f"{spot.frequency_mhz:.3f}" if spot.frequency_mhz else "--"
                    lines.append(f"{spot.time_utc} {freq} {spot.call:<8} {spot.mode:<4} {spot.spotter} {spot.comment[:24]}")
                lines.append(f"Source: {ds.dx_cluster_host}:{ds.dx_cluster_port}")
                self.dx_text = "\n".join(lines)
            self.service_status["DX"] = "OK"
        except Exception as exc:  # noqa: BLE001
            self.service_status["DX"] = "ERR"
            self.dx_spots = []
            self.dx_text = "Offline/Error\nCould not load DX cluster spots.\n" f"Error: {str(exc)[:70]}"
        self.safe_update("#dx", self.dx_text)
        self.update_clock()
        self.refresh_band_activity()

    def _band_sources_enabled(self) -> list[str]:
        if not getattr(self.config.datasources, "band_activity_enabled", True):
            return []
        return ["DX Cluster", "POTA"]

    def _show_band_panel(self) -> bool:
        return bool(getattr(self.config.datasources, "band_activity_enabled", True))

    def refresh_band_activity(self) -> None:
        if not self._show_band_panel():
            self.bands_text = ""
            self.safe_update("#bands", self.bands_text)
            return

        spots: list[RadioSpot] = []
        spots.extend(self.dx_spots)
        spots.extend(self.pota_spots)

        activity = summarize_band_activity(spots)
        sources = " + ".join(self._band_sources_enabled())
        updated = activity.updated_at.strftime("%H:%MZ") if activity.updated_at else "--"

        if activity.total_spots <= 0:
            self.bands_text = (
                "No observed spots in the current refresh window.\n\n"
                f"Source: {sources}\n"
                "No GOOD/POOR claims; observed activity only.\n"
                f"Updated: {updated}"
            )
        else:
            bars = render_band_bars(activity, self.config.display.unicode_bars)
            self.bands_text = (
                f"{bars}\n\n"
                f"Highest observed: {activity.top_band} | Mode: {activity.most_common_mode}\n"
                f"Observed spots used: {activity.total_spots}\n"
                f"Source: {sources} spots\n"
                "No GOOD/POOR claims; observed activity only.\n"
                f"Updated: {updated}"
            )
        self.safe_update("#bands", self.bands_text)

    def set_dashboard_titles(self) -> None:
        titles = {
            "#time": "TIME",
            "#weather": "WEATHER",
            "#space": "SPACE WEATHER",
            "#station": "STATION",
            "#bands": "BAND ACTIVITY",
            "#dx": "DX CLUSTER",
            "#alerts": "POTA / SOTA / ALERTS",
        }
        for selector, title in titles.items():
            try:
                self.query_one(selector, InfoPanel).border_title = title
            except Exception:  # noqa: BLE001
                pass

    async def _set_dashboard_footer(self) -> None:
        footer = self.query_one("#app_footer", Horizontal)
        await footer.remove_children()
        await footer.mount(
            Static("^Q Quit", id="footer_quit", classes="footer-action"),
            Static("R Refresh", id="footer_refresh", classes="footer-action"),
            Static("S Settings", id="footer_settings", classes="footer-action"),
            Static("H Help", id="footer_help", classes="footer-action"),
            Static("A About", id="footer_about", classes="footer-action"),
            Static("L License", id="footer_license", classes="footer-action"),
        )

    async def _set_settings_footer(self) -> None:
        footer = self.query_one("#app_footer", Horizontal)
        await footer.remove_children()
        await footer.mount(
            Static("^Q Quit", id="footer_quit", classes="footer-action"),
            Static("^S Save Settings", id="footer_save_settings", classes="footer-action"),
            Static("Esc Dashboard", id="footer_dashboard", classes="footer-action"),
        )

    async def _set_context_footer(self, include_help: bool = True, include_about: bool = True, include_license: bool = True) -> None:
        footer = self.query_one("#app_footer", Horizontal)
        await footer.remove_children()
        widgets = [
            Static("^Q Quit", id="footer_quit", classes="footer-action"),
            Static("Esc Dashboard", id="footer_dashboard", classes="footer-action"),
        ]
        if include_help:
            widgets.append(Static("H Help", id="footer_help", classes="footer-action"))
        if include_about:
            widgets.append(Static("A About", id="footer_about", classes="footer-action"))
        if include_license:
            widgets.append(Static("L License", id="footer_license", classes="footer-action"))
        await footer.mount(*widgets)

    def safe_update(self, selector: str, text: str) -> None:
        try:
            self.query_one(selector, InfoPanel).update(text)
        except Exception:  # noqa: BLE001
            # Settings page may have replaced the dashboard panels.
            pass

    async def action_refresh(self) -> None:
        await self.refresh_all()
        self.update_static_panels()
        self.notify("Refreshed live panels")

    async def _show_text_screen(self, body: str, screen_id: str, include_help: bool = True, include_about: bool = True, include_license: bool = True) -> None:
        dashboard = self.query_one("#dashboard", Container)
        await dashboard.remove_children()
        await self._set_context_footer(include_help=include_help, include_about=include_about, include_license=include_license)
        await dashboard.mount(Static(body, id=screen_id))

    async def action_help(self) -> None:
        await self._show_text_screen(
            "[bold]CLIHamClock Help[/bold]\n\n"
            "[bold]Keyboard Shortcuts[/bold]\n"
            "Q / Ctrl+Q   Quit\n"
            "R            Refresh\n"
            "S            Settings\n"
            "H            Help\n"
            "A            About\n"
            "L            License\n"
            "Esc          Dashboard\n"
            "Ctrl+S       Save Settings\n\n"
            "[bold]Location[/bold]\n"
            "Automatic: use auto-detect when selected.\n"
            "Manual: enter City, Province/State, and Country, then use Lookup Location.\n\n"
            "[bold]Band Activity[/bold]\n"
            "Shows observed amateur radio spot activity from enabled data sources.\n"
            "It does not claim band conditions are good or poor.\n\n"
            "[bold]Graphical Band Bars[/bold]\n"
            "Uses Unicode bars to show relative observed activity. Disable if your terminal has display issues.\n\n"
            "Esc - Return to Dashboard",
            "help",
            include_help=False,
            include_about=True,
            include_license=True,
        )

    async def action_about(self) -> None:
        await self._show_text_screen(
            "[bold]CLIHamClock v1.0[/bold]\n\n"
            "Created by Chris Pawelko, VE6TNO\n"
            "GreyBeard Ham Radio\n\n"
            "Project Repository:\n"
            "https://github.com/greybeardhamradio/clihamclock\n\n"
            "A terminal-based amateur radio dashboard providing:\n\n"
            "• Local and UTC Time\n"
            "• Weather\n"
            "• Space Weather\n"
            "• Station Information\n"
            "• DX Cluster Monitoring\n"
            "• Band Activity\n"
            "• POTA/SOTA Alerts\n\n"
            "Copyright © 2026 Chris Pawelko\n"
            "All Rights Reserved\n\n"
            "Source Available Software\n"
            "Press L for license terms.\n\n"
            "Esc - Return to Dashboard",
            "about",
            include_help=True,
            include_about=False,
            include_license=True,
        )

    async def action_license(self) -> None:
        await self._show_text_screen(
            "[bold]CLIHamClock Personal Use License[/bold]\nVersion 1.0\n\nCopyright \u00a9 2026\nChris Pawelko (VE6TNO)\nGreyBeard Ham Radio\n\nProject Repository:\nhttps://github.com/greybeardhamradio/clihamclock\n\nPermission is granted to download and use CLIHamClock for personal,\neducational, and amateur radio purposes.\n\nYou may:\n- Download and use the software.\n- View the source code.\n- Share links to the official repository.\n\nYou may not:\n- Redistribute the software.\n- Redistribute modified versions.\n- Sell the software.\n- Include the software in commercial products.\n- Remove copyright notices.\n- Use the GreyBeard Ham Radio or CLIHamClock names for derivative works without written permission.\n\nThe software is provided as-is without warranty of any kind.\n\nFor commercial licensing or other permissions, contact the copyright holder.\n\nAll Rights Reserved.\n\nEsc - Return to Dashboard\n",
            "license",
            include_help=True,
            include_about=True,
            include_license=False,
        )

    async def action_settings(self) -> None:
        self.config = load_config()
        station = self.config.station
        self._settings_original_location = (station.city, station.region, getattr(station, "country_code", "CA"))
        self._settings_original_auto = station.auto_detect_location
        weather = self.config.weather
        ds = self.config.datasources
        display = self.config.display

        dashboard = self.query_one("#dashboard", Container)
        await dashboard.remove_children()
        await self._set_settings_footer()

        settings = Vertical(id="settings")
        await dashboard.mount(settings)
        await settings.mount(Static("SETTINGS", classes="settings-title"))

        await settings.mount(Static("Station", classes="settings-title"))
        await settings.mount(Static("Callsign"), Input(value=station.callsign, id="set_callsign"))
        await settings.mount(Checkbox("Use auto-detect location", value=station.auto_detect_location, id="set_auto_location"))
        await settings.mount(Static("Grid square (calculated)"), Input(value=station.grid, id="set_grid", disabled=True))
        await settings.mount(Static("City"), Input(value=station.city, id="set_city"))
        await settings.mount(Static("Province/State/Region"), Input(value=station.region, id="set_region"))
        country_options = [(f"{name} ({code})", code) for code, name in COUNTRIES]
        await settings.mount(Static("Country"), Select(country_options, value=getattr(station, "country_code", "CA"), id="set_country"))
        await settings.mount(Button("Lookup Location", id="lookup_location", variant="primary"))
        await settings.mount(Static("Resolved Location"), Static(
            f"{station.city}, {station.region}, {station.country} | "
            f"{station.latitude:.6f}, {station.longitude:.6f} | "
            f"{station.grid} | {station.timezone}",
            id="lookup_status",
        ))
        await settings.mount(Static("Latitude (calculated)"), Input(value=str(station.latitude), id="set_latitude", disabled=True))
        await settings.mount(Static("Longitude (calculated)"), Input(value=str(station.longitude), id="set_longitude", disabled=True))
        await settings.mount(Static("Timezone (calculated)"), Input(value=station.timezone, id="set_timezone", disabled=True))

        await settings.mount(Static("Weather", classes="settings-title"))
        await settings.mount(Static("Weather refresh minutes"), Input(value=str(weather.refresh_minutes), id="set_weather_refresh"))
        await settings.mount(Static("Weather units: always °C and °F"))

        await settings.mount(Static("Data Sources", classes="settings-title"))
        await settings.mount(Static("Space weather refresh minutes"), Input(value=str(ds.space_weather_refresh_minutes), id="set_space_refresh"))
        await settings.mount(Static("POTA refresh minutes"), Input(value=str(ds.pota_refresh_minutes), id="set_pota_refresh"))
        await settings.mount(Static("DX refresh minutes"), Input(value=str(ds.dx_refresh_minutes), id="set_dx_refresh"))
        await settings.mount(Static("DX cluster host"), Input(value=ds.dx_cluster_host, id="set_dx_host"))
        await settings.mount(Static("DX cluster port"), Input(value=str(ds.dx_cluster_port), id="set_dx_port"))
        await settings.mount(Checkbox("Show Band Activity panel", value=getattr(ds, "band_activity_enabled", True), id="set_band_enabled"))

        await settings.mount(Checkbox("    Use graphical band bars", value=display.unicode_bars, id="set_unicode_bars", disabled=not getattr(ds, "band_activity_enabled", True)))

        await settings.mount(Checkbox("Show DX Cluster panel", value=ds.dx_cluster_enabled, id="set_dx_enabled"))

        await settings.mount(Checkbox("Show POTA/SOTA/Alerts panel", value=getattr(ds, "pota_enabled", True), id="set_pota_enabled"))

        await self._set_settings_footer()

    def on_checkbox_changed(self, event) -> None:
        try:
            if getattr(event.checkbox, "id", "") == "set_band_enabled":
                self.query_one("#set_unicode_bars", Checkbox).disabled = not event.checkbox.value
        except Exception:
            pass

    def _settings_input(self, field_id: str) -> str:
        return self.query_one(f"#{field_id}", Input).value.strip()

    def _settings_checkbox(self, field_id: str) -> bool:
        return self.query_one(f"#{field_id}", Checkbox).value

    def _settings_select(self, field_id: str) -> str:
        return str(self.query_one(f"#{field_id}", Select).value)

    def _settings_int(self, field_id: str, minimum: int = 1) -> int:
        value = int(self._settings_input(field_id))
        if value < minimum:
            raise ValueError(f"{field_id} must be at least {minimum}")
        return value

    def _settings_float(self, field_id: str) -> float:
        return float(self._settings_input(field_id))

    async def action_save_settings(self) -> None:
        try:
            try:
                self.query_one("#settings", Vertical)
            except Exception:  # noqa: BLE001
                self.notify("Open Settings before saving", severity="warning")
                return
            station = self.config.station
            station.callsign = self._settings_input("set_callsign").upper() or station.callsign

            manual_city = self._settings_input("set_city")
            manual_region = self._settings_input("set_region")
            manual_country = self._settings_select("set_country")
            requested_auto = self._settings_checkbox("set_auto_location")

            original = getattr(self, "_settings_original_location", None)
            original_auto = getattr(self, "_settings_original_auto", station.auto_detect_location)
            current_manual = (manual_city, manual_region, manual_country)
            manual_was_edited = bool(original and current_manual != original)
            auto_was_changed = requested_auto != original_auto

            # Location source-of-truth:
            # - Auto checkbox checked: auto location wins now.
            # - Auto checkbox unchecked: manual QTH wins.
            if requested_auto:
                station.auto_detect_location = True
                try:
                    resolved = await autodetect_location()
                    self._apply_resolved_location(resolved, force_manual=False)
                    self.notify(f"Auto location: {resolved.city}, {resolved.region} ({resolved.source})")
                except Exception as exc:  # noqa: BLE001
                    self.notify(f"Auto location failed; keeping previous location: {str(exc)[:70]}", severity="warning")
            else:
                station.auto_detect_location = False
                if manual_was_edited:
                    resolved = await lookup_location(manual_city, manual_region, manual_country)
                    self._apply_resolved_location(resolved, force_manual=True)
                else:
                    station.city = manual_city or station.city
                    station.region = manual_region or station.region
                    station.country_code = manual_country or station.country_code

            # Timezone can still be manually corrected after lookup if needed.
            # Timezone is calculated from lookup/auto-location and is read-only in Settings.

            weather = self.config.weather
            weather.refresh_minutes = self._settings_int("set_weather_refresh")
            weather.show_celsius = True
            weather.show_fahrenheit = True

            ds = self.config.datasources
            ds.space_weather_refresh_minutes = self._settings_int("set_space_refresh")
            ds.pota_refresh_minutes = self._settings_int("set_pota_refresh")
            ds.dx_refresh_minutes = self._settings_int("set_dx_refresh")
            ds.dx_cluster_host = self._settings_input("set_dx_host") or ds.dx_cluster_host
            ds.dx_cluster_port = self._settings_int("set_dx_port")
            ds.dx_cluster_enabled = self._settings_checkbox("set_dx_enabled")
            ds.band_activity_enabled = self._settings_checkbox("set_band_enabled")
            ds.pota_enabled = self._settings_checkbox("set_pota_enabled")

            display = self.config.display
            display.unicode_bars = self._settings_checkbox("set_unicode_bars")
            # compact_mode is intentionally not exposed until it changes the layout.

            save_config(self.config)
            await self.action_dashboard()
            self.update_clock()
            self.update_static_panels()
            await self.refresh_all()
            self.notify("Settings saved and dashboard refreshed")
        except Exception as exc:  # noqa: BLE001
            self.notify(f"Could not save settings: {exc}", severity="error")

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id
        if button_id in {"save_settings", "footer_save_settings"}:
            await self.action_save_settings()
        elif button_id == "lookup_location":
            await self.action_lookup_location()
        elif button_id in {"back_dashboard", "footer_dashboard"}:
            await self.action_dashboard()
        elif button_id == "footer_quit":
            self.exit()
        elif button_id == "footer_refresh":
            await self.action_refresh()
        elif button_id == "footer_settings":
            await self.action_settings()
        elif button_id == "footer_help":
            await self.action_help()
        elif button_id == "footer_about":
            await self.action_about()
        elif button_id == "footer_license":
            await self.action_license()


    async def on_click(self, event) -> None:
        widget_id = getattr(event.widget, "id", None)
        if widget_id == "footer_save_settings":
            await self.action_save_settings()
        elif widget_id == "footer_dashboard":
            await self.action_dashboard()
        elif widget_id == "footer_quit":
            self.exit()
        elif widget_id == "footer_refresh":
            await self.action_refresh()
        elif widget_id == "footer_settings":
            await self.action_settings()
        elif widget_id == "footer_help":
            await self.action_help()
        elif widget_id == "footer_about":
            await self.action_about()
        elif widget_id == "footer_license":
            await self.action_license()

    def _apply_resolved_location(self, resolved, force_manual: bool | None = None) -> None:
        station = self.config.station
        station.city = resolved.city
        station.region = resolved.region
        station.country = resolved.country
        station.country_code = resolved.country_code
        station.latitude = resolved.latitude
        station.longitude = resolved.longitude
        station.timezone = resolved.timezone
        station.grid = resolved.grid
        if force_manual is True:
            station.auto_detect_location = False
        elif force_manual is False:
            station.auto_detect_location = True

        # If the settings screen is open, reflect resolved values immediately.
        for field_id, value in {
            "set_city": resolved.city,
            "set_region": resolved.region,
            "set_grid": resolved.grid,
            "set_latitude": f"{resolved.latitude:.6f}",
            "set_longitude": f"{resolved.longitude:.6f}",
            "set_timezone": resolved.timezone,
        }.items():
            try:
                self.query_one(f"#{field_id}", Input).value = value
            except Exception:  # noqa: BLE001
                pass
        try:
            self.query_one("#set_country", Select).value = resolved.country_code
        except Exception:  # noqa: BLE001
            pass
        try:
            self.query_one("#set_auto_location", Checkbox).value = station.auto_detect_location
        except Exception:  # noqa: BLE001
            pass
        try:
            self.query_one("#lookup_status", Static).update(
                f"{resolved.city}, {resolved.region}, {resolved.country} | "
                f"{resolved.latitude:.6f}, {resolved.longitude:.6f} | "
                f"{resolved.grid} | {resolved.timezone} | {resolved.source}"
            )
        except Exception:  # noqa: BLE001
            pass

    async def action_lookup_location(self) -> None:
        try:
            if self._settings_checkbox("set_auto_location"):
                resolved = await autodetect_location()
                self._apply_resolved_location(resolved, force_manual=False)
                self._settings_original_auto = True
                self._settings_original_location = (resolved.city, resolved.region, resolved.country_code)
                self.notify(f"Auto location: {resolved.city}, {resolved.region} | {resolved.grid} | {resolved.timezone}")
                return

            resolved = await lookup_location(
                self._settings_input("set_city"),
                self._settings_input("set_region"),
                self._settings_select("set_country"),
            )
            self._apply_resolved_location(resolved, force_manual=True)
            self._settings_original_auto = False
            self._settings_original_location = (resolved.city, resolved.region, resolved.country_code)
            self.notify(f"Manual QTH: {resolved.city}, {resolved.region} | {resolved.grid} | {resolved.timezone}")
        except Exception as exc:  # noqa: BLE001
            self.notify(f"Location lookup failed: {exc}", severity="error")

    async def action_dashboard(self) -> None:
        dashboard = self.query_one("#dashboard", Container)
        await dashboard.remove_children()
        await self._set_dashboard_footer()
        upper = Horizontal(id="upper")
        await dashboard.mount(upper)
        await upper.mount(InfoPanel(id="weather"), InfoPanel(id="space"), InfoPanel(id="station"))
        ds = self.config.datasources
        if self._show_band_panel():
            await dashboard.mount(InfoPanel(id="bands"))
        if ds.dx_cluster_enabled:
            await dashboard.mount(InfoPanel(id="dx"))
        if getattr(ds, "pota_enabled", True):
            await dashboard.mount(InfoPanel(id="alerts"))
        self.set_dashboard_titles()
        self.update_static_panels()
        self.safe_update("#weather", self.weather_text)
        self.safe_update("#space", self.space_text)
        if self._show_band_panel():
            self.safe_update("#bands", self.bands_text)
        if ds.dx_cluster_enabled:
            self.safe_update("#dx", self.dx_text)
        if getattr(ds, "pota_enabled", True):
            self.safe_update("#alerts", self.alerts_text)
