from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.connectors.open_meteo.client import MarineFetchBatch
from app.database.base import Base
from app.models import CollectionRun, MarineForecastSnapshot
from app.services.open_meteo_batch_collection import (
    MarineLocation,
    collect_marine_locations,
)


def db_session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def good_batch(latitude: float, longitude: float):
    payload = {
        "latitude": latitude + 0.1,
        "longitude": longitude + 0.1,
        "hourly_units": {"wave_height": "m"},
        "hourly": {"time": ["2026-12-15T00:00"], "wave_height": [1.1]},
    }
    return MarineFetchBatch(
        "https://marine-api.open-meteo.com/v1/marine",
        datetime(2026, 12, 15, tzinfo=UTC),
        200,
        latitude,
        longitude,
        {"hourly": "wave_height"},
        payload,
    )


def sample_locations():
    return [
        MarineLocation("point_a", "Sample point A", 10.0, 70.0),
        MarineLocation("point_b", "Sample point B", 12.0, 72.0),
    ]


def test_batch_collects_all_locations_and_returns_summary():
    session = db_session()
    client = Mock()
    client.fetch_forecast.side_effect = [
        good_batch(10.0, 70.0),
        good_batch(12.0, 72.0),
    ]

    result = collect_marine_locations(
        session, client, sample_locations(), variables=("wave_height",)
    )

    assert result["status"] == "succeeded"
    assert result["locations_total"] == 2
    assert result["locations_succeeded"] == 2
    assert result["locations_failed"] == 0
    assert result["measurements_processed"] == 2
    assert [item["status"] for item in result["results"]] == [
        "succeeded", "succeeded"
    ]
    assert len(session.scalars(select(MarineForecastSnapshot)).all()) == 2
    assert len(session.scalars(select(CollectionRun)).all()) == 2
    client.fetch_forecast.assert_any_call(
        10.0, 70.0, forecast_days=8, variables=("wave_height",)
    )
    client.fetch_forecast.assert_any_call(
        12.0, 72.0, forecast_days=8, variables=("wave_height",)
    )


def test_one_location_failure_does_not_stop_later_locations():
    session = db_session()
    client = Mock()
    client.fetch_forecast.side_effect = [
        TimeoutError("temporary network failure"),
        good_batch(12.0, 72.0),
    ]

    result = collect_marine_locations(
        session, client, sample_locations(), variables=("wave_height",)
    )

    assert result["status"] == "partial"
    assert result["locations_total"] == 2
    assert result["locations_succeeded"] == 1
    assert result["locations_failed"] == 1
    assert result["measurements_processed"] == 1
    assert result["results"][0]["status"] == "failed"
    assert "temporary network failure" in result["results"][0]["error"]
    assert result["results"][1]["status"] == "succeeded"
    runs = session.scalars(select(CollectionRun).order_by(CollectionRun.id)).all()
    assert [run.status for run in runs] == ["failed", "succeeded"]
    assert len(session.scalars(select(MarineForecastSnapshot)).all()) == 1
    assert client.fetch_forecast.call_count == 2


def test_all_location_failures_return_failed_batch():
    session = db_session()
    client = Mock()
    client.fetch_forecast.side_effect = TimeoutError("source unavailable")

    result = collect_marine_locations(
        session, client, sample_locations(), variables=("wave_height",)
    )

    assert result["status"] == "failed"
    assert result["locations_succeeded"] == 0
    assert result["locations_failed"] == 2
    assert len(session.scalars(select(CollectionRun)).all()) == 2
    assert len(session.scalars(select(MarineForecastSnapshot)).all()) == 0


def test_empty_batch_is_rejected_before_requests():
    session = db_session()
    client = Mock()

    with pytest.raises(ValueError, match="At least one"):
        collect_marine_locations(session, client, [])

    client.fetch_forecast.assert_not_called()


def test_duplicate_location_ids_are_rejected_before_requests():
    session = db_session()
    client = Mock()
    locations = [
        MarineLocation("duplicate", "Point A", 10.0, 70.0),
        MarineLocation("duplicate", "Point B", 12.0, 72.0),
    ]

    with pytest.raises(ValueError, match="unique"):
        collect_marine_locations(session, client, locations)

    client.fetch_forecast.assert_not_called()

def test_null_measurements_are_reported_as_partial_not_full_success():
    session = db_session()
    client = Mock()
    partial = good_batch(10.0, 70.0)
    partial.raw_payload["hourly"]["wave_height"] = [None]
    client.fetch_forecast.side_effect = [partial, good_batch(12.0, 72.0)]

    result = collect_marine_locations(
        session, client, sample_locations(), variables=("wave_height",)
    )

    assert result["status"] == "partial"
    assert result["locations_succeeded"] == 1
    assert result["locations_partial"] == 1
    assert result["locations_failed"] == 0
    assert result["results"][0]["status"] == "partial"
    assert result["results"][0]["collection_status"] == "partial"
    assert result["results"][1]["status"] == "succeeded"
    runs = session.scalars(select(CollectionRun).order_by(CollectionRun.id)).all()
    assert [run.status for run in runs] == ["partial", "succeeded"]
