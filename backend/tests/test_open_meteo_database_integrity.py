from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database.base import Base
from app.models import (
    DataSource, MarineForecastMeasurement, MarineForecastSnapshot,
)
from app.services.open_meteo_batch_collection import MarineLocation
from app.services.open_meteo_database_integrity import (
    build_database_integrity_report,
    verify_snapshot_integrity,
)


def make_session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def seed_snapshot(session, *, latitude=30.0, longitude=125.0):
    source = DataSource(
        source_key="open_meteo_marine",
        name="Open-Meteo Marine",
        base_url="https://marine-api.open-meteo.com/v1/marine",
    )
    session.add(source)
    session.flush()
    times = ["2026-12-15T00:00", "2026-12-15T01:00"]
    variables = ["wave_height", "ocean_current_velocity"]
    payload = {
        "latitude": latitude + 0.04,
        "longitude": longitude - 0.04,
        "hourly_units": {"wave_height": "m", "ocean_current_velocity": "km/h"},
        "hourly": {
            "time": times,
            "wave_height": [1.2, None],
            "ocean_current_velocity": [2.0, 2.5],
        },
    }
    now = datetime(2026, 12, 15, tzinfo=UTC)
    snapshot = MarineForecastSnapshot(
        data_source_id=source.id,
        collection_run_id=1,
        source_url="https://marine-api.open-meteo.com/v1/marine",
        fetched_at=now,
        requested_latitude=latitude,
        requested_longitude=longitude,
        returned_latitude=latitude + 0.04,
        returned_longitude=longitude - 0.04,
        elevation=0.0,
        timezone="GMT",
        request_parameters={
            "hourly": ",".join(variables),
            "latitude": latitude,
            "longitude": longitude,
        },
        source_metadata={},
        quality={},
        raw_payload=payload,
        content_sha256="a" * 64,
        first_seen_at=now,
        last_seen_at=now,
        seen_count=1,
    )
    session.add(snapshot)
    session.flush()
    for variable, values, unit in (
        ("wave_height", [1.2, None], "m"),
        ("ocean_current_velocity", [2.0, 2.5], "km/h"),
    ):
        for timestamp, value in zip(times, values, strict=True):
            session.add(MarineForecastMeasurement(
                snapshot_id=snapshot.id,
                valid_at=datetime.fromisoformat(timestamp).replace(tzinfo=UTC),
                variable=variable,
                value=value,
                unit=unit,
            ))
    session.commit()
    return snapshot


def test_integrity_passes_when_database_matches_raw_source_payload():
    session = make_session()
    snapshot = seed_snapshot(session)
    report = verify_snapshot_integrity(session, snapshot)
    assert report["status"] == "passed"
    assert report["expected_measurement_rows"] == 4
    assert report["stored_measurement_rows"] == 4
    assert report["missing_measurement_cells"] == 0
    assert report["mismatched_values"] == 0
    assert report["variables"]["wave_height"] == {
        "stored_rows": 2, "expected_rows": 2,
        "non_null_values": 1, "null_values": 1,
    }


def test_integrity_detects_missing_measurement_row():
    session = make_session()
    snapshot = seed_snapshot(session)
    row = session.query(MarineForecastMeasurement).filter_by(
        snapshot_id=snapshot.id, variable="wave_height"
    ).first()
    session.delete(row)
    session.commit()
    report = verify_snapshot_integrity(session, snapshot)
    assert report["status"] == "failed"
    assert report["missing_measurement_cells"] == 1
    assert "measurements_missing_from_database" in report["issues"]


def test_integrity_detects_value_and_unit_mismatch():
    session = make_session()
    snapshot = seed_snapshot(session)
    row = session.query(MarineForecastMeasurement).filter_by(
        snapshot_id=snapshot.id, variable="wave_height"
    ).first()
    row.value = 9.9
    row.unit = "ft"
    session.commit()
    report = verify_snapshot_integrity(session, snapshot)
    assert report["mismatched_values"] == 1
    assert report["mismatched_units"] == 1
    assert report["status"] == "failed"


def test_integrity_preserves_and_counts_null_values():
    session = make_session()
    snapshot = seed_snapshot(session)
    report = verify_snapshot_integrity(session, snapshot)
    wave = report["variables"]["wave_height"]
    assert wave["null_values"] == 1
    assert wave["non_null_values"] == 1


def test_report_flags_configured_location_without_snapshot():
    session = make_session()
    report = build_database_integrity_report(
        session,
        [MarineLocation("east_china_sea", "East China Sea", 30.0, 125.0)],
    )
    assert report["status"] == "failed"
    assert report["locations_missing"] == 1
    assert report["locations"][0]["status"] == "missing"


def test_report_checks_latest_snapshot_for_each_configured_location():
    session = make_session()
    seed_snapshot(session)
    report = build_database_integrity_report(
        session,
        [
            MarineLocation("east_china_sea", "East China Sea", 30.0, 125.0),
            MarineLocation("south_china_sea", "South China Sea", 15.0, 115.0),
        ],
    )
    assert report["locations_total"] == 2
    assert report["locations_passed"] == 1
    assert report["locations_missing"] == 1


def test_integrity_detects_unexpected_measurement_cell():
    session = make_session()
    snapshot = seed_snapshot(session)
    session.add(MarineForecastMeasurement(
        snapshot_id=snapshot.id,
        valid_at=datetime(2026, 12, 15, 2, tzinfo=UTC),
        variable="wave_height",
        value=3.0,
        unit="m",
    ))
    session.commit()
    report = verify_snapshot_integrity(session, snapshot)
    assert report["status"] == "failed"
    assert report["unexpected_measurement_cells"] == 1


def test_integrity_detects_requested_and_returned_coordinate_mismatch():
    session = make_session()
    snapshot = seed_snapshot(session)
    snapshot.request_parameters = {
        **snapshot.request_parameters,
        "latitude": 31.0,
    }
    snapshot.raw_payload = {
        **snapshot.raw_payload,
        "longitude": 126.0,
    }
    session.commit()
    report = verify_snapshot_integrity(session, snapshot)
    assert "requested_latitude_does_not_match_request_parameters" in report["issues"]
    assert "returned_longitude_does_not_match_source_payload" in report["issues"]


def test_integrity_checks_timestamp_count_against_forecast_horizon():
    session = make_session()
    snapshot = seed_snapshot(session)
    snapshot.request_parameters = {
        **snapshot.request_parameters,
        "forecast_days": 8,
    }
    session.commit()
    report = verify_snapshot_integrity(session, snapshot)
    assert "source_timestamp_count_does_not_match_forecast_horizon" in report["issues"]
    assert report["expected_timestamps_from_horizon"] == 192
