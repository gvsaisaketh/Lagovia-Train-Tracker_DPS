"""Application configuration and constants.

All the tunable values (API endpoint, departure window, rate-limit budget)
live here so they're easy to find and change.
"""

# Base URL for the iRail API. No authentication required.
# iRail now serves its endpoints under a versioned /v1 path; the old unversioned
# URLs (e.g. /stations/) return a 303 redirect to these.
IRAIL_BASE_URL = "https://api.irail.be/v1"

# iRail asks every client to send a descriptive User-Agent so they can get in
# touch if a client misbehaves. See https://docs.irail.be/ "Best practices".
USER_AGENT = "lagovia-train-tracker/1.0 (https://github.com/gvsaisaketh/Lagovia-Train-Tracker_DPS)"

# Minimum length of the search query. Anything shorter is rejected with a 400.
MIN_QUERY_LENGTH = 3

# Only return departures scheduled within this many minutes from "now".
DEPARTURE_WINDOW_MINUTES = 15

# How long (seconds) to cache the full station list in memory. The list is
# essentially static, so we avoid re-downloading ~700 stations on every request.
STATIONS_CACHE_TTL_SECONDS = 24 * 60 * 60  # 24 hours

# iRail allows ~3 requests/second per IP. A broad query (e.g. "Bru") matches
# several stations, each needing its own liveboard call. We cap how many of
# those calls run at once so we stay polite and avoid HTTP 429 responses.
MAX_CONCURRENT_LIVEBOARD_REQUESTS = 3

# Per-request timeout (seconds) for calls to iRail.
HTTP_TIMEOUT_SECONDS = 10.0
