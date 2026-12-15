"""Build a detailed, JSON-serialisable report for a live marine batch."""
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    CollectionRun,
    MarineForecastMeasurement,
    MarineForecastSnapshot,
)


def build_location_report(
    session: Session,
    collection_result: dict[str, Any],
) -> dict[str, Any]:
    """Enrich one successful batch result with persisted audit and quality data."""
    if collection_result.get("status") not in {"succeeded", "partial"}:
        return dict(collection_result)

    run_id = collection_result.get("collection_run_id")
    run = session.get(CollectionRun, run_id)
    if run is None:
        raise LookupError(f"Collection run {run_id} was not found after collection")

    latitude = collection_result["requested_latitude"]
    longitude = collection_result["requested_longitude"]
    snapshot = session.scalar(
        select(MarineForecastSnapshot)
        .where(
            MarineForecastSnapshot.requested_latitude == latitude,
            MarineForecastSnapshot.requested_longitude == longitude,
        )
        .order_by(MarineForecastSnapshot.last_seen_at.desc())
        .limit(1)
    )

    report = {
        **collection_result,
        "collection_run": {
            "id": run.id,
            "status": run.status,
            "records_fetched": run.records_fetched,
            "records_inserted": run.records_inserted,
            "records_unchanged": run.records_unchanged,
            "error_message": run.error_message,
        },
    }
    if snapshot is None:
        report["database_verification"] = {"snapshot_found": False}
        return report

    variable_rows = session.execute(
        select(
            MarineForecastMeasurement.variable,
            func.count(MarineForecastMeasurement.id),
            func.count(MarineForecastMeasurement.value),
        )
        .where(MarineForecastMeasurement.snapshot_id == snapshot.id)
        .group_by(MarineForecastMeasurement.variable)
        .order_by(MarineForecastMeasurement.variable)
    ).all()

    variable_counts = {
        variable: {
            "stored_rows": int(row_count),
            "non_null_values": int(non_null_count),
            "null_values": int(row_count - non_null_count),
        }
        for variable, row_count, non_null_count in variable_rows
    }
    report["database_verification"] = {
        "snapshot_found": True,
        "snapshot_id": snapshot.id,
        "seen_count": snapshot.seen_count,
        "requested_coordinates": {
            "latitude": snapshot.requested_latitude,
            "longitude": snapshot.requested_longitude,
        },
        "returned_grid_coordinates": {
            "latitude": snapshot.returned_latitude,
            "longitude": snapshot.returned_longitude,
        },
        "forecast_days": snapshot.request_parameters.get("forecast_days"),
        "total_measurement_rows": sum(
            item["stored_rows"] for item in variable_counts.values()
        ),
        "variables": variable_counts,
        "source_quality": snapshot.quality,
    }
    return report


def build_batch_report(
    session: Session,
    batch_result: dict[str, Any],
    *,
    started_at: datetime,
    finished_at: datetime,
) -> dict[str, Any]:
    """Create a complete batch report with persisted counts and completeness."""
    if started_at.tzinfo is None or finished_at.tzinfo is None:
        raise ValueError("Batch report timestamps must be timezone-aware")
    if finished_at < started_at:
        raise ValueError("finished_at cannot be earlier than started_at")

    locations = [
        build_location_report(session, item)
        for item in batch_result["results"]
    ]
    variable_totals: dict[str, dict[str, int]] = {}
    for location in locations:
        verification = location.get("database_verification", {})
        for variable, counts in verification.get("variables", {}).items():
            totals = variable_totals.setdefault(
                variable, {"stored_rows": 0, "non_null_values": 0, "null_values": 0}
            )
            for key in totals:
                totals[key] += counts[key]

    completeness = {
        variable: {
            **counts,
            "completeness_percent": round(
                100 * counts["non_null_values"] / counts["stored_rows"], 2
            ) if counts["stored_rows"] else None,
        }
        for variable, counts in sorted(variable_totals.items())
    }
    return {
        "report_type": "open_meteo_marine_corridor_batch",
        "generated_at": datetime.now(UTC).isoformat(),
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "duration_seconds": round((finished_at - started_at).total_seconds(), 3),
        "batch_status": batch_result["status"],
        "locations_total": batch_result["locations_total"],
        "locations_succeeded": batch_result["locations_succeeded"],
        "locations_partial": batch_result.get("locations_partial", 0),
        "locations_failed": batch_result["locations_failed"],
        "measurements_processed": batch_result["measurements_processed"],
        "persisted_measurement_rows": sum(
            item.get("database_verification", {}).get("total_measurement_rows", 0)
            for item in locations
        ),
        "variable_completeness": completeness,
        "locations": locations,
        "interpretation_boundary": (
            "Forecast measurements are environmental context, not vessel positions, "
            "navigational advice, safety determinations, or shipment-delay predictions."
        ),
    }
