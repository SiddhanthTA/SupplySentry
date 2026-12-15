"""Audited persistence for validated Open-Meteo forecast snapshots."""
import hashlib
import json
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.open_meteo.normalizer import NormalizedMarineForecast
from app.models import CollectionRun, DataSource, MarineForecastMeasurement, MarineForecastSnapshot

SOURCE_KEY = "open_meteo_marine"
SOURCE_NAME = "Open-Meteo Marine"
SOURCE_URL = "https://marine-api.open-meteo.com/v1/marine"


def _source(session: Session) -> DataSource:
    item = session.scalar(select(DataSource).where(DataSource.source_key == SOURCE_KEY))
    if item is None:
        item = DataSource(source_key=SOURCE_KEY, name=SOURCE_NAME, base_url=SOURCE_URL)
        session.add(item)
        session.flush()
    return item


def _content_hash(forecast: NormalizedMarineForecast) -> str:
    content = {
        "requested_coordinates": [forecast.requested_latitude, forecast.requested_longitude],
        "returned_coordinates": [forecast.returned_latitude, forecast.returned_longitude],
        "measurements": [[m.valid_at.isoformat(), m.variable, m.value, m.unit]
                          for m in forecast.measurements],
    }
    encoded = json.dumps(content, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def persist_marine_forecast(session: Session, forecast: NormalizedMarineForecast,
                             *, collection_run_id: int | None = None) -> dict[str, int | str]:
    source = _source(session)
    if collection_run_id is None:
        run = CollectionRun(data_source_id=source.id, status="running", started_at=forecast.fetched_at)
        session.add(run)
        session.flush()
    else:
        run = session.get(CollectionRun, collection_run_id)
        if run is None or run.data_source_id != source.id or run.status != "running":
            raise ValueError("collection_run_id must identify a running Open-Meteo collection")
    digest = _content_hash(forecast)
    existing = session.scalar(select(MarineForecastSnapshot).where(
        MarineForecastSnapshot.data_source_id == source.id,
        MarineForecastSnapshot.content_sha256 == digest))
    if existing is not None:
        existing.last_seen_at = forecast.fetched_at
        existing.seen_count += 1
        inserted = 0
        unchanged = 1
    else:
        snapshot = MarineForecastSnapshot(
            data_source_id=source.id, collection_run_id=run.id,
            source_url=forecast.source_url, fetched_at=forecast.fetched_at,
            requested_latitude=forecast.requested_latitude,
            requested_longitude=forecast.requested_longitude,
            returned_latitude=forecast.returned_latitude,
            returned_longitude=forecast.returned_longitude,
            elevation=forecast.elevation, timezone=forecast.timezone,
            request_parameters=forecast.request_parameters,
            source_metadata=forecast.source_metadata, quality=forecast.quality,
            raw_payload=forecast.raw_payload, content_sha256=digest,
            first_seen_at=forecast.fetched_at, last_seen_at=forecast.fetched_at, seen_count=1)
        snapshot.measurements = [MarineForecastMeasurement(
            valid_at=m.valid_at, variable=m.variable, value=m.value, unit=m.unit)
            for m in forecast.measurements]
        session.add(snapshot)
        inserted = 1
        unchanged = 0
    run.records_fetched = 1
    run.records_inserted = inserted
    run.records_unchanged = unchanged
    run.status = "partial" if any(v["null_count"] for v in forecast.quality.values()) else "succeeded"
    run.completed_at = datetime.now(UTC)
    session.flush()
    return {"snapshot_status": "inserted" if inserted else "unchanged",
            "measurements_fetched": len(forecast.measurements),
            "collection_run_id": run.id,
            "collection_status": run.status}


def fail_marine_collection(session: Session, run_id: int, error: Exception) -> None:
    run = session.get(CollectionRun, run_id)
    if run is None:
        raise ValueError(f"Collection run {run_id} does not exist")
    run.status = "failed"
    run.completed_at = datetime.now(UTC)
    run.error_message = f"{type(error).__name__}: {error}"[:4000]
    session.flush()
