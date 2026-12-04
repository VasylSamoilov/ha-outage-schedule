"""Base entity."""
from __future__ import annotations

from datetime import datetime

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import OutageCoordinator


class OutageEntity(CoordinatorEntity[OutageCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coord: OutageCoordinator, key: str) -> None:
        super().__init__(coord)
        entry = coord.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Outage schedule",
            manufacturer="Yasno / DTEK",
            model=entry.title,
            entry_type=DeviceEntryType.SERVICE,
        )

    def current(self) -> tuple[datetime, datetime] | None:
        now = dt_util.now()
        return next((i for i in self.coordinator.data.intervals if i[0] <= now < i[1]), None)

    def upcoming(self) -> tuple[datetime, datetime] | None:
        now = dt_util.now()
        return next((i for i in self.coordinator.data.intervals if i[0] > now), None)


def fmt(iv: list[tuple[datetime, datetime]]) -> list[str]:
    def hm(start: datetime, t: datetime) -> str:
        return "24:00" if t.date() > start.date() and t.hour == 0 and t.minute == 0 else t.strftime("%H:%M")
    return [f"{a:%H:%M}–{hm(a, b)}" for a, b in iv]
