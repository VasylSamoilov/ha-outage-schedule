"""Sensors."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import OutageConfigEntry
from .const import (
    CONF_FORECAST,
    CONF_HOUSE_NAME,
    CONF_STREET_NAME,
    DEFAULT_FORECAST,
    STATUS_OPTIONS,
)
from .entity import OutageEntity, fmt
from .match import ScheduleMatchSensor


async def async_setup_entry(
    hass: HomeAssistant, entry: OutageConfigEntry, add: AddConfigEntryEntitiesCallback
) -> None:
    c = entry.runtime_data
    ents = [
        StatusSensor(c), DaySensor(c, "today"), DaySensor(c, "tomorrow"), GroupSensor(c),
        NextOutageSensor(c), PowerBackSensor(c), NextPowerOnSensor(c), UpdatedSensor(c),
        ScheduleMatchSensor(c),
    ]
    if entry.options.get(CONF_FORECAST, DEFAULT_FORECAST):
        ents.append(NextProbableSensor(c))
    add(ents)


class StatusSensor(OutageEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STATUS_OPTIONS
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, c) -> None:
        super().__init__(c, "status")

    @property
    def native_value(self) -> str:
        t = self.coordinator.data.today
        return t.status if t and t.status in STATUS_OPTIONS else "unknown"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        d = self.coordinator.data
        e = self.coordinator.config_entry.data
        out: dict[str, Any] = {
            "group": d.group,
            "address": f"{e[CONF_STREET_NAME]}, {e[CONF_HOUSE_NAME]}",
            "address_verified": d.address_verified,
        }
        for key, day in (("today", d.today), ("tomorrow", d.tomorrow)):
            out[f"{key}_date"] = day.day.isoformat() if day else None
            out[f"{key}_status"] = day.status if day else None
            out[f"{key}_outages"] = fmt(day.outages) if day else []
        out["intervals"] = [[a.isoformat(), b.isoformat()] for a, b in d.intervals]
        if self.coordinator.config_entry.options.get(CONF_FORECAST, DEFAULT_FORECAST):
            out["probable_intervals"] = [[a.isoformat(), b.isoformat()] for a, b in d.probable()]
        out["fetched_at"] = d.fetched_at.isoformat()
        return out


class GroupSensor(OutageEntity, SensorEntity):
    _attr_icon = "mdi:account-group"

    def __init__(self, c) -> None:
        super().__init__(c, "group")

    @property
    def native_value(self) -> str:
        return self.coordinator.data.group


class NextOutageSensor(OutageEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:clock-alert-outline"

    def __init__(self, c) -> None:
        super().__init__(c, "next_outage")

    @property
    def native_value(self) -> datetime | None:
        u = self.upcoming()
        return u[0] if u else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        u = self.upcoming()
        return {"ends": u[1].isoformat() if u else None}


class PowerBackSensor(OutageEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:clock-check-outline"

    def __init__(self, c) -> None:
        super().__init__(c, "power_back")

    @property
    def native_value(self) -> datetime | None:
        cur = self.current()
        return cur[1] if cur else None


class NextPowerOnSensor(OutageEntity, SensorEntity):
    """When power is next due back: the end of the current or the next scheduled outage."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:transmission-tower-import"

    def __init__(self, c) -> None:
        super().__init__(c, "next_power_on")

    @property
    def native_value(self) -> datetime | None:
        iv = self.current() or self.upcoming()
        return iv[1] if iv else None


class NextProbableSensor(OutageEntity, SensorEntity):
    """Start of the next possible outage from Yasno's weekly forecast."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:calendar-question"

    def __init__(self, c) -> None:
        super().__init__(c, "next_probable_outage")

    def _next(self) -> tuple[datetime, datetime] | None:
        now = dt_util.now()
        return next((i for i in self.coordinator.data.probable() if i[0] > now), None)

    @property
    def native_value(self) -> datetime | None:
        n = self._next()
        return n[0] if n else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        n = self._next()
        return {"ends": n[1].isoformat() if n else None}


class UpdatedSensor(OutageEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:update"

    def __init__(self, c) -> None:
        super().__init__(c, "schedule_updated")

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.data.updated_on

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"fetched_at": self.coordinator.data.fetched_at.isoformat()}


DAY_TEXT = {
    "no_outages": "no outages",
    "waiting": "not published yet",
    "emergency": "emergency shutdowns",
}


class DaySensor(OutageEntity, SensorEntity):
    """Plain-text outage periods for today / tomorrow."""

    _attr_icon = "mdi:calendar-today"

    def __init__(self, c, which: str) -> None:
        super().__init__(c, which)
        self._which = which

    def _day(self):
        return getattr(self.coordinator.data, self._which)

    @property
    def native_value(self) -> str:
        day = self._day()
        if day is None:
            return "unknown"
        if day.outages:
            return ", ".join(fmt(day.outages))
        return DAY_TEXT.get(day.status, "no outages" if day.status == "schedule" else day.status)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        day = self._day()
        return {
            "date": day.day.isoformat() if day else None,
            "status": day.status if day else None,
            "outages": fmt(day.outages) if day else [],
            "hours_off": round(sum((b - a).total_seconds() for a, b in day.outages) / 3600, 1) if day else None,
        }
