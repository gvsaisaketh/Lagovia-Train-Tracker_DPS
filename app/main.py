"""FastAPI application exposing GET /departures?q=...

A thin HTTP layer: validate input, call the service, translate errors into
HTTP responses. The real logic lives in service.py.
"""

from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse

from . import service
from .config import MIN_QUERY_LENGTH
from .irail_client import IRailError
from .models import DeparturesResponse, ErrorResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create one shared AsyncClient for the whole app (connection reuse) and
    close it cleanly on shutdown."""
    app.state.http_client = httpx.AsyncClient(follow_redirects=True)
    yield
    await app.state.http_client.aclose()


app = FastAPI(
    title="Lagovia Train Tracker",
    description="Upcoming train departures for any station matching a search substring.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get(
    "/departures",
    response_model=DeparturesResponse,
    responses={
        400: {"model": ErrorResponse, "description": "Query too short."},
        502: {"model": ErrorResponse, "description": "Upstream iRail API failure."},
    },
)
async def departures(
    q: str = Query(..., description="Part of a station name to search for, e.g. 'Bru'."),
):
    """Return upcoming departures (next 15 min) for every station whose name
    contains `q`, grouped by station."""
    # 1. Input contract: queries shorter than MIN_QUERY_LENGTH are rejected.
    if len(q.strip()) < MIN_QUERY_LENGTH:
        return JSONResponse(
            status_code=400,
            content=ErrorResponse(
                error="query_too_short",
                message=f"Query must be at least {MIN_QUERY_LENGTH} characters long.",
            ).model_dump(),
        )

    # 2. Happy path, with a clean failure if iRail itself is unreachable.
    try:
        result = await service.get_departures(app.state.http_client, q.strip())
    except IRailError as exc:
        return JSONResponse(
            status_code=502,
            content=ErrorResponse(
                error="upstream_error",
                message=f"Could not retrieve data from iRail: {exc}",
            ).model_dump(),
        )

    return result


@app.get("/health")
async def health():
    """Trivial liveness check."""
    return {"status": "ok"}
