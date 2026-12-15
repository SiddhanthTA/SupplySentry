"""Compare the two latest distinct forecast snapshots per configured location."""
from typing import Any, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MarineForecastMeasurement, MarineForecastSnapshot


def compare_location_snapshots(
    session: Session, *, location_id: str, name: str,
    latitude: float, longitude: float,
) -> dict[str, Any]:
    """Compare overlapping forecast cells without treating null as zero."""
    snapshots = list(session.scalars(
        select(MarineForecastSnapshot)
        .where(
            MarineForecastSnapshot.requested_latitude == latitude,
            MarineForecastSnapshot.requested_longitude == longitude,
        )
        .order_by(
            MarineForecastSnapshot.first_seen_at.desc(),
            MarineForecastSnapshot.id.desc(),
        )
        .limit(2)
    ))
    base = {
        "location_id": location_id,
        "name": name,
        "requested_coordinates": {"latitude": latitude, "longitude": longitude},
        "distinct_snapshots_available": len(snapshots),
    }
    if not snapshots:
        return {**base, "comparison_status": "no_snapshot"}

    latest = snapshots[0]
    if len(snapshots) == 1:
        return {
            **base,
            "comparison_status": (
                "one_distinct_snapshot_reobserved"
                if latest.seen_count > 1 else "awaiting_second_snapshot"
            ),
            "latest_snapshot": {
                "id": latest.id,
                "first_seen_at": latest.first_seen_at.isoformat(),
                "last_seen_at": latest.last_seen_at.isoformat(),
                "seen_count": latest.seen_count,
            },
        }

    previous = snapshots[1]
    def measurements(snapshot_id: int) -> dict[tuple[Any, str], float | None]:
        rows = session.scalars(
            select(MarineForecastMeasurement).where(
                MarineForecastMeasurement.snapshot_id == snapshot_id
            )
        )
        return {(row.valid_at, row.variable): row.value for row in rows}

    latest_values = measurements(latest.id)
    previous_values = measurements(previous.id)
    previous_keys, latest_keys = set(previous_values), set(latest_values)
    overlap = previous_keys & latest_keys
    per_variable: dict[str, dict[str, int]] = {}
    for valid_at, variable in sorted(overlap, key=lambda item: (item[1], item[0])):
        counts = per_variable.setdefault(variable, {
            "overlapping_cells": 0, "unchanged_numeric": 0,
            "changed_numeric": 0, "both_null": 0, "null_status_changed": 0,
        })
        old, new = previous_values[(valid_at, variable)], latest_values[(valid_at, variable)]
        counts["overlapping_cells"] += 1
        if old is None and new is None:
            counts["both_null"] += 1
        elif old is None or new is None:
            counts["null_status_changed"] += 1
        elif old == new:
            counts["unchanged_numeric"] += 1
        else:
            counts["changed_numeric"] += 1

    for variable in {key[1] for key in previous_keys | latest_keys}:
        per_variable.setdefault(variable, {
            "overlapping_cells": 0, "unchanged_numeric": 0,
            "changed_numeric": 0, "both_null": 0, "null_status_changed": 0,
        })

    return {
        **base,
        "comparison_status": "compared",
        "previous_snapshot": {
            "id": previous.id,
            "first_seen_at": previous.first_seen_at.isoformat(),
            "last_seen_at": previous.last_seen_at.isoformat(),
            "seen_count": previous.seen_count,
        },
        "latest_snapshot": {
            "id": latest.id,
            "first_seen_at": latest.first_seen_at.isoformat(),
            "last_seen_at": latest.last_seen_at.isoformat(),
            "seen_count": latest.seen_count,
        },
        "timestamp_cells": {
            "previous": len(previous_keys),
            "latest": len(latest_keys),
            "overlapping": len(overlap),
            "added": len(latest_keys - previous_keys),
            "removed": len(previous_keys - latest_keys),
        },
        "variables": per_variable,
    }


def build_temporal_comparison_report(
    session: Session, locations: Sequence[Any],
) -> dict[str, Any]:
    """Compare the latest two distinct snapshots for each configured point."""
    results = [
        compare_location_snapshots(
            session,
            location_id=location.location_id,
            name=location.name,
            latitude=location.latitude,
            longitude=location.longitude,
        )
        for location in locations
    ]
    counts = {
        status: sum(item["comparison_status"] == status for item in results)
        for status in (
            "compared", "one_distinct_snapshot_reobserved",
            "awaiting_second_snapshot", "no_snapshot",
        )
    }
    return {
        "report_type": "open_meteo_marine_temporal_comparison",
        "locations_total": len(results),
        "comparison_status_counts": counts,
        "locations": results,
        "interpretation_boundary": (
            "This compares forecast versions at the same requested sample points. "
            "It does not validate forecast accuracy or infer maritime risk."
        ),
    }
