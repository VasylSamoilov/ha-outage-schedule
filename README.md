# Outage Schedule (Yasno / DTEK) for Home Assistant

[Українською](README.uk.md)

Scheduled power-outage times (графік стабілізаційних відключень) for **Kyiv** and **Dnipro**, from Yasno's public API (the same data the DTEK and Yasno sites show). Also included:

- **An hourly grid card**, styled like the DTEK site, served by the integration itself.
- **An optional check against your real grid state.** It tells you when an outage runs past its scheduled end, when an outage is unplanned, or when power stays on during a planned outage.

![Card](docs/card_en.png)

> Unofficial. This project is not affiliated with DTEK or Yasno. It reads the public, unauthenticated API that their own apps use, at most a few requests per refresh.

## Features

- **Set up by address, not by group number.** Search the street, pick the house, and the integration looks up your group (черга).
- **The address is checked again on every refresh, by name.** If Yasno renumbers its street or house IDs, or moves your house to another group, the integration follows. If the address disappears entirely (a renamed street), a **repair notice** appears in Settings.
- **Today and tomorrow schedules.** Tomorrow's appears once Yasno publishes it, usually around 23:00.
- **Weekly forecast (optional, off by default).** Turn it on in Configure. Until tomorrow's schedule is published, the card shows Yasno's weekly forecast for your group as hatched cells. There is also a 7-day forecast calendar and a "next possible outage" sensor.
- **Emergency shutdowns.** When Yasno reports emergency shutdowns, the card shows a red banner: the schedule is not in effect.
- **Entities** for automations, a **calendar** (plus a forecast calendar when the forecast is on), a **refresh button**, and **diagnostics** with the address redacted.
- **Schedule vs. reality (optional).** Point it at any binary sensor that knows whether you have power, and it compares that with the schedule, with a configurable tolerance.
- **No restart needed for configuration changes.** The address (Reconfigure) and the options (Configure) both apply immediately.

## Installation

### HACS / Marketplace (custom repository)
1. Add the repository URL as a custom repository, with the **Integration** category.
2. Install **Outage Schedule (Yasno / DTEK)**, then restart Home Assistant.

### Manual
Copy `custom_components/outage_schedule` into your `config/custom_components/` and restart Home Assistant.

The card is included. There is nothing else to install and no dashboard resource to add.

> **Kyiv region (ДТЕК Київські регіональні електромережі, KREM)** is not in Yasno's API, so this integration cannot cover it. For the Kyiv region, look at [svitlo_live](https://github.com/chaichuk/svitlo_live).

## Setup

**Settings → Devices & services → Add integration → Outage Schedule.** It starts unconfigured, and you enter your address in four steps.

| Step | What to enter | Example |
|---|---|---|
| Region | City and grid operator | `Київ — ДТЕК Київські електромережі` |
| Street | Part of the **current** street name in **Ukrainian**, without "вул." | `Хрещатик` → `вул. Хрещатик` (exact match, picked automatically) |
| House | House number, or part of it | `1` → 16 houses contain "1", but the exact `1` is picked automatically |
| Done | The integration finds your group | `вул. Хрещатик, 1 (група 19.1)` |

How the search behaves:

| Search result | What happens |
|---|---|
| Nothing found | An error appears under the field. Latin spelling (`Khreshchatyk`) and old, pre-renaming street names are **not** found. |
| Exactly one match, or an exact match | Selected automatically, and the next step starts. |
| Several matches | A list appears: "Found 8 houses — pick yours". |
| Yasno returns no group for the house | "Yasno returned no group for this address", and nothing is saved. |

To change the address later, open the integration and choose **⋮ → Reconfigure**.

## Options (Configure)

| Option | Default | Meaning |
|---|---|---|
| Refresh every (hours) | 6 | How often the schedule is fetched. Saving the options, or restarting HA, starts a new cycle immediately. The **Refresh** button fetches once on demand. |
| Actual grid state | *(none)* | Optional. Any `binary_sensor` that knows whether you have mains power, for example from a smart plug, a UPS or a voltage sensor. |
| When that sensor is ON it means | Power is lost | Choose "Power is present" if your sensor is ON when there is power. |
| Tolerance (minutes) | 30 | How much later or earlier than the schedule still counts as following it. |
| Weekly forecast | off | Fetch Yasno's weekly forecast: adds a forecast calendar, a "next possible outage" sensor and the hatched forecast row on the card. |

## Entities

The device is named **Outage schedule**. Entity IDs below are for the first entry.

| Entity | State | Notes |
|---|---|---|
| `sensor.outage_schedule_status` | `schedule` / `no_outages` / `waiting` / `emergency` | Today's status. Attributes: `group`, `address`, `address_verified`, `today_outages`, `tomorrow_outages`, `intervals` (ISO start/end pairs) and, with the forecast on, `probable_intervals` (7 days from today) |
| `sensor.outage_schedule_today` | `00:00–02:00, 08:00–14:30, 18:00–23:00` | Readable text. Attribute `hours_off` |
| `sensor.outage_schedule_tomorrow` | `not published yet` / periods | |
| `sensor.outage_schedule_group` | `19.1` | |
| `binary_sensor.outage_schedule_outage_now` | on during a scheduled outage | |
| `sensor.outage_schedule_next_outage` | timestamp | Attribute `ends` |
| `sensor.outage_schedule_power_back` | timestamp | When the current scheduled outage ends; empty when there is none |
| `sensor.outage_schedule_next_power_on` | timestamp | When power is next due back: the end of the current or the next scheduled outage |
| `sensor.outage_schedule_next_possible_outage` | timestamp | Only with the forecast on. Start of the next possible outage in the weekly forecast. Attribute `ends` |
| `sensor.outage_schedule_schedule_match` | `ok` / `overrun` / `unplanned` / `power_during_outage` / `unknown` | Only if a grid entity is configured. Attributes: `grid_since`, `planned_end`, `delay_min` |
| `calendar.outage_schedule_outages` | | One event per scheduled outage |
| `calendar.outage_schedule_forecast` | | Only with the forecast on. Possible outages from the weekly forecast, 7 days ahead |
| `button.outage_schedule_refresh` | | Fetch now |
| `sensor.outage_schedule_schedule_updated` | timestamp | When Yasno last changed the schedule (diagnostic) |

### Schedule vs. reality

With a tolerance of *T* minutes (default 30):

| Real grid | Schedule | `schedule_match` |
|---|---|---|
| no power | outage started within ±T of a planned outage, and it is less than T past the planned end | `ok` |
| no power | more than T past the planned end | **`overrun`**, with `delay_min` |
| no power | no planned outage within T | **`unplanned`** |
| power | planned outage, more than T after its start and more than T before its end | **`power_during_outage`** |
| matches | matches | `ok` |

The integration remembers when the outage started, even across Home Assistant restarts.

![Banner](docs/card_banner_uk.png)

## Card

```yaml
type: custom:outage-schedule-card
# all optional:
entity: sensor.outage_schedule_status
match_entity: sensor.outage_schedule_schedule_match
updated_entity: sensor.outage_schedule_schedule_updated
title: Outage schedule
language: uk        # uk | en, default: your HA language
actual: true        # bar under today with the real outages (needs a grid entity)
grid_entity: binary_sensor.my_grid   # default: the integration's "Actual grid state"
grid_on_means: power_lost            # power_lost | power_present, default: the integration's setting
```

- **Grey cells** mean no power. **Half cells** mean the first or second 30 minutes of the hour.
- The current hour is outlined. Past hours are faded.
- Hover a cell to see its exact meaning.
- **Hatched cells** in a dashed row are the weekly forecast. They are shown for tomorrow only while its schedule is not published yet.
- During **emergency shutdowns**, a red banner replaces the schedule line.
- **Real outages.** If a grid entity is set (in the integration's options, or `grid_entity` on the card), a thin orange bar under today shows when there actually was no power, from Home Assistant's history, with the total on the right, and a line below lists them ("Actually no power: 08:00–10:30, 15:00–21:10 (8.7 h)"; "now" while it is still going on). The rest of the day is hatched. Turn it off with `actual: false`.

![Forecast](docs/card_forecast_uk.png)

![Emergency](docs/card_emergency_uk.png)

## Examples

See [`examples/`](examples/) for automations: a notification when tomorrow's schedule is published, a warning 30 minutes before an outage, and a notification when an outage overruns.

## How it talks to Yasno

Each refresh makes these requests:
1. Street search for the stored street **name** → the current street ID.
2. House search → the current house ID.
3. Group for that house.
4. The schedule for the whole region; your group is taken from it.
5. Only with the forecast on: the weekly forecast for the region (`probable-outages`). If it fails, the last forecast is kept.

That is about 20 small requests per day at the default 6-hour interval. Endpoints live under `https://app.yasno.ua/api/blackout-service/public/shutdowns/`.

## License

MIT
