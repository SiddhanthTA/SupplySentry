from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database.base import Base
from app.models import DataSource, MarineForecastMeasurement, MarineForecastSnapshot
from app.services.open_meteo_batch_collection import MarineLocation
from app.services.open_meteo_freshness import (
    build_freshness_report,
    evaluate_snapshot_freshness,
)


def make_session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def seed_snapshot(session, *, last_seen, forecast_end):
    source = DataSource(
        source_key="open_meteo_marine",
        name="Open-Meteo Marine",
        base_url="https://marine-api.open-meteo.com/v1/marine",
    )
    session.add(source)
    session.flush()
    snapshot = MarineForecastSnapshot(
        data_source_id=source.id,
        collection_run_id=1,
        source_url="https://marine-api.open-meteo.com/v1/marine",
        fetched_at=last_seen,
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
        content_sha256="a" * 64,
        first_seen_at=last_seen,
        last_seen_at=last_seen,
        seen_count=1,
    )
    session.add(snapshot)
    session.flush()
    session.add(MarineForecastMeasurement(
        snapshot_id=snapshot.id,
        valid_at=forecast_end,
        variable="wave_height",
        value=1.2,
        unit="m",
    ))
    session.commit()
    return snapshot


def test_recent_snapshot_is_fresh_and_forecast_window_covers_now():
    session = make_session()
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)
    snapshot = seed_snapshot(
        session,
        last_seen=now - timedelta(hours=2),
        forecast_end=now + timedelta(days=7),
    )
    result = evaluate_snapshot_freshness(
        session, snapshot, now=now, max_age=timedelta(hours=6),
    )
    assert result["freshness_status"] == "fresh"
    assert result["forecast_window_status"] == "covers_current_time"
    assert result["age_seconds"] == 7200


def test_old_snapshot_is_stale_even_when_forecast_window_extends_forward():
    session = make_session()
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)
    snapshot = seed_snapshot(
        session,
        last_seen=now - timedelta(hours=13),
        forecast_end=now + timedelta(days=7),
    )
    result = evaluate_snapshot_freshness(
        session, snapshot, now=now, max_age=timedelta(hours=12),
    )
    assert result["freshness_status"] == "stale"
    assert result["forecast_window_status"] == "covers_current_time"


def test_recently_observed_snapshot_can_have_expired_forecast_window():
    session = make_session()
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)
    snapshot = seed_snapshot(
        session,
        last_seen=now - timedelta(minutes=5),
        forecast_end=now - timedelta(hours=1),
    )
    result = evaluate_snapshot_freshness(
        session, snapshot, now=now, max_age=timedelta(hours=1),
    )
    assert result["freshness_status"] == "fresh"
    assert result["forecast_window_status"] == "expired"


def test_future_observation_timestamp_is_flagged():
    session = make_session()
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)
    snapshot = seed_snapshot(
        session,
        last_seen=now + timedelta(minutes=5),
        forecast_end=now + timedelta(days=1),
    )
    result = evaluate_snapshot_freshness(
        session, snapshot, now=now, max_age=timedelta(hours=1),
    )
    assert result["freshness_status"] == "invalid_future_observation_time"


def test_snapshot_without_measurements_has_no_forecast_window():
    session = make_session()
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)
    snapshot = seed_snapshot(
        session,
        last_seen=now,
        forecast_end=now,
    )
    session.query(MarineForecastMeasurement).filter_by(
        snapshot_id=snapshot.id
    ).delete()
    session.commit()
    result = evaluate_snapshot_freshness(
        session, snapshot, now=now, max_age=timedelta(hours=1),
    )
    assert result["forecast_window_status"] == "no_measurements"


def test_report_marks_missing_locations_without_fabricating_freshness():
    session = make_session()
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)
    seed_snapshot(
        session,
        last_seen=now - timedelta(minutes=10),
        forecast_end=now + timedelta(days=7),
    )
    report = build_freshness_report(
        session,
        [
            MarineLocation("east_china_sea", "East China Sea", 30.0, 125.0),
            MarineLocation("south_china_sea", "South China Sea", 15.0, 115.0),
        ],
        now=now,
        max_age=timedelta(hours=1),
    )
    assert report["freshness_status_counts"]["fresh"] == 1
    assert report["freshness_status_counts"]["no_snapshot"] == 1
    assert report["locations"][1]["forecast_window_status"] == "unknown"


@pytest.mark.parametrize(
    "now,max_age",
    [
        (datetime(2026, 12, 15, 12), timedelta(hours=1)),
        (datetime(2026, 12, 15, 12, tzinfo=UTC), timedelta(0)),
        (datetime(2026, 12, 15, 12, tzinfo=UTC), timedelta(seconds=-1)),
    ],
)
def test_report_rejects_naive_now_or_non_positive_threshold(now, max_age):
    session = make_session()
    with pytest.raises(ValueError):
        build_freshness_report(
            session, [], now=now, max_age=max_age,
        )
