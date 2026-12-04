"""Data coordinator: re-resolves the address, then fetches the group's schedule."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import YasnoApi, YasnoError
from .const import (
    CONF_DSO_ID,
    CONF_FORECAST,
    CONF_HOUSE_ID,
    CONF_HOUSE_NAME,
    CONF_REGION_ID,
    CONF_SCAN_HOURS,
    CONF_STREET_ID,
    CONF_STREET_NAME,
    DEFAULT_FORECAST,
    DEFAULT_SCAN_HOURS,
    DOMAIN,
    OUTAGE_SLOT,
    PROBABLE_DAYS,
    PROBABLE_SLOTS,
    STATUS_MAP,
    UA_TZ,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class Day:
    day: date
    status: str  # normalised: schedule / no_outages / waiting / emergency / raw
    outages: list[tuple[datetime, datetime]] = field(default_factory=list)


@dataclass
class ScheduleData:
    group: str
    # the days as Yasno labelled them at fetch time; use .today / .tomorrow,
    # which follow the real date, so the days roll over at midnight without a fetch
    fetched_days: list[Day]
    intervals: list[tuple[datetime, datetime]]  # merged, across midnight
    updated_on: datetime | None
    fetched_at: datetime
    address_verified: bool
    # weekly forecast for the group: weekday (0 = Monday) -> [(start_min, end_min)]
    probable_weekly: dict[int, list[tuple[int, int]]] = field(default_factory=dict)
    probable_fetched_at: datetime | None = None

    def _day(self, offset: int) -> Day | None:
        want = dt_util.now(UA_TZ).date() + timedelta(days=offset)
        return next((d for d in self.fetched_days if d.day == want), None)

    @property
    def today(self) -> Day | None:
        return self._day(0)

    @property
    def tomorrow(self) -> Day | None:
        """Tomorrow; until Yasno lists it (e.g. just after midnight), "waiting"."""
        day = self._day(1)
        if day is None and self.today is not None:
            return Day(self.today.day + timedelta(days=1), "waiting")
        return day

    def probable(self, days: int = PROBABLE_DAYS) -> list[tuple[datetime, datetime]]:
        """Forecast outages from the start of today (Kyiv) for `days` days, merged."""
        start = dt_util.now(UA_TZ).date()
        iv = [
            (_minute_to_dt(d, a), _minute_to_dt(d, b))
            for d in (start + timedelta(days=i) for i in range(days))
            for a, b in self.probable_weekly.get(d.weekday(), [])
        ]
        return _merge(iv)


def _minute_to_dt(d: date, minute: int) -> datetime:
    extra, minute = divmod(int(minute), 1440)
    return datetime.combine(d + timedelta(days=extra), time(minute // 60, minute % 60), UA_TZ)


def _parse_day(raw: dict | None) -> Day | None:
    if not isinstance(raw, dict) or "date" not in raw:
        return None
    d = datetime.fromisoformat(raw["date"]).date()
    outs = [
        (_minute_to_dt(d, s["start"]), _minute_to_dt(d, s["end"]))
        for s in raw.get("slots") or []
        if s.get("type") == OUTAGE_SLOT
    ]
    st = raw.get("status") or "unknown"
    return Day(d, STATUS_MAP.get(st, st), _merge(outs))


def _parse_probable(
    raw: dict, region: int, dso: int, group: str
) -> dict[int, list[tuple[int, int]]] | None:
    try:
        slots = raw[str(region)]["dsos"][str(dso)]["groups"][group]["slots"]
    except (KeyError, TypeError):
        return None
    if not isinstance(slots, dict):
        return None
    return {
        int(wd): [
            (int(s["start"]), int(s["end"]))
            for s in day or []
            if s.get("type") in PROBABLE_SLOTS
        ]
        for wd, day in slots.items()
        if str(wd).isdigit()
    }


def _merge(iv: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    out: list[tuple[datetime, datetime]] = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(b, out[-1][1]))
        else:
            out.append((a, b))
    return out


class OutageCoordinator(DataUpdateCoordinator[ScheduleData]):
    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        hours = entry.options.get(CONF_SCAN_HOURS, DEFAULT_SCAN_HOURS)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(hours=hours),
        )
        self.api = YasnoApi(async_get_clientsession(hass))

    @callback
    def start_minute_ticks(self) -> None:
        """Time-dependent entities (outage now / next) re-evaluate every minute."""

        @callback
        def _tick(_now: datetime) -> None:
            if self.data is not None:
                self.async_update_listeners()

        @callback
        def _after_midnight(_now: datetime) -> None:
            # Yasno moves "tomorrow" to "today" around midnight; fetch it then
            self.hass.async_create_task(self.async_request_refresh())

        self.config_entry.async_on_unload(
            async_track_time_change(self.hass, _tick, second=0)
        )
        self.config_entry.async_on_unload(
            async_track_time_change(self.hass, _after_midnight, hour=0, minute=5, second=30)
        )

    def _issue(self, active: bool) -> None:
        iid = f"address_not_found_{self.config_entry.entry_id}"
        if not active:
            ir.async_delete_issue(self.hass, DOMAIN, iid)
            return
        d = self.config_entry.data
        ir.async_create_issue(
            self.hass, DOMAIN, iid,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="address_not_found",
            translation_placeholders={"address": f"{d[CONF_STREET_NAME]}, {d[CONF_HOUSE_NAME]}"},
        )

    async def _resolve_ids(self) -> tuple[int, int, bool]:
        """Look the street and house up again by name: Yasno ids may change."""
        d = self.config_entry.data
        region, dso = d[CONF_REGION_ID], d[CONF_DSO_ID]
        street_id, house_id = d[CONF_STREET_ID], d[CONF_HOUSE_ID]
        try:
            streets = await self.api.streets(region, dso, d[CONF_STREET_NAME])
            s = next((x for x in streets if x.get("value") == d[CONF_STREET_NAME]), None)
            if s is None:
                _LOGGER.warning("Street %s no longer found; using stored id", d[CONF_STREET_NAME])
                self._issue(True)
                return street_id, house_id, False
            houses = await self.api.houses(region, dso, s["id"], d[CONF_HOUSE_NAME])
            h = next((x for x in houses if x.get("value") == d[CONF_HOUSE_NAME]), None)
            if h is None:
                _LOGGER.warning("House %s no longer found; using stored id", d[CONF_HOUSE_NAME])
                self._issue(True)
                return street_id, house_id, False
        except YasnoError as err:
            _LOGGER.debug("Address re-check failed (%s); using stored ids", err)
            return street_id, house_id, False
        self._issue(False)
        if (s["id"], h["id"]) != (street_id, house_id):
            _LOGGER.info("Address ids changed: %s/%s -> %s/%s", street_id, house_id, s["id"], h["id"])
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data={**d, CONF_STREET_ID: s["id"], CONF_HOUSE_ID: h["id"]},
            )
        return s["id"], h["id"], True

    async def _async_update_data(self) -> ScheduleData:
        d = self.config_entry.data
        region, dso = d[CONF_REGION_ID], d[CONF_DSO_ID]
        street_id, house_id, verified = await self._resolve_ids()
        try:
            group = await self.api.group(region, dso, street_id, house_id)
        except YasnoError as err:
            if self.data is None:
                raise UpdateFailed(f"Group lookup failed: {err}") from err
            group = self.data.group
            verified = False
        try:
            planned = await self.api.planned(region, dso)
        except YasnoError as err:
            raise UpdateFailed(f"Schedule fetch failed: {err}") from err
        g = planned.get(group)
        if not isinstance(g, dict):
            raise UpdateFailed(f"Group {group} missing from schedule")
        today, tomorrow = _parse_day(g.get("today")), _parse_day(g.get("tomorrow"))
        iv = _merge([x for day in (today, tomorrow) if day for x in day.outages])
        if self.config_entry.options.get(CONF_FORECAST, DEFAULT_FORECAST):
            weekly, weekly_at = await self._probable(region, dso, group)
        else:
            weekly, weekly_at = {}, None
        upd = g.get("updatedOn")
        return ScheduleData(
            group=group,
            fetched_days=[day for day in (today, tomorrow) if day],
            intervals=iv,
            updated_on=dt_util.parse_datetime(upd) if upd else None,
            fetched_at=dt_util.utcnow(),
            address_verified=verified,
            probable_weekly=weekly,
            probable_fetched_at=weekly_at,
        )

    async def _probable(
        self, region: int, dso: int, group: str
    ) -> tuple[dict[int, list[tuple[int, int]]], datetime | None]:
        """Weekly forecast; on failure keep the last good one (it is optional)."""
        prev = self.data
        keep = (
            (prev.probable_weekly, prev.probable_fetched_at)
            if prev is not None and prev.group == group
            else ({}, None)
        )
        try:
            raw = await self.api.probable(region, dso)
        except YasnoError as err:
            _LOGGER.debug("Forecast fetch failed (%s); keeping the last one", err)
            return keep
        weekly = _parse_probable(raw, region, dso, group)
        if weekly is None:
            _LOGGER.debug("Group %s missing from the forecast", group)
            return {}, dt_util.utcnow()
        return weekly, dt_util.utcnow()
