"""Audit persisted Open-Meteo snapshots against their source payloads."""
from datetime import UTC, datetime
from typing import Any, Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.connectors.open_meteo.normalizer import _utc_datetime
from app.models import MarineForecastMeasurement, MarineForecastSnapshot


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def verify_snapshot_integrity(
    session: Session, snapshot: MarineForecastSnapshot,
) -> dict[str, Any]:
    """Check one snapshot's structure, row counts, nulls, coordinates and payload fidelity."""
    rows = list(session.scalars(
        select(MarineForecastMeasurement)
        .where(MarineForecastMeasurement.snapshot_id == snapshot.id)
        .order_by(MarineForecastMeasurement.valid_at, MarineForecastMeasurement.variable)
    ))
    hourly = snapshot.raw_payload.get("hourly", {})
    units = snapshot.raw_payload.get("hourly_units", {})
    raw_times = hourly.get("time", []) if isinstance(hourly, dict) else []
    variables_raw = snapshot.request_parameters.get("hourly", "")
    variables = variables_raw.split(",") if isinstance(variables_raw, str) else []
    issues: list[str] = []

    expected_cells: dict[tuple[datetime, str], tuple[float | None, str]] = {}
    try:
        parsed_times = [_utc_datetime(item) for item in raw_times]
        if len(parsed_times) != len(set(parsed_times)):
            issues.append("source_payload_has_duplicate_timestamps")
        if parsed_times != sorted(parsed_times):
            issues.append("source_payload_timestamps_not_sorted")
        for variable in variables:
            values = hourly.get(variable)
            unit = units.get(variable)
            if not isinstance(values, list) or len(values) != len(parsed_times):
                issues.append(f"source_payload_array_misaligned:{variable}")
                continue
            if not isinstance(unit, str):
                issues.append(f"source_payload_unit_missing:{variable}")
                continue
            for valid_at, value in zip(parsed_times, values, strict=True):
                expected_cells[(valid_at, variable)] = (
                    None if value is None else float(value), unit
                )
    except (TypeError, ValueError, AttributeError):
        issues.append("source_payload_timestamp_or_value_invalid")

    actual_cells: dict[tuple[datetime, str], tuple[float | None, str]] = {}
    duplicate_groups = session.execute(
        select(
            MarineForecastMeasurement.valid_at,
            MarineForecastMeasurement.variable,
            func.count(MarineForecastMeasurement.id),
        )
        .where(MarineForecastMeasurement.snapshot_id == snapshot.id)
        .group_by(
            MarineForecastMeasurement.valid_at,
            MarineForecastMeasurement.variable,
        )
        .having(func.count(MarineForecastMeasurement.id) > 1)
    ).all()
    if duplicate_groups:
        issues.append("duplicate_measurement_keys")

    for row in rows:
        key = (_utc(row.valid_at), row.variable)
        if key in actual_cells:
            issues.append("duplicate_measurement_keys")
        actual_cells[key] = (row.value, row.unit)

    missing_keys = set(expected_cells) - set(actual_cells)
    unexpected_keys = set(actual_cells) - set(expected_cells)
    if missing_keys:
        issues.append("measurements_missing_from_database")
    if unexpected_keys:
        issues.append("database_contains_unexpected_measurements")

    mismatched_values = 0
    mismatched_units = 0
    for key in set(expected_cells) & set(actual_cells):
        expected_value, expected_unit = expected_cells[key]
        actual_value, actual_unit = actual_cells[key]
        if expected_value != actual_value:
            mismatched_values += 1
        if expected_unit != actual_unit:
            mismatched_units += 1
    if mismatched_values:
        issues.append("measurement_values_do_not_match_source_payload")
    if mismatched_units:
        issues.append("measurement_units_do_not_match_source_payload")

    if not -90 <= snapshot.requested_latitude <= 90 or not -180 <= snapshot.requested_longitude <= 180:
        issues.append("requested_coordinates_out_of_range")
    if not -90 <= snapshot.returned_latitude <= 90 or not -180 <= snapshot.returned_longitude <= 180:
        issues.append("returned_coordinates_out_of_range")
    request_lat = snapshot.request_parameters.get("latitude")
    request_lon = snapshot.request_parameters.get("longitude")
    if request_lat is not None and float(request_lat) != snapshot.requested_latitude:
        issues.append("requested_latitude_does_not_match_request_parameters")
    if request_lon is not None and float(request_lon) != snapshot.requested_longitude:
        issues.append("requested_longitude_does_not_match_request_parameters")
    payload_lat = snapshot.raw_payload.get("latitude")
    payload_lon = snapshot.raw_payload.get("longitude")
    if payload_lat is None or float(payload_lat) != snapshot.returned_latitude:
        issues.append("returned_latitude_does_not_match_source_payload")
    if payload_lon is None or float(payload_lon) != snapshot.returned_longitude:
        issues.append("returned_longitude_does_not_match_source_payload")
    forecast_days = snapshot.request_parameters.get("forecast_days")
    expected_timestamp_count = (
        int(forecast_days) * 24
        if isinstance(forecast_days, (int, float)) and int(forecast_days) == forecast_days
        else None
    )
    if expected_timestamp_count is not None and len(raw_times) != expected_timestamp_count:
        issues.append("source_timestamp_count_does_not_match_forecast_horizon")

    variable_counts: dict[str, dict[str, int]] = {}
    for variable in sorted(set(variables) | {row.variable for row in rows}):
        variable_rows = [row for row in rows if row.variable == variable]
        variable_counts[variable] = {
            "stored_rows": len(variable_rows),
            "expected_rows": len(raw_times),
            "non_null_values": sum(row.value is not None for row in variable_rows),
            "null_values": sum(row.value is None for row in variable_rows),
        }

    return {
        "snapshot_id": snapshot.id,
        "requested_coordinates": {
            "latitude": snapshot.requested_latitude,
            "longitude": snapshot.requested_longitude,
        },
        "returned_grid_coordinates": {
            "latitude": snapshot.returned_latitude,
            "longitude": snapshot.returned_longitude,
        },
        "source_timestamps": len(raw_times),
        "expected_timestamps_from_horizon": expected_timestamp_count,
        "expected_variables": variables,
        "expected_measurement_rows": len(expected_cells),
        "stored_measurement_rows": len(rows),
        "missing_measurement_cells": len(missing_keys),
        "unexpected_measurement_cells": len(unexpected_keys),
        "mismatched_values": mismatched_values,
        "mismatched_units": mismatched_units,
        "duplicate_measurement_groups": len(duplicate_groups),
        "variables": variable_counts,
        "issues": sorted(set(issues)),
        "status": "passed" if not issues else "failed",
    }


def build_database_integrity_report(
    session: Session, locations: Sequence[Any],
) -> dict[str, Any]:
    """Verify the latest stored snapshot for each configured sample location."""
    location_reports: list[dict[str, Any]] = []
    for location in locations:
        snapshot = session.scalar(
            select(MarineForecastSnapshot)
            .where(
                MarineForecastSnapshot.requested_latitude == location.latitude,
                MarineForecastSnapshot.requested_longitude == location.longitude,
            )
            .order_by(
                MarineForecastSnapshot.fetched_at.desc(),
                MarineForecastSnapshot.id.desc(),
            )
            .limit(1)
        )
        if snapshot is None:
            location_reports.append({
                "location_id": location.location_id,
                "name": location.name,
                "status": "missing",
                "issues": ["no_snapshot_for_configured_location"],
            })
            continue
        location_reports.append({
            "location_id": location.location_id,
            "name": location.name,
            **verify_snapshot_integrity(session, snapshot),
        })

    duplicate_snapshot_groups = session.execute(
        select(
            MarineForecastMeasurement.snapshot_id,
            MarineForecastMeasurement.valid_at,
            MarineForecastMeasurement.variable,
            func.count(MarineForecastMeasurement.id),
        )
        .group_by(
            MarineForecastMeasurement.snapshot_id,
            MarineForecastMeasurement.valid_at,
            MarineForecastMeasurement.variable,
        )
        .having(func.count(MarineForecastMeasurement.id) > 1)
    ).all()
    passed = sum(item["status"] == "passed" for item in location_reports)
    missing = sum(item["status"] == "missing" for item in location_reports)
    failed = len(location_reports) - passed - missing
    return {
        "report_type": "open_meteo_marine_database_integrity",
        "locations_total": len(location_reports),
        "locations_passed": passed,
        "locations_failed": failed,
        "locations_missing": missing,
        "duplicate_measurement_groups_database_wide": len(duplicate_snapshot_groups),
        "status": "passed" if passed == len(location_reports) and not duplicate_snapshot_groups else "failed",
        "locations": location_reports,
        "interpretation_boundary": (
            "This verifies database structure and fidelity to stored source payloads. "
            "It does not establish forecast accuracy or environmental correctness."
        ),
    }
