"""Diagnostics: the address (street / house names and ids) is redacted."""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import OutageConfigEntry
from .const import CONF_HOUSE_ID, CONF_HOUSE_NAME, CONF_STREET_ID, CONF_STREET_NAME

TO_REDACT = {CONF_STREET_ID, CONF_STREET_NAME, CONF_HOUSE_ID, CONF_HOUSE_NAME, "title", "unique_id"}


def _iv(iv) -> list[list[str]]:
    return [[a.isoformat(), b.isoformat()] for a, b in iv]


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: OutageConfigEntry
) -> dict[str, Any]:
    c = entry.runtime_data
    d = c.data
    out: dict[str, Any] = {
        "entry": async_redact_data(
            {
                "title": entry.title,
                "unique_id": entry.unique_id,
                "data": dict(entry.data),
                "options": dict(entry.options),
            },
            TO_REDACT,
        ),
        "last_update_success": c.last_update_success,
        "update_interval": str(c.update_interval),
    }
    if d is not None:
        out["schedule"] = {
            "group": d.group,
            "address_verified": d.address_verified,
            "updated_on": d.updated_on.isoformat() if d.updated_on else None,
            "fetched_at": d.fetched_at.isoformat(),
            "days": [
                {"date": day.day.isoformat(), "status": day.status, "outages": _iv(day.outages)}
                for day in (d.today, d.tomorrow)
                if day
            ],
            "intervals": _iv(d.intervals),
            "probable_weekly": {str(k): v for k, v in sorted(d.probable_weekly.items())},
            "probable_fetched_at": d.probable_fetched_at.isoformat() if d.probable_fetched_at else None,
        }
    return out
