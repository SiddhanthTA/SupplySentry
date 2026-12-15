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
    """Collect locations independently and return a batch summary."""
    if not locations:
        raise ValueError("At least one marine location is required")
    if not 1 <= forecast_days <= 16:
        raise ValueError("forecast_days must be between 1 and 16")

    ids = [location.location_id for location in locations]
    if any(not isinstance(item, str) or not item.strip() for item in ids):
        raise ValueError("Every location must have a non-empty location_id")
    if len(ids) != len(set(ids)):
        raise ValueError("location_id values must be unique within a batch")

    results: list[dict[str, Any]] = []
    for location in locations:
        base = {
            "location_id": location.location_id,
            "name": location.name,
            "requested_latitude": location.latitude,
            "requested_longitude": location.longitude,
        }
        try:
            collection = collect_marine_location(
                session, client, location.latitude, location.longitude,
                forecast_days=forecast_days, variables=variables,
            )
            collection_status = collection.pop("collection_status", "succeeded")
            results.append({
                **base,
                "status": "partial" if collection_status == "partial" else "succeeded",
                **collection,
                "collection_status": collection_status,
            })
        except Exception as exc:
            results.append({
                **base,
                "status": "failed",
                "error": f"{type(exc).__name__}: {exc}",
            })

    succeeded = sum(item["status"] == "succeeded" for item in results)
    partial = sum(item["status"] == "partial" for item in results)
    failed = sum(item["status"] == "failed" for item in results)
    status = "failed" if failed == len(results) else (
        "partial" if failed or partial else "succeeded"
    )

    return {
        "status": status,
        "locations_total": len(results),
        "locations_succeeded": succeeded,
        "locations_partial": partial,
        "locations_failed": failed,
        "measurements_processed": sum(
            int(item.get("measurements_fetched", 0)) for item in results
        ),
        "results": results,
    }
