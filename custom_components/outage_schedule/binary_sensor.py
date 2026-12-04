"""Binary sensor: scheduled outage right now."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import OutageConfigEntry
from .entity import OutageEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: OutageConfigEntry, add: AddConfigEntryEntitiesCallback
) -> None:
    add([OutageNow(entry.runtime_data)])


class OutageNow(OutageEntity, BinarySensorEntity):
    _attr_icon = "mdi:transmission-tower-off"

    def __init__(self, c) -> None:
        super().__init__(c, "outage_now")

    @property
    def is_on(self) -> bool:
        return self.current() is not None

    @property
    def extra_state_attributes(self):
        cur = self.current()
        return {"start": cur[0].isoformat(), "end": cur[1].isoformat()} if cur else {}
