"""Evaluate whether stored marine forecast snapshots are still recent enough to use.

Freshness is deliberately separate from environmental interpretation. The caller
must supply an explicit age threshold; this module does not invent a universal
definition of fresh data.
"""
from datetime import UTC, datetime, timedelta
from typing import Any, Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import MarineForecastMeasurement, MarineForecastSnapshot


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def evaluate_snapshot_freshness(
    session: Session,
    snapshot: MarineForecastSnapshot,
    *,
    now: datetime,
    max_age: timedelta,
) -> dict[str, Any]:
    """Evaluate collection recency and forecast-window coverage independently."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    if max_age <= timedelta(0):
        raise ValueError("max_age must be greater than zero")

    current_time = _as_utc(now)
    last_seen = _as_utc(snapshot.last_seen_at)
    age = current_time - last_seen

    latest_valid_at = session.scalar(
        select(func.max(MarineForecastMeasurement.valid_at)).where(
            MarineForecastMeasurement.snapshot_id == snapshot.id
        )
    )
    forecast_end = _as_utc(latest_valid_at) if latest_valid_at is not None else None

    if age < timedelta(0):
        freshness_status = "invalid_future_observation_time"
    elif age > max_age:
        freshness_status = "stale"
    else:
        freshness_status = "fresh"

    if forecast_end is None:
        forecast_window_status = "no_measurements"
    elif forecast_end < current_time:
        forecast_window_status = "expired"
    else:
        forecast_window_status = "covers_current_time"

    return {
        "snapshot_id": snapshot.id,
        "first_seen_at": _as_utc(snapshot.first_seen_at).isoformat(),
        "last_seen_at": last_seen.isoformat(),
        "age_seconds": round(age.total_seconds(), 3),
        "max_age_seconds": round(max_age.total_seconds(), 3),
        "freshness_status": freshness_status,
        "forecast_window_end": forecast_end.isoformat() if forecast_end else None,
        "forecast_window_status": forecast_window_status,
    }


def build_freshness_report(
    session: Session,
    locations: Sequence[Any],
    *,
    now: datetime,
    max_age: timedelta,
) -> dict[str, Any]:
    """Build a freshness report for every configured sample location."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    if max_age <= timedelta(0):
        raise ValueError("max_age must be greater than zero")

    reports: list[dict[str, Any]] = []
    for location in locations:
        snapshot = session.scalar(
            select(MarineForecastSnapshot)
            .where(
                MarineForecastSnapshot.requested_latitude == location.latitude,
                MarineForecastSnapshot.requested_longitude == location.longitude,
            )
            .order_by(
                MarineForecastSnapshot.last_seen_at.desc(),
                MarineForecastSnapshot.id.desc(),
            )
            .limit(1)
        )
        base = {
            "location_id": location.location_id,
            "name": location.name,
            "requested_coordinates": {
                "latitude": location.latitude,
                "longitude": location.longitude,
            },
        }
        if snapshot is None:
            reports.append({
                **base,
                "freshness_status": "no_snapshot",
                "forecast_window_status": "unknown",
                "snapshot_id": None,
            })
            continue
        reports.append({
            **base,
            **evaluate_snapshot_freshness(
                session, snapshot, now=now, max_age=max_age,
            ),
        })

    counts = {
        status: sum(item["freshness_status"] == status for item in reports)
        for status in (
            "fresh", "stale", "no_snapshot", "invalid_future_observation_time",
        )
    }
    return {
        "report_type": "open_meteo_marine_freshness",
        "generated_at": _as_utc(now).isoformat(),
        "max_age_seconds": round(max_age.total_seconds(), 3),
        "locations_total": len(reports),
        "freshness_status_counts": counts,
        "locations": reports,
        "interpretation_boundary": (
            "Freshness measures time since the latest successful observation. "
            "Forecast-window coverage is reported separately. Neither establishes "
            "forecast accuracy, safe conditions, or maritime disruption risk."
        ),
    }
