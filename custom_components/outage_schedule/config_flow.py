"""Config flow: region -> street search -> house search. Reconfigure changes the address."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .api import YasnoApi, YasnoError
from .const import (
    CONF_DSO_ID,
    CONF_DSO_NAME,
    CONF_FORECAST,
    CONF_GRID_ENTITY,
    CONF_GRID_ON_MEANS,
    CONF_HOUSE_ID,
    CONF_HOUSE_NAME,
    CONF_REGION_ID,
    CONF_REGION_NAME,
    CONF_SCAN_HOURS,
    CONF_STREET_ID,
    CONF_STREET_NAME,
    CONF_TOLERANCE,
    DEFAULT_FORECAST,
    DEFAULT_SCAN_HOURS,
    DEFAULT_TOLERANCE,
    DOMAIN,
    GRID_ON_LOST,
    GRID_ON_PRESENT,
)


def _select(options: list[tuple[Any, str]]) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=[SelectOptionDict(value=str(v), label=lbl) for v, lbl in options],
            mode=SelectSelectorMode.DROPDOWN,
        )
    )


def _preview(items: list[dict], limit: int = 15) -> str:
    names = [x["value"] for x in items[:limit]]
    return ", ".join(names) + (f" … (+{len(items) - limit})" if len(items) > limit else "")


class OutageScheduleFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._regions: list[dict] = []
        self._streets: list[dict] = []
        self._houses: list[dict] = []
        self._d: dict[str, Any] = {}

    @property
    def _api(self) -> YasnoApi:
        return YasnoApi(async_get_clientsession(self.hass))

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlowWithReload:
        return OutageOptionsFlow()

    async def async_step_reconfigure(self, user_input=None) -> ConfigFlowResult:
        return await self.async_step_user()

    # 1. region / grid operator
    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if not self._regions:
            try:
                self._regions = await self._api.regions()
            except YasnoError:
                return self.async_abort(reason="cannot_connect")
        pairs = [
            (f"{r['id']}:{d['id']}", f"{r.get('value')} — {d.get('name')}")
            for r in self._regions
            for d in r.get("dsos", [])
        ]
        if user_input is not None:
            rid, did = (int(x) for x in user_input["region"].split(":"))
            r = next(x for x in self._regions if x["id"] == rid)
            dso = next(x for x in r["dsos"] if x["id"] == did)
            self._d.update({
                CONF_REGION_ID: rid, CONF_REGION_NAME: r.get("value"),
                CONF_DSO_ID: did, CONF_DSO_NAME: dso.get("name"),
            })
            return await self.async_step_street()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required("region", default=pairs[0][0]): _select(pairs)}),
            errors=errors,
        )

    # 2. street search
    async def async_step_street(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None and user_input.get("street_query"):
            try:
                self._streets = await self._api.streets(
                    self._d[CONF_REGION_ID], self._d[CONF_DSO_ID], user_input["street_query"].strip()
                )
            except YasnoError:
                errors["base"] = "cannot_connect"
            else:
                q = user_input["street_query"].strip().casefold()
                exact = [x for x in self._streets if x["value"].casefold() in (q, f"вул. {q}")]
                if not self._streets:
                    errors["street_query"] = "not_found"
                elif len(self._streets) == 1 or len(exact) == 1:
                    s = exact[0] if len(exact) == 1 else self._streets[0]
                    self._d.update({CONF_STREET_ID: s["id"], CONF_STREET_NAME: s["value"]})
                    return await self.async_step_house()
                else:
                    return await self.async_step_street_pick()
        return self.async_show_form(
            step_id="street",
            data_schema=vol.Schema({vol.Required("street_query"): TextSelector()}),
            errors=errors,
        )

    async def async_step_street_pick(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            s = next(x for x in self._streets if str(x["id"]) == user_input["street"])
            self._d.update({CONF_STREET_ID: s["id"], CONF_STREET_NAME: s["value"]})
            return await self.async_step_house()
        opts = [(x["id"], x["value"]) for x in self._streets[:100]]
        return self.async_show_form(
            step_id="street_pick",
            data_schema=vol.Schema({vol.Required("street", default=str(opts[0][0])): _select(opts)}),
            description_placeholders={"count": str(len(self._streets)), "matches": _preview(self._streets)},
        )

    # 3. house search
    async def async_step_house(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None and user_input.get("house_query"):
            try:
                self._houses = await self._api.houses(
                    self._d[CONF_REGION_ID], self._d[CONF_DSO_ID], self._d[CONF_STREET_ID],
                    user_input["house_query"].strip(),
                )
            except YasnoError:
                errors["base"] = "cannot_connect"
            else:
                q = user_input["house_query"].strip().casefold()
                exact = [x for x in self._houses if x["value"].casefold() == q]
                if not self._houses:
                    errors["house_query"] = "house_not_found"
                elif len(self._houses) == 1 or len(exact) == 1:
                    h = exact[0] if len(exact) == 1 else self._houses[0]
                    return await self.async_step_house_pick({"house": str(h["id"])})
                else:
                    return await self.async_step_house_pick()
        return self.async_show_form(
            step_id="house",
            data_schema=vol.Schema({vol.Required("house_query"): TextSelector()}),
            description_placeholders={"street": self._d[CONF_STREET_NAME]},
            errors=errors,
        )

    async def async_step_house_pick(self, user_input=None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            h = next(x for x in self._houses if str(x["id"]) == user_input["house"])
            self._d.update({CONF_HOUSE_ID: h["id"], CONF_HOUSE_NAME: h["value"]})
            try:
                group = await self._api.group(
                    self._d[CONF_REGION_ID], self._d[CONF_DSO_ID],
                    self._d[CONF_STREET_ID], self._d[CONF_HOUSE_ID],
                )
            except YasnoError:
                errors["base"] = "no_group"
            else:
                title = f"{self._d[CONF_STREET_NAME]}, {self._d[CONF_HOUSE_NAME]} (група {group})"
                uid = f"{self._d[CONF_REGION_ID]}|{self._d[CONF_STREET_NAME]}|{self._d[CONF_HOUSE_NAME]}"
                if self.source == "reconfigure":
                    entry = self._get_reconfigure_entry()
                    if uid != entry.unique_id:
                        await self.async_set_unique_id(uid)
                        self._abort_if_unique_id_configured()
                    return self.async_update_reload_and_abort(
                        entry, unique_id=uid, title=title, data=self._d
                    )
                await self.async_set_unique_id(uid)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=title, data=self._d)
        opts = [(x["id"], x["value"]) for x in self._houses[:200]]
        return self.async_show_form(
            step_id="house_pick",
            data_schema=vol.Schema({vol.Required("house", default=str(opts[0][0])): _select(opts)}),
            description_placeholders={
                "count": str(len(self._houses)),
                "street": self._d[CONF_STREET_NAME],
                "matches": _preview(self._houses),
            },
            errors=errors,
        )


class OutageOptionsFlow(OptionsFlowWithReload):
    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            data = {
                CONF_SCAN_HOURS: int(user_input[CONF_SCAN_HOURS]),
                CONF_GRID_ON_MEANS: user_input.get(CONF_GRID_ON_MEANS, GRID_ON_LOST),
                CONF_TOLERANCE: int(user_input.get(CONF_TOLERANCE, DEFAULT_TOLERANCE)),
                CONF_FORECAST: bool(user_input.get(CONF_FORECAST, DEFAULT_FORECAST)),
            }
            if user_input.get(CONF_GRID_ENTITY):
                data[CONF_GRID_ENTITY] = user_input[CONF_GRID_ENTITY]
            return self.async_create_entry(data=data)
        o = self.config_entry.options
        grid_key = (
            vol.Optional(CONF_GRID_ENTITY, description={"suggested_value": o[CONF_GRID_ENTITY]})
            if o.get(CONF_GRID_ENTITY)
            else vol.Optional(CONF_GRID_ENTITY)
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Required(CONF_SCAN_HOURS, default=o.get(CONF_SCAN_HOURS, DEFAULT_SCAN_HOURS)): NumberSelector(
                    NumberSelectorConfig(min=1, max=24, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="h")
                ),
                grid_key: EntitySelector(EntitySelectorConfig(domain="binary_sensor")),
                vol.Required(CONF_GRID_ON_MEANS, default=o.get(CONF_GRID_ON_MEANS, GRID_ON_LOST)): SelectSelector(
                    SelectSelectorConfig(
                        options=[GRID_ON_LOST, GRID_ON_PRESENT],
                        translation_key="grid_on_means",
                        mode=SelectSelectorMode.LIST,
                    )
                ),
                vol.Required(CONF_TOLERANCE, default=o.get(CONF_TOLERANCE, DEFAULT_TOLERANCE)): NumberSelector(
                    NumberSelectorConfig(min=0, max=180, step=5, mode=NumberSelectorMode.BOX, unit_of_measurement="min")
                ),
                vol.Required(CONF_FORECAST, default=o.get(CONF_FORECAST, DEFAULT_FORECAST)): BooleanSelector(),
            }),
        )
