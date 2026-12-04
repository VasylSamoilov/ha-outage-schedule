"""Schedule vs reality: compares the published schedule with an actual grid-state entity."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import RestoreSensor, SensorDeviceClass
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import Event, EventStateChangedData, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import (
    CONF_GRID_ENTITY,
    CONF_GRID_ON_MEANS,
    CONF_TOLERANCE,
    DEFAULT_TOLERANCE,
    GRID_ON_LOST,
    GRID_ON_PRESENT,
    MATCH_OPTIONS,
)
from .entity import OutageEntity


class ScheduleMatchSensor(OutageEntity, RestoreSensor):
    """ok / overrun / unplanned / power_during_outage / unknown."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = MATCH_OPTIONS
    _attr_icon = "mdi:scale-balance"

    def __init__(self, c) -> None:
        super().__init__(c, "schedule_match")
        o = c.config_entry.options
        self._grid = o.get(CONF_GRID_ENTITY)
        self._on_present = o.get(CONF_GRID_ON_MEANS) == GRID_ON_PRESENT
        self._tol = timedelta(minutes=int(o.get(CONF_TOLERANCE, DEFAULT_TOLERANCE)))
        self._lost: bool | None = None
        self._since: datetime | None = None
        self._attrs: dict[str, Any] = {}

    # ---- actual grid state -------------------------------------------------
    def _read(self, state) -> bool | None:
        if state is None or state.state not in (STATE_ON, STATE_OFF):
            return None
        on = state.state == STATE_ON
        return (not on) if self._on_present else on

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if not self._grid:
            return
        last = await self.async_get_last_state()
        cur = self.hass.states.get(self._grid)
        lost = self._read(cur)
        prev_lost = last.attributes.get("grid_lost") if last else None
        prev_since = dt_util.parse_datetime(last.attributes.get("grid_since") or "") if last else None
        if lost is not None:
            self._lost = lost
            # keep the remembered start across HA restarts if the grid state did not change meanwhile
            self._since = prev_since if (prev_lost == lost and prev_since) else cur.last_changed
        self.async_on_remove(
            async_track_state_change_event(self.hass, [self._grid], self._on_grid)
        )
        self._recalc()

    @callback
    def _on_grid(self, event: Event[EventStateChangedData]) -> None:
        lost = self._read(event.data["new_state"])
        if lost is None:
            return  # unavailable/unknown: keep last known
        if lost != self._lost:
            self._lost = lost
            self._since = event.data["new_state"].last_changed
        self._recalc()
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._recalc()
        super()._handle_coordinator_update()

    # ---- comparison ----------------------------------------------------------
    def _recalc(self) -> None:
        now = dt_util.now()
        tol = self._tol
        ivs = self.coordinator.data.intervals if self.coordinator.data else []
        cur = next((i for i in ivs if i[0] <= now < i[1]), None)
        a: dict[str, Any] = {
            "grid_entity": self._grid,
            "grid_on_means": GRID_ON_PRESENT if self._on_present else GRID_ON_LOST,
            "grid_lost": self._lost,
            "grid_since": self._since.isoformat() if self._since else None,
            "tolerance_min": int(tol.total_seconds() // 60),
            "planned_start": None,
            "planned_end": None,
            "delay_min": None,
        }
        state = "ok"
        if not self._grid or self._lost is None:
            state = "unknown"
        elif self._lost and cur is None:
            since = self._since or now
            began = next((i for i in ivs if i[0] - tol <= since < i[1] + tol), None)
            early = next((i for i in ivs if i[0] - tol <= now < i[0]), None)
            if began:
                a["planned_start"], a["planned_end"] = began[0].isoformat(), began[1].isoformat()
                over = now - began[1]
                if over > tol:
                    state = "overrun"
                    a["delay_min"] = int(over.total_seconds() // 60)
            elif early:
                a["planned_start"], a["planned_end"] = early[0].isoformat(), early[1].isoformat()
            else:
                state = "unplanned"
        elif not self._lost and cur is not None:
            a["planned_start"], a["planned_end"] = cur[0].isoformat(), cur[1].isoformat()
            if cur[0] + tol <= now < cur[1] - tol:
                state = "power_during_outage"
        self._attr_native_value = state
        self._attrs = a

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._attrs
