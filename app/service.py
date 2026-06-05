"""Core logic, kept independent of FastAPI so it is easy to unit-test.

The public entry point is `get_departures(...)`; everything else is a small
single-purpose helper.
"""

import asyncio
from datetime import datetime, timezone

import httpx

from . import irail_client
from .config import (
    DEPARTURE_WINDOW_MINUTES,
    MAX_CONCURRENT_LIVEBOARD_REQUESTS,
)
from .models import Departure, DeparturesResponse, StationDepartures


def match_stations(stations: list[dict], query: str) -> list[dict]:
    """Return every station whose name contains `query` (case-insensitive).

    We match against both `name` (localized) and `standardname` (canonical) so
    that searching either the English or the Dutch spelling works. Every match
    is returned (no cap); the liveboard fan-out in `get_departures` is throttled
    via a semaphore instead, which stays within iRail's rate limit without
    dropping any station.
    """
    q = query.casefold().strip()
    matches = []
    for station in stations:
        names = [station.get("name", ""), station.get("standardname", "")]
        if any(q in n.casefold() for n in names if n):
            matches.append(station)
    return matches


def format_departure(raw: dict, now_ts: float, window_seconds: int) -> Departure | None:
    """Convert one raw iRail departure into our `Departure`, or None if it
    falls outside the [now, now + window] scheduled-time window.

    iRail quirks to be aware of:
      * `time` is the SCHEDULED departure as a Unix timestamp.
      * `delay` is in SECONDS, so we divide by 60 to report minutes.
      * the `station` field is the DESTINATION of the train.
    """
    try:
        scheduled_ts = int(raw["time"])
    except (KeyError, ValueError, TypeError):
        return None

    # Filter on scheduled time: keep trains scheduled between now and now+window.
    if not (now_ts <= scheduled_ts <= now_ts + window_seconds):
        return None

    delay_seconds = int(raw.get("delay", 0) or 0)
    vehicle_info = raw.get("vehicleinfo") or {}
    train_number = vehicle_info.get("shortname") or str(raw.get("vehicle", "")).replace("BE.NMBS.", "")

    platform_info = raw.get("platforminfo") or {}
    platform = platform_info.get("name") or (str(raw["platform"]) if raw.get("platform") else None)

    return Departure(
        train=train_number,
        destination=raw.get("station", "Unknown"),
        scheduled_departure=datetime.fromtimestamp(scheduled_ts, tz=timezone.utc).isoformat(),
        delay_minutes=round(delay_seconds / 60),
        canceled=bool(int(raw.get("canceled", 0) or 0)),
        platform=platform,
    )


async def _fetch_station_departures(
    client: httpx.AsyncClient,
    station: dict,
    now_ts: float,
    window_seconds: int,
    semaphore: asyncio.Semaphore,
) -> StationDepartures | None:
    """Fetch + filter one station's departures. Returns None if the station has
    no departures in the window, or if its liveboard call fails (one flaky
    station shouldn't sink the whole response)."""
    async with semaphore:  # caps concurrency to respect iRail's rate limit
        try:
            raw_departures = await irail_client.get_liveboard(client, station["id"])
        except irail_client.IRailError:
            return None

    formatted = [
        d for d in (format_departure(r, now_ts, window_seconds) for r in raw_departures)
        if d is not None
    ]
    if not formatted:
        return None

    formatted.sort(key=lambda d: d.scheduled_departure)
    return StationDepartures(
        station_id=station["id"],
        station_name=station.get("standardname") or station.get("name", ""),
        departures=formatted,
    )


async def get_departures(client: httpx.AsyncClient, query: str) -> DeparturesResponse:
    """Top-level use case: substring -> grouped upcoming departures.

    Caller is responsible for validating the query length first.
    """
    stations = await irail_client.get_all_stations(client)
    matched = match_stations(stations, query)

    now_ts = datetime.now(tz=timezone.utc).timestamp()
    window_seconds = DEPARTURE_WINDOW_MINUTES * 60
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_LIVEBOARD_REQUESTS)

    tasks = [
        _fetch_station_departures(client, s, now_ts, window_seconds, semaphore)
        for s in matched
    ]
    results = [r for r in await asyncio.gather(*tasks) if r is not None]
    results.sort(key=lambda r: r.station_name)

    return DeparturesResponse(
        query=query,
        generated_at=datetime.now(tz=timezone.utc).isoformat(),
        window_minutes=DEPARTURE_WINDOW_MINUTES,
        station_count=len(results),
        departure_count=sum(len(r.departures) for r in results),
        results=results,
    )
