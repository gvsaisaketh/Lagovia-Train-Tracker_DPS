"""Response models defining the API contract.

Using Pydantic models instead of hand-built dicts keeps the response shape in
one place, lets FastAPI generate the OpenAPI docs at /docs, and validates
responses before they go out.
"""

from pydantic import BaseModel, Field


class Departure(BaseModel):
    """A single upcoming train departure."""

    train: str = Field(..., description="Train number, e.g. 'IC3033'.")
    destination: str = Field(..., description="Name of the destination station.")
    scheduled_departure: str = Field(
        ..., description="Scheduled departure time, ISO 8601 with timezone."
    )
    delay_minutes: int = Field(
        ..., description="Current delay in whole minutes (0 if on time)."
    )
    canceled: bool = Field(..., description="Whether this departure is canceled.")
    platform: str | None = Field(
        None, description="Platform if known, otherwise null."
    )


class StationDepartures(BaseModel):
    """All matching departures grouped under one station."""

    station_id: str = Field(..., description="iRail station id, e.g. 'BE.NMBS.008814001'.")
    station_name: str = Field(..., description="Human-readable station name.")
    departures: list[Departure] = Field(
        ..., description="Departures within the window, sorted by scheduled time."
    )


class DeparturesResponse(BaseModel):
    """Top-level success response for GET /departures."""

    query: str = Field(..., description="The search substring that was used.")
    generated_at: str = Field(..., description="Server time the response was built (ISO 8601).")
    window_minutes: int = Field(..., description="Size of the departure window in minutes.")
    station_count: int = Field(..., description="Number of stations with at least one departure.")
    departure_count: int = Field(..., description="Total number of departures returned.")
    results: list[StationDepartures] = Field(..., description="Departures grouped per station.")


class ErrorResponse(BaseModel):
    """Returned for invalid input (HTTP 400) or upstream failures (HTTP 502)."""

    error: str = Field(..., description="Machine-readable error code.")
    message: str = Field(..., description="Human-readable explanation.")
