from datetime import UTC, datetime
from unittest.mock import Mock
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from app.database.base import Base
from app.connectors.open_meteo.client import MarineFetchBatch
from app.models import CollectionRun, MarineForecastSnapshot
from app.services.open_meteo_collection import collect_marine_location


def db_session():
    engine=create_engine("sqlite+pysqlite:///:memory:"); Base.metadata.create_all(engine); return Session(engine)


def good_batch():
    payload={"latitude":30.1,"longitude":125.1,"hourly_units":{"wave_height":"m"},
             "hourly":{"time":["2026-12-15T00:00"],"wave_height":[1.1]}}
    return MarineFetchBatch("https://marine-api.open-meteo.com/v1/marine",datetime(2026,12,15,tzinfo=UTC),200,30,125,{"hourly":"wave_height"},payload)


def test_collection_pipeline_fetches_validates_and_persists():
    session=db_session(); client=Mock(); client.fetch_forecast.return_value=good_batch()
    result=collect_marine_location(session,client,30,125,variables=("wave_height",))
    assert result["snapshot_status"] == "inserted"
    assert session.scalar(select(CollectionRun)).status == "succeeded"
    assert session.scalar(select(MarineForecastSnapshot)) is not None


def test_api_failure_is_recorded_as_failed_collection():
    session=db_session(); client=Mock(); client.fetch_forecast.side_effect=TimeoutError("network down")
    with pytest.raises(TimeoutError): collect_marine_location(session,client,30,125,variables=("wave_height",))
    run=session.scalar(select(CollectionRun))
    assert run.status == "failed" and "network down" in run.error_message


def test_validation_failure_is_recorded_and_no_snapshot_is_saved():
    session=db_session(); client=Mock()
    bad=good_batch(); bad.raw_payload["hourly"]["wave_height"]=[1.0,2.0]
    client.fetch_forecast.return_value=bad
    with pytest.raises(ValueError): collect_marine_location(session,client,30,125,variables=("wave_height",))
    run=session.scalar(select(CollectionRun))
    assert run.status == "failed"
    assert session.scalar(select(MarineForecastSnapshot)) is None
