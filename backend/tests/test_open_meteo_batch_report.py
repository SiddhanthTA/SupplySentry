from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database.base import Base
from app.models import (
    CollectionRun,
    DataSource,
    MarineForecastMeasurement,
    MarineForecastSnapshot,
)
from app.services.open_meteo_batch_report import build_batch_report, build_location_report


def make_session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def seed_successful_location(session):
    source = DataSource(
        source_key="open_meteo_marine",
        name="Open-Meteo Marine",
        base_url="https://marine-api.open-meteo.com/v1/marine",
    )
    session.add(source)
    session.flush()

    run = CollectionRun(
        data_source_id=source.id,
        status="partial",
        started_at=datetime(2026, 12, 15, tzinfo=UTC),
        completed_at=datetime(2026, 12, 15, 0, 1, tzinfo=UTC),
        records_fetched=1,
        records_inserted=1,
        records_unchanged=0,
    )
    session.add(run)
    session.flush()

    snapshot = MarineForecastSnapshot(
        data_source_id=source.id,
        collection_run_id=run.id,
        source_url="https://marine-api.open-meteo.com/v1/marine",
        fetched_at=datetime(2026, 12, 15, tzinfo=UTC),
        requested_latitude=30.0,
        requested_longitude=125.0,
        returned_latitude=30.04,
        returned_longitude=124.96,
        elevation=0.0,
        timezone="GMT",
        request_parameters={"forecast_days": 8},
        source_metadata={},
        quality={
            "wave_height": {"total_count": 2, "null_count": 1, "numeric_count": 1}
        },
        raw_payload={"hourly": {}},
        content_sha256="a" * 64,
        first_seen_at=datetime(2026, 12, 15, tzinfo=UTC),
        last_seen_at=datetime(2026, 12, 15, tzinfo=UTC),
        seen_count=1,
    )
    snapshot.measurements = [
        MarineForecastMeasurement(
            valid_at=datetime(2026, 12, 15, tzinfo=UTC),
            variable="wave_height",
            value=1.2,
            unit="m",
        ),
        MarineForecastMeasurement(
            valid_at=datetime(2026, 12, 15, 1, tzinfo=UTC),
            variable="wave_height",
            value=None,
            unit="m",
        ),
    ]
    session.add(snapshot)
    session.commit()
    return run, snapshot


def success_item(run_id):
    return {
        "location_id": "east_china_sea",
        "name": "East China Sea",
        "requested_latitude": 30.0,
        "requested_longitude": 125.0,
        "status": "succeeded",
        "snapshot_status": "inserted",
        "measurements_fetched": 2,
        "collection_run_id": run_id,
    }


def test_location_report_includes_audit_snapshot_grid_and_measurement_counts():
    session = make_session()
    run, snapshot = seed_successful_location(session)

    report = build_location_report(session, success_item(run.id))

    assert report["collection_run"]["status"] == "partial"
    assert report["collection_run"]["records_inserted"] == 1
    verification = report["database_verification"]
    assert verification["snapshot_found"] is True
    assert verification["snapshot_id"] == snapshot.id
    assert verification["returned_grid_coordinates"] == {
        "latitude": 30.04, "longitude": 124.96
    }
    assert verification["total_measurement_rows"] == 2
    assert verification["variables"]["wave_height"] == {
        "stored_rows": 2, "non_null_values": 1, "null_values": 1
    }


def test_batch_report_aggregates_variable_completeness_across_locations():
    session = make_session()
    run, _ = seed_successful_location(session)
    started = datetime(2026, 12, 15, tzinfo=UTC)
    finished = started + timedelta(seconds=12.5)
    batch = {
        "status": "succeeded",
        "locations_total": 1,
        "locations_succeeded": 1,
        "locations_failed": 0,
        "measurements_processed": 2,
        "results": [success_item(run.id)],
    }

    report = build_batch_report(
        session, batch, started_at=started, finished_at=finished
    )

    assert report["batch_status"] == "succeeded"
    assert report["duration_seconds"] == 12.5
    assert report["persisted_measurement_rows"] == 2
    assert report["variable_completeness"]["wave_height"] == {
        "stored_rows": 2,
        "non_null_values": 1,
        "null_values": 1,
        "completeness_percent": 50.0,
    }


def test_failed_location_is_preserved_without_database_snapshot_lookup():
    session = make_session()
    failed = {
        "location_id": "red_sea",
        "name": "Red Sea",
        "status": "failed",
        "error": "MarineFetchError: timeout",
    }
    started = datetime(2026, 12, 15, tzinfo=UTC)
    batch = {
        "status": "failed",
        "locations_total": 1,
        "locations_succeeded": 0,
        "locations_failed": 1,
        "measurements_processed": 0,
        "results": [failed],
    }

    report = build_batch_report(
        session, batch, started_at=started, finished_at=started
    )

    assert report["locations"][0]["error"] == "MarineFetchError: timeout"
    assert report["persisted_measurement_rows"] == 0
    assert report["variable_completeness"] == {}


def test_missing_snapshot_is_reported_without_fabricating_measurement_counts():
    session = make_session()
    source = DataSource(
        source_key="open_meteo_marine",
        name="Open-Meteo Marine",
        base_url="https://marine-api.open-meteo.com/v1/marine",
    )
    session.add(source)
    session.flush()
    run = CollectionRun(
        data_source_id=source.id,
        status="succeeded",
        started_at=datetime.now(UTC),
        records_fetched=1,
        records_inserted=0,
        records_unchanged=1,
    )
    session.add(run)
    session.commit()

    report = build_location_report(session, success_item(run.id))

    assert report["database_verification"] == {"snapshot_found": False}


def test_missing_collection_run_is_a_hard_verification_error():
    session = make_session()

    with pytest.raises(LookupError, match="was not found"):
        build_location_report(session, success_item(999))


def test_report_rejects_naive_timestamps():
    session = make_session()
    started = datetime(2026, 12, 15)
    batch = {
        "status": "failed",
        "locations_total": 0,
        "locations_succeeded": 0,
        "locations_failed": 0,
        "measurements_processed": 0,
        "results": [],
    }

    with pytest.raises(ValueError, match="timezone-aware"):
        build_batch_report(
            session, batch, started_at=started,
            finished_at=datetime(2026, 12, 15, tzinfo=UTC),
        )


def test_report_rejects_negative_elapsed_interval():
    session = make_session()
    started = datetime(2026, 12, 15, tzinfo=UTC)
    batch = {
        "status": "failed",
        "locations_total": 0,
        "locations_succeeded": 0,
        "locations_failed": 0,
        "measurements_processed": 0,
        "results": [],
    }

    with pytest.raises(ValueError, match="earlier"):
        build_batch_report(
            session, batch, started_at=started,
            finished_at=started - timedelta(seconds=1),
        )

def test_partial_location_is_included_in_database_quality_report():
    session = make_session()
    run, _ = seed_successful_location(session)
    partial = {
        **success_item(run.id),
        "status": "partial",
        "collection_status": "partial",
    }

    report = build_location_report(session, partial)

    assert report["status"] == "partial"
    assert report["collection_run"]["status"] == "partial"
    assert report["database_verification"]["variables"]["wave_height"] == {
        "stored_rows": 2, "non_null_values": 1, "null_values": 1
    }
