# Lagovia Train Tracker - Track A (Backend)

A single HTTP endpoint that takes part of a station name and returns the upcoming departures (next 15 minutes) from every station whose name contains that text. The data comes from the free, open [iRail API](https://docs.irail.be/).

## Quick start

Requires Python 3.10+.

```bash
# 1. Clone and enter the repo
git clone https://github.com/gvsaisaketh/Lagovia-Train-Tracker_DPS.git
cd Lagovia-Train-Tracker_DPS

# 2. (Recommended) create a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the server
uvicorn app.main:app --reload
```

The API is now at `http://127.0.0.1:8000`. Interactive docs (auto-generated from the response models) are at `http://127.0.0.1:8000/docs`.

### Try it

```bash
curl "http://127.0.0.1:8000/departures?q=Bru"
curl "http://127.0.0.1:8000/departures?q=br"     # too short -> 400
```

### Run the tests

```bash
pytest
```

The tests mock iRail, so they run fully offline.

## API contract

### `GET /departures?q=<substring>`

| Param | Type   | Required | Notes                                   |
|-------|--------|----------|-----------------------------------------|
| `q`   | string | yes      | At least 3 characters after trimming.   |

**200 - success**

```json
{
  "query": "Bru",
  "generated_at": "2026-06-01T12:34:56.000000+00:00",
  "window_minutes": 15,
  "station_count": 2,
  "departure_count": 3,
  "results": [
    {
      "station_id": "BE.NMBS.008813003",
      "station_name": "Brussel-Centraal",
      "departures": [
        {
          "train": "IC2208",
          "destination": "Brugge",
          "scheduled_departure": "2026-06-01T12:42:00+00:00",
          "delay_minutes": 6,
          "canceled": false,
          "platform": null
        }
      ]
    },
    {
      "station_id": "BE.NMBS.008814001",
      "station_name": "Brussel-Zuid",
      "departures": [
        {
          "train": "IC3033",
          "destination": "Antwerpen-Centraal",
          "scheduled_departure": "2026-06-01T12:40:00+00:00",
          "delay_minutes": 3,
          "canceled": false,
          "platform": "4"
        },
        {
          "train": "IC1832",
          "destination": "Gent-Sint-Pieters",
          "scheduled_departure": "2026-06-01T12:45:00+00:00",
          "delay_minutes": 0,
          "canceled": false,
          "platform": "12"
        }
      ]
    }
  ]
}
```

A query that matches no stations, or matches stations with nothing leaving in the window, is not an error. It returns `200` with `station_count: 0` and an empty `results` array.

**400 - query too short** (the input contract)

```json
{ "error": "query_too_short", "message": "Query must be at least 3 characters long." }
```

**502 - upstream failure** (iRail is unreachable, times out, or returns something I can't parse)

```json
{ "error": "upstream_error", "message": "Could not retrieve data from iRail: ..." }
```

### `GET /health`

Returns `{ "status": "ok" }`. A simple liveness check.

## How it works

iRail has no "search stations by name" endpoint, so it takes two steps:

1. **Match stations:** Grab the full station list once from `/stations/` (kept in memory for 24h since it barely changes) and filter it locally. The match is case-insensitive and checks both the localized `name` and the canonical `standardname`.
2. **Fetch departures:** For each matching station, call `/liveboard/?id=...`, keep the departures scheduled in the next 15 minutes, reshape them, and group them by station.

## Decisions & trade-offs

- **FastAPI + httpx:** There were two backend options to pick from, Node/Express or Python/FastAPI, and I went with FastAPI. Both are async, so either one could handle the multiple station calls without trouble. That wasn't what decided it. The main reason is that I'm stronger in Python, so I could spend my time on the actual logic instead of the setup. FastAPI also checks the incoming and outgoing data for me and builds an interactive API page at /docs on its own, both of which I'd have to set up by hand in Express. I used httpx for the outgoing calls to iRail since it fits naturally with FastAPI.
- **Filtering on scheduled time, not delayed time:** The task says "departures scheduled within the next 15 minutes," so I apply the window to the scheduled time (`now <= time <= now + 15min`). A train scheduled 20 minutes out but running early is still left out. That's how I read the requirement, and it's easy to switch if the intent is "actually leaving in the next 15 minutes."
- **Delay in whole minutes:** iRail gives delay in seconds, so I divide by 60 and round.
- **Concurrency capped at 3:** iRail allows about 3 requests per second per IP and returns `429` if you go over. A broad query needs one liveboard call per matching station, so I use a semaphore to run at most 3 at a time. Every matching station is still queried. The calls are just throttled, so a broad search takes a bit longer rather than risking a `429`.
- **One bad station doesn't sink the request:** If a station's liveboard call fails, I drop that station from the results instead of failing everything.
- **Station list cached in memory:** Simple and good enough for one process. See the limitations for the multi-process caveat.

## Known limitations

- **Broad queries can be slow:** A generic search matches many stations, and each one needs its own liveboard call. I return every matching station rather than capping the list, but those calls are throttled to 3 at a time to respect iRail's rate limit, so a very broad search takes longer. For the size of the Belgian network this stays reasonable; a production version might add pagination or a server-side timeout.
- **The cache is per-process:** With multiple workers, each one keeps its own station cache. That's fine here; a shared cache like Redis would be the next step if this needed to scale out.
- **No retry on 429:** If iRail rate-limits a call, that station just gets dropped. A production version would back off and retry.

## Time spent

About **5 days**, on and off. Most of the early time went into reading the iRail docs and pinning down the response shapes before writing much code. The rest was building the match/fetch/filter/group flow, then the tests and this README.

## AI usage

See [`AI_USAGE.md`](./AI_USAGE.md).
