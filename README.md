# CLIHamClock

A Raspberry Pi and SSH-friendly terminal ham radio dashboard.

## Current v0.2 scope

- Textual-based terminal dashboard
- Installable command: `clihamclock`
- UTC and local clock
- TOML config file
- Real Open-Meteo weather data
- Sunrise/sunset from configured latitude/longitude
- Real NOAA/SWPC space weather panel
- Real POTA active spots panel
- Real DX Cluster telnet panel using configurable public node
- Band activity derived from observed POTA/DX spots only
- Settings page placeholder showing config path and data sources

## Install for development

```bash
cd clihamclock
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
clihamclock
```

## Config file

On Linux/Raspberry Pi OS, the config is created at:

```text
~/.config/clihamclock/config.toml
```

Default location is Calgary, AB. Edit the config for your own station.

## DX Cluster

Default DX cluster:

```toml
[datasources]
dx_cluster_host = "dx.middlebrook.ca"
dx_cluster_port = 8000
dx_cluster_enabled = true
```

Some networks block telnet-style cluster ports. If DX is blank or times out, change the cluster host/port in the config.


## v0.4.1 changes

- Added an editable Textual settings screen.
- Press `s` to open settings.
- Use `Tab` / `Shift+Tab` to move between fields.
- Press `Ctrl+S` or the Save button to write changes to `config.toml`.
- Press `Esc` or Back to return to the dashboard.

Editable settings include station, location, weather refresh, data-source refresh intervals, DX cluster host/port, and display options.


## v0.4.1 changes

- Fixed settings save regression when saving from the Settings screen.
- Added full ISO country dropdown for manual QTH lookup.
- Added Lookup Location button using Open-Meteo geocoding.
- Auto-detect location remains available for portable/POTA use and is marked approximate.
- Manual lookup fills latitude, longitude, Maidenhead grid square, and IANA timezone.
- Local time now follows the configured/resolved timezone.
- BAND ACTIVITY bars are colorized: green high, yellow medium, red low, dim no observed activity.
- Dashboard panel headers are bolded.


## v0.4.1

- Fixed settings save/dashboard refresh behavior.
- Fixed Maidenhead grid generation from latitude/longitude and displays 4-character grid on dashboard.
- Weather always displays both °C and °F.
- Settings/dashboard bottom menu is context-sensitive.
- Dashboard panels use embedded border titles.
- Band Activity bars are colorized by observed activity level.
