"""Calendars: scheduled outages (today + tomorrow, as published) and the 7-day forecast."""
from __future__ import annotations

from datetime import datetime

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import OutageConfigEntry
from .const import CONF_FORECAST, DEFAULT_FORECAST
from .entity import OutageEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: OutageConfigEntry, add: AddConfigEntryEntitiesCallback
) -> None:
    ents = [OutageCalendar(entry.runtime_data)]
    if entry.options.get(CONF_FORECAST, DEFAULT_FORECAST):
        ents.append(ProbableCalendar(entry.runtime_data))
    add(ents)


class OutageCalendar(OutageEntity, CalendarEntity):
    def __init__(self, c, key: str = "calendar") -> None:
        super().__init__(c, key)

    def _events(self) -> list[CalendarEvent]:
        g = self.coordinator.data.group
        return [
            CalendarEvent(start=a, end=b, summary="Scheduled outage", description=f"Group {g}")
            for a, b in self.coordinator.data.intervals
        ]

    @property
    def event(self) -> CalendarEvent | None:
        now = dt_util.now()
        return next((e for e in self._events() if e.end > now), None)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        return [e for e in self._events() if e.end > start_date and e.start < end_date]


class ProbableCalendar(OutageCalendar):
    """Possible outages from Yasno's weekly forecast, 7 days from today."""

    def __init__(self, c) -> None:
        super().__init__(c, "probable")

    def _events(self) -> list[CalendarEvent]:
        g = self.coordinator.data.group
        return [
            CalendarEvent(start=a, end=b, summary="Possible outage (forecast)", description=f"Group {g}")
            for a, b in self.coordinator.data.probable()
        ]
