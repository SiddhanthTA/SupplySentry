"""Sequential batch orchestration for configured marine sample locations.

Each location is collected and audited independently. This layer coordinates
retrieval only; it does not interpret marine conditions or score risk.
"""
from dataclasses import dataclass
from typing import Any, Sequence

from sqlalchemy.orm import Session

from app.connectors.open_meteo.client import DEFAULT_VARIABLES, OpenMeteoMarineClient
from app.services.open_meteo_collection import collect_marine_location


@dataclass(frozen=True, slots=True)
class MarineLocation:
    """A named point to collect from the marine forecast source."""

    location_id: str
    name: str
    latitude: float
    longitude: float


def collect_marine_locations(
    session: Session,
    client: OpenMeteoMarineClient,
    locations: Sequence[MarineLocation],
    *,
    forecast_days: int = 8,
    variables: tuple[str, ...] = DEFAULT_VARIABLES,
) -> dict[str, Any]:
    """Collect a sequence of locations independently and return a batch summary.

    Calls are deliberately sequential to keep request volume predictable.
    A failed location is recorded and does not stop later locations.
    Individual collection audit rows are committed by collect_marine_location.
    """
    if not locations:
        raise ValueError("At least one marine location is required")

    ids = [location.location_id for location in locations]
    if any(not isinstance(item, str) or not item.strip() for item in ids):
        raise ValueError("Every location must have a non-empty location_id")
    if len(ids) != len(set(ids)):
        raise ValueError("location_id values must be unique within a batch")

    results: list[dict[str, Any]] = []
    for location in locations:
        try:
            collection = collect_marine_location(
                session,
                client,
                location.latitude,
                location.longitude,
                forecast_days=forecast_days,
                variables=variables,
            )
            results.append(
                {
                    "location_id": location.location_id,
                    "name": location.name,
                    "status": "succeeded",
                    **collection,
                }
            )
        except Exception as exc:
            results.append(
                {
                    "location_id": location.location_id,
                    "name": location.name,
                    "status": "failed",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )

    succeeded = sum(item["status"] == "succeeded" for item in results)
    failed = len(results) - succeeded
    if failed == 0:
        status = "succeeded"
    elif succeeded == 0:
        status = "failed"
    else:
        status = "partial"

    return {
        "status": status,
        "locations_total": len(results),
        "locations_succeeded": succeeded,
        "locations_failed": failed,
        "measurements_processed": sum(
            int(item.get("measurements_fetched", 0)) for item in results
        ),
        "results": results,
    }
