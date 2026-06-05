# AI Usage Report

I used AI on this project. Here's where it helped and where I made the calls myself.

## Tools used

- **Claude Code** was the only AI tool I used. At the start I used it to get my head around the iRail API: what endpoints exist, what the JSON actually looks like, and the few details that mattered most (that `delay` comes back in seconds, that `time` is the scheduled departure, and that a departure's `station` is where the train is going, not where it's leaving from). From there I used it to set up the FastAPI project, draft the station-matching and filtering code, write the tests, and go back and forth on the README. I also leaned on it to run the tests and check the code against the docs as I went.

## Conversation links

I don't have public links to share. Most of the work was inside Claude Code in my editor, not a web chat with a shareable URL.

## Prompts / plan

The rough plan I worked from:

1. Read the iRail docs and pin down the real endpoints and response shapes before writing anything.
2. Build Track A: one `GET /departures?q=` endpoint in FastAPI.
3. Handle the requirements: reject queries under 3 characters with a clear error, only return departures in the next 15 minutes, and document the JSON shape.
4. iRail has no "search stations by name" endpoint, so pull the full station list from `/stations/` and filter it locally, then call `/liveboard/` once per matching station, convert the delay from seconds to minutes, and group by station.
5. Add tests that mock iRail so they run offline, and write up the decisions and limitations.

## What I accepted, rewrote, rejected

- **Accepted as-is:** the helper that normalizes iRail's responses (`_as_list`, which deals with iRail returning a single object instead of a one-item list) and the Pydantic models. Both did what I wanted and I understood them.
- **Rewrote / adjusted:** I set the config values myself based on what made sense: the concurrency limit to stay under iRail's ~3 requests/second, and treating the 15-minute window as applying to the scheduled time. I also changed the response shape to include the summary counts (`station_count`, `departure_count`) and to group departures under each station instead of returning one flat list.
- **Rejected:** I kept the scope to the single endpoint the task asks for and didn't pile on extra features around it. I also chose not to cache the liveboard responses, since those are real-time and change constantly; only the near-static station list is cached.
