"""Thin client around the two iRail endpoints we need.

This module's job is to talk to iRail and hand back plain Python dicts/lists,
smoothing over two well-known iRail quirks:

  1. Lists that collapse to a single object. When a station has exactly one
     departure, iRail returns `departure` as an object, not a 1-element array.
     The same can happen with the station list. We always coerce to a list.

  2. Missing keys. A station with no upcoming departures may omit the
     `departure` key entirely. We treat that as an empty list.

Keeping this normalization here means the rest of the app can assume clean,
predictable data.
"""

import time
from typing import Any

import httpx

from .config import (
    HTTP_TIMEOUT_SECONDS,
    IRAIL_BASE_URL,
    STATIONS_CACHE_TTL_SECONDS,
    USER_AGENT,
)


class IRailError(Exception):
    """Raised when iRail is unreachable or returns an unexpected response."""


def _as_list(value: Any) -> list:
    """Coerce iRail's 'maybe an object, maybe a list, maybe missing' into a list."""
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


# --- Simple in-memory cache for the (near-static) station list ---------------
_stations_cache: dict[str, Any] = {"data": None, "fetched_at": 0.0}


async def get_all_stations(client: httpx.AsyncClient) -> list[dict]:
    """Return the full list of stations, cached in memory for a day.

    Each station dict contains at least: id, name, standardname.
    """
    now = time.monotonic()
    cached = _stations_cache["data"]
    if cached is not None and (now - _stations_cache["fetched_at"]) < STATIONS_CACHE_TTL_SECONDS:
        return cached

    try:
        resp = await client.get(
            f"{IRAIL_BASE_URL}/stations",
            params={"format": "json", "lang": "en"},
            headers={"User-Agent": USER_AGENT},
            timeout=HTTP_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        payload = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise IRailError(f"Failed to fetch stations: {exc}") from exc

    stations = _as_list(payload.get("station"))
    _stations_cache["data"] = stations
    _stations_cache["fetched_at"] = now
    return stations


async def get_liveboard(client: httpx.AsyncClient, station_id: str) -> list[dict]:
    """Return the raw departure dicts for one station id.

    Returns an empty list if the station currently has no departures. Raises
    IRailError on network/parse failure so the caller can decide how to react.
    """
    try:
        resp = await client.get(
            f"{IRAIL_BASE_URL}/liveboard",
            params={
                "id": station_id,
                "arrdep": "departure",
                "format": "json",
                "lang": "en",
                "alerts": "false",
            },
            headers={"User-Agent": USER_AGENT},
            timeout=HTTP_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        payload = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise IRailError(f"Failed to fetch liveboard for {station_id}: {exc}") from exc

    departures_obj = payload.get("departures") or {}
    return _as_list(departures_obj.get("departure"))
