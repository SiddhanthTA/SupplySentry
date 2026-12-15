from datetime import UTC, datetime
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from app.database.base import Base
from app.connectors.open_meteo.client import MarineFetchBatch
from app.connectors.open_meteo.normalizer import normalize_forecast
from app.models import CollectionRun, DataSource, MarineForecastMeasurement, MarineForecastSnapshot
from app.services.open_meteo_persistence import persist_marine_forecast, fail_marine_collection, _source


def forecast(value=1.2, fetched=None):
    fetched=fetched or datetime(2026,12,15,tzinfo=UTC)
    p={"latitude":30.1,"longitude":125.1,"hourly_units":{"wave_height":"m"},
       "hourly":{"time":["2026-12-15T00:00"],"wave_height":[value]}}
    b=MarineFetchBatch("https://marine-api.open-meteo.com/v1/marine",fetched,200,30,125,
       {"hourly":"wave_height"},p)
    return normalize_forecast(b)


def session():
    engine=create_engine("sqlite+pysqlite:///:memory:"); Base.metadata.create_all(engine); return Session(engine)


def test_persists_snapshot_measurements_and_raw_payload():
    db=session(); result=persist_marine_forecast(db,forecast()); db.commit()
    snap=db.scalar(select(MarineForecastSnapshot)); measure=db.scalar(select(MarineForecastMeasurement))
    run=db.scalar(select(CollectionRun)); source=db.scalar(select(DataSource))
    assert result["snapshot_status"] == "inserted"
    assert snap is not None and snap.raw_payload["hourly"]["wave_height"] == [1.2]
    assert measure is not None and measure.value == 1.2 and measure.unit == "m"
    assert run is not None and run.status == "succeeded"
    assert source is not None and source.source_key == "open_meteo_marine"


def test_identical_forecast_is_deduplicated_but_seen_count_increments():
    db=session(); persist_marine_forecast(db,forecast()); db.commit()
    persist_marine_forecast(db,forecast(fetched=datetime(2026,12,15,1,tzinfo=UTC))); db.commit()
    assert db.scalar(select(func.count()).select_from(MarineForecastSnapshot)) == 1
    snap=db.scalar(select(MarineForecastSnapshot)); assert snap.seen_count == 2


def test_forecast_revision_creates_new_snapshot_version():
    db=session(); persist_marine_forecast(db,forecast(1.2)); db.commit()
    result=persist_marine_forecast(db,forecast(1.8)); db.commit()
    assert result["snapshot_status"] == "inserted"
    assert db.scalar(select(func.count()).select_from(MarineForecastSnapshot)) == 2


def test_null_measurement_is_stored_as_null_and_run_is_partial():
    db=session(); persist_marine_forecast(db,forecast(None)); db.commit()
    measure=db.scalar(select(MarineForecastMeasurement)); run=db.scalar(select(CollectionRun))
    assert measure is not None and measure.value is None and run.status == "partial"


def test_failed_collection_attempt_is_auditable():
    db=session(); src=_source(db); run=CollectionRun(data_source_id=src.id,status="running",started_at=datetime.now(UTC)); db.add(run); db.flush()
    fail_marine_collection(db,run.id,TimeoutError("network timeout")); db.commit()
    assert run.status == "failed" and "TimeoutError" in run.error_message
