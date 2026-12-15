"""End-to-end collection boundary for one configured marine sample location.

The service fetches, validates, normalises and persists data. It deliberately
contains no marine-condition interpretation or risk scoring.
"""
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.connectors.open_meteo.client import OpenMeteoMarineClient, DEFAULT_VARIABLES
from app.connectors.open_meteo.normalizer import normalize_forecast
from app.models import CollectionRun
from app.services.open_meteo_persistence import _source, fail_marine_collection, persist_marine_forecast


def collect_marine_location(session: Session, client: OpenMeteoMarineClient,
                            latitude: float, longitude: float, *,
                            forecast_days: int = 8,
                            variables: tuple[str, ...] = DEFAULT_VARIABLES) -> dict:
    """Collect one point with a durable audit row, then validate and persist it.

    The initial commit is intentional: a network failure must still leave a
    visible failed collection attempt in the database.
    """
    source = _source(session)
    run = CollectionRun(data_source_id=source.id, status="running", started_at=datetime.now(UTC))
    session.add(run)
    session.commit()
    run_id = run.id
    try:
        batch = client.fetch_forecast(latitude, longitude,
                                      forecast_days=forecast_days, variables=variables)
        normalized = normalize_forecast(batch)
        result = persist_marine_forecast(session, normalized, collection_run_id=run_id)
        session.commit()
        return result
    except Exception as exc:
        session.rollback()
        fail_marine_collection(session, run_id, exc)
        session.commit()
        raise
