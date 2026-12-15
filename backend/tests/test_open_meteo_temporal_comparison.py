from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database.base import Base
from app.models import DataSource, MarineForecastMeasurement, MarineForecastSnapshot
from app.services.open_meteo_temporal_comparison import (
    build_temporal_comparison_report,
    compare_location_snapshots,
)
from app.services.open_meteo_batch_collection import MarineLocation


def make_session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def add_snapshot(
    session, source_id, *, created, digest, values, seen_count=1,
    forecast_start=None,
):
    snapshot = MarineForecastSnapshot(
        data_source_id=source_id,
        collection_run_id=1,
        source_url="https://marine-api.open-meteo.com/v1/marine",
        fetched_at=created,
        requested_latitude=30.0,
        requested_longitude=125.0,
        returned_latitude=30.04,
        returned_longitude=124.96,
        elevation=0.0,
        timezone="GMT",
        request_parameters={"forecast_days": 8},
        source_metadata={},
        quality={},
        raw_payload={},
        content_sha256=digest,
        first_seen_at=created,
        last_seen_at=created,
        seen_count=seen_count,
    )
    # Snapshot collection time and forecast-valid time are different concepts.
    # Later forecasts can still contain overlapping valid timestamps.
    valid_time_start = forecast_start or created
    snapshot.measurements = [
        MarineForecastMeasurement(
            valid_at=valid_time_start + timedelta(hours=hour),
            variable=variable,
            value=value,
            unit="m",
        )
        for hour, variable, value in values
    ]
    session.add(snapshot)
    session.flush()
    return snapshot


def seeded_session():
    session = make_session()
    source = DataSource(
        source_key="open_meteo_marine",
        name="Open-Meteo Marine",
        base_url="https://marine-api.open-meteo.com/v1/marine",
    )
    session.add(source)
    session.flush()
    return session, source


def test_no_snapshot_is_reported_explicitly():
    session, _ = seeded_session()
    result = compare_location_snapshots(
        session, location_id="east_china_sea", name="East China Sea",
        latitude=30.0, longitude=125.0,
    )
    assert result["comparison_status"] == "no_snapshot"


def test_single_snapshot_with_repeated_observations_is_not_mistaken_for_missing_data():
    session, source = seeded_session()
    now = datetime(2026, 12, 15, tzinfo=UTC)
    add_snapshot(session, source.id, created=now, digest="a" * 64,
                 values=[(0, "wave_height", 1.0)], seen_count=3)
    result = compare_location_snapshots(
        session, location_id="east_china_sea", name="East China Sea",
        latitude=30.0, longitude=125.0,
    )
    assert result["comparison_status"] == "one_distinct_snapshot_reobserved"
    assert result["latest_snapshot"]["seen_count"] == 3


def test_two_snapshots_compare_changed_unchanged_null_and_added_cells():
    session, source = seeded_session()
    old_time = datetime(2026, 12, 15, tzinfo=UTC)
    add_snapshot(
        session, source.id, created=old_time, digest="a" * 64,
        values=[
            (0, "wave_height", 1.0),
            (1, "wave_height", 2.0),
            (2, "wave_height", None),
        ],
    )
    add_snapshot(
        session, source.id, created=old_time + timedelta(hours=6), digest="b" * 64,
        values=[
            (0, "wave_height", 1.0),
            (1, "wave_height", 2.5),
            (2, "wave_height", None),
            (3, "wave_height", 3.0),
        ],
        forecast_start=old_time,
    )
    session.commit()
    result = compare_location_snapshots(
        session, location_id="east_china_sea", name="East China Sea",
        latitude=30.0, longitude=125.0,
    )
    assert result["comparison_status"] == "compared"
    assert result["timestamp_cells"] == {
        "previous": 3, "latest": 4, "overlapping": 3, "added": 1, "removed": 0,
    }
    assert result["variables"]["wave_height"] == {
        "overlapping_cells": 3,
        "unchanged_numeric": 1,
        "changed_numeric": 1,
        "both_null": 1,
        "null_status_changed": 0,
    }


def test_null_to_numeric_transition_is_counted_separately():
    session, source = seeded_session()
    now = datetime(2026, 12, 15, tzinfo=UTC)
    add_snapshot(session, source.id, created=now, digest="a" * 64,
                 values=[(0, "wave_height", None)])
    add_snapshot(
        session, source.id, created=now + timedelta(hours=6), digest="b" * 64,
        values=[(0, "wave_height", 1.5)], forecast_start=now,
    )
    session.commit()
    result = compare_location_snapshots(
        session, location_id="east_china_sea", name="East China Sea",
        latitude=30.0, longitude=125.0,
    )
    assert result["variables"]["wave_height"]["null_status_changed"] == 1


def test_batch_report_summarises_each_location_status():
    session, source = seeded_session()
    now = datetime(2026, 12, 15, tzinfo=UTC)
    add_snapshot(session, source.id, created=now, digest="a" * 64,
                 values=[(0, "wave_height", 1.0)])
    locations = [
        MarineLocation("east_china_sea", "East China Sea", 30.0, 125.0),
        MarineLocation("south_china_sea", "South China Sea", 15.0, 115.0),
    ]
    report = build_temporal_comparison_report(session, locations)
    assert report["locations_total"] == 2
    assert report["comparison_status_counts"]["awaiting_second_snapshot"] == 1
    assert report["comparison_status_counts"]["no_snapshot"] == 1
