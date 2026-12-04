"""Refresh button."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import OutageConfigEntry
from .entity import OutageEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: OutageConfigEntry, add: AddConfigEntryEntitiesCallback
) -> None:
    add([RefreshButton(entry.runtime_data)])


class RefreshButton(OutageEntity, ButtonEntity):
    _attr_icon = "mdi:refresh"

    def __init__(self, c) -> None:
        super().__init__(c, "refresh")

    async def async_press(self) -> None:
        await self.coordinator.async_request_refresh()
