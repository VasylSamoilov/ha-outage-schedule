"""Minimal client for the public Yasno outage API."""
from __future__ import annotations

from typing import Any

import aiohttp

from .const import (
    GROUP_URL,
    HOUSES_URL,
    PLANNED_URL,
    PROBABLE_URL,
    REGIONS_URL,
    STREETS_URL,
)


class YasnoError(Exception):
    """API failure."""


class YasnoApi:
    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._s = session

    async def _get(self, url: str, params: dict[str, Any] | None = None) -> Any:
        try:
            async with self._s.get(
                url, params=params, timeout=aiohttp.ClientTimeout(total=20)
            ) as r:
                if r.status != 200:
                    raise YasnoError(f"HTTP {r.status} for {url}")
                return await r.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise YasnoError(str(err)) from err

    async def regions(self) -> list[dict]:
        data = await self._get(REGIONS_URL)
        if not isinstance(data, list):
            raise YasnoError("bad regions response")
        return data

    async def streets(self, region_id: int, dso_id: int, query: str) -> list[dict]:
        data = await self._get(
            STREETS_URL, {"regionId": region_id, "dsoId": dso_id, "query": query}
        )
        return data if isinstance(data, list) else []

    async def houses(
        self, region_id: int, dso_id: int, street_id: int, query: str
    ) -> list[dict]:
        data = await self._get(
            HOUSES_URL,
            {"regionId": region_id, "dsoId": dso_id, "streetId": street_id, "query": query},
        )
        return data if isinstance(data, list) else []

    async def group(
        self, region_id: int, dso_id: int, street_id: int, house_id: int
    ) -> str:
        data = await self._get(
            GROUP_URL,
            {"regionId": region_id, "dsoId": dso_id, "streetId": street_id, "houseId": house_id},
        )
        if not isinstance(data, dict) or "group" not in data:
            raise YasnoError("bad group response")
        sub = data.get("subgroup")
        return f"{data['group']}.{sub}" if sub is not None else str(data["group"])

    async def planned(self, region_id: int, dso_id: int) -> dict:
        data = await self._get(PLANNED_URL.format(region_id=region_id, dso_id=dso_id))
        if not isinstance(data, dict):
            raise YasnoError("bad schedule response")
        return data

    async def probable(self, region_id: int, dso_id: int) -> dict:
        """Weekly forecast: {region: {dsos: {dso: {groups: {g: {slots: {weekday: [...]}}}}}}}."""
        data = await self._get(PROBABLE_URL, {"regionId": region_id, "dsoId": dso_id})
        if not isinstance(data, dict):
            raise YasnoError("bad forecast response")
        return data
