"""Tests that run fully offline by mocking the iRail client.

Covers substring matching, the 15-minute window, seconds->minutes delay
conversion, and the short-query error contract.
"""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import irail_client, service
from app.main import app

# --- Fixtures: fake iRail data ----------------------------------------------

STATIONS = [
    {"id": "BE.NMBS.001", "name": "Brussels-Central", "standardname": "Brussel-Centraal"},
    {"id": "BE.NMBS.002", "name": "Brussels-South", "standardname": "Brussel-Zuid"},
    {"id": "BE.NMBS.003", "name": "Ghent-Sint-Pieters", "standardname": "Gent-Sint-Pieters"},
]


def _raw_departure(minutes_from_now: int, delay_seconds: int = 0, vehicle="IC3033"):
    ts = int(datetime.now(tz=timezone.utc).timestamp()) + minutes_from_now * 60
    return {
        "time": str(ts),
        "delay": str(delay_seconds),
        "station": "Antwerpen-Centraal",
        "vehicle": f"BE.NMBS.{vehicle}",
        "vehicleinfo": {"shortname": vehicle},
        "platform": "4",
        "platforminfo": {"name": "4"},
        "canceled": "0",
    }


# --- Pure-logic tests --------------------------------------------------------

def test_match_stations_is_case_insensitive_and_substring():
    matched = service.match_stations(STATIONS, "bru")
    ids = {s["id"] for s in matched}
    assert ids == {"BE.NMBS.001", "BE.NMBS.002"}


def test_match_stations_matches_standardname_too():
    # "gent" only appears in standardname, not the English name.
    matched = service.match_stations(STATIONS, "gent")
    assert [s["id"] for s in matched] == ["BE.NMBS.003"]


def test_format_departure_inside_window():
    dep = service.format_departure(_raw_departure(5, delay_seconds=180), now_ts=_now(), window_seconds=900)
    assert dep is not None
    assert dep.train == "IC3033"
    assert dep.destination == "Antwerpen-Centraal"
    assert dep.delay_minutes == 3  # 180s -> 3 min
    assert dep.canceled is False


def test_format_departure_outside_window_returns_none():
    # Scheduled 30 minutes out, window is 15 -> excluded.
    assert service.format_departure(_raw_departure(30), now_ts=_now(), window_seconds=900) is None


def test_format_departure_in_past_returns_none():
    assert service.format_departure(_raw_departure(-5), now_ts=_now(), window_seconds=900) is None


def _now() -> float:
    return datetime.now(tz=timezone.utc).timestamp()


# --- Endpoint tests (iRail mocked) -------------------------------------------

@pytest.fixture
def client(monkeypatch):
    async def fake_get_all_stations(_client):
        return STATIONS

    async def fake_get_liveboard(_client, station_id):
        # Brussels stations have one in-window and one out-of-window departure.
        if station_id in ("BE.NMBS.001", "BE.NMBS.002"):
            return [_raw_departure(5, delay_seconds=120), _raw_departure(40)]
        return []

    monkeypatch.setattr(irail_client, "get_all_stations", fake_get_all_stations)
    monkeypatch.setattr(irail_client, "get_liveboard", fake_get_liveboard)
    with TestClient(app) as c:
        yield c


def test_short_query_returns_400(client):
    resp = client.get("/departures", params={"q": "br"})
    assert resp.status_code == 400
    assert resp.json()["error"] == "query_too_short"


def test_valid_query_groups_by_station(client):
    resp = client.get("/departures", params={"q": "bru"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["station_count"] == 2          # two Brussels stations
    assert body["departure_count"] == 2        # one in-window departure each
    first = body["results"][0]
    assert first["departures"][0]["delay_minutes"] == 2
    # The 40-minute-out departure must have been filtered away.
    assert all(len(r["departures"]) == 1 for r in body["results"])


def test_query_with_no_matches_is_empty_not_error(client):
    resp = client.get("/departures", params={"q": "xyz"})
    assert resp.status_code == 200
    assert resp.json()["station_count"] == 0
