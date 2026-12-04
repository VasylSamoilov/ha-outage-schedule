"""Outage Schedule (Yasno / DTEK) integration."""
from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import CONF_FORECAST, DEFAULT_FORECAST, DOMAIN
from .coordinator import OutageCoordinator

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.CALENDAR, Platform.BUTTON]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

CARD_URL = f"/{DOMAIN}/outage-schedule-card.js"
CARD_PATH = Path(__file__).parent / "frontend" / "outage-schedule-card.js"

type OutageConfigEntry = ConfigEntry[OutageCoordinator]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the dashboard card bundled with the integration (no separate install needed)."""
    version = (await async_get_integration(hass, DOMAIN)).version
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(CARD_PATH), True)]
    )
    add_extra_js_url(hass, f"{CARD_URL}?v={version}")
    return True


FORECAST_KEYS = ("next_probable_outage", "probable")


async def async_setup_entry(hass: HomeAssistant, entry: OutageConfigEntry) -> bool:
    if not entry.options.get(CONF_FORECAST, DEFAULT_FORECAST):
        # forecast switched off: drop its entities instead of leaving them unavailable
        reg = er.async_get(hass)
        for key in FORECAST_KEYS:
            for platform in ("sensor", "calendar"):
                if eid := reg.async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}"):
                    reg.async_remove(eid)
    coord = OutageCoordinator(hass, entry)
    await coord.async_config_entry_first_refresh()
    coord.start_minute_ticks()
    entry.runtime_data = coord
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: OutageConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: OutageConfigEntry) -> None:
    ir.async_delete_issue(hass, DOMAIN, f"address_not_found_{entry.entry_id}")
