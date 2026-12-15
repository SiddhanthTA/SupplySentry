from datetime import UTC, datetime

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.connectors.ukmto.client import UKMTOFetchBatch
from app.models import CollectionRun, DataSource, SourceObservation
from app.services.ukmto_persistence import (
    fail_ukmto_collection,
    persist_ukmto_batch,
    start_ukmto_collection,
)


def _batch(records: list[dict], fetched_at: datetime) -> UKMTOFetchBatch:
    return UKMTOFetchBatch(
        source_url="https://sccd.royalnavy.mod.uk/api/ukmto/all",
        fetched_at=fetched_at,
        http_status=200,
        records=records,
        raw_payload=records,
    )


def _session() -> Session:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    from app.database.base import Base

    Base.metadata.create_all(engine)
    return Session(engine)


def test_persist_batch_inserts_observations_and_collection_run():
    session = _session()
    fetched_at = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
    raw = {
        "sitecoreId": "record-1",
        "incidentNumber": "12",
        "utcDateCreated": "2026-12-14T08:00:00Z",
        "utcDateOfIncident": "2026-12-13T20:00:00Z",
        "incidentTypeName": "Attack",
        "otherDetails": "Original source narrative",
        "locationLatitude": "12.5",
        "locationLongitude": "54.25",
    }

    result = persist_ukmto_batch(session, _batch([raw], fetched_at))
    session.commit()

    observation = session.scalar(select(SourceObservation))
    run = session.scalar(select(CollectionRun))
    source = session.scalar(select(DataSource))

    assert result["records_fetched"] == 1
    assert result["records_inserted"] == 1
    assert result["records_unchanged"] == 0
    assert source is not None and source.source_key == "ukmto"
    assert run is not None and run.status == "succeeded"
    assert observation is not None
    assert observation.source_record_id == "record-1"
    assert observation.source_reference == "12"
    assert observation.description == "Original source narrative"
    assert observation.raw_record == raw
    assert observation.latitude == 12.5
    assert observation.longitude == 54.25
    session.close()


def test_repeated_identical_payload_is_not_inserted_twice():
    session = _session()
    raw = {"sitecoreId": "record-2", "incidentNumber": "13", "otherDetails": "Same"}
    first_time = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
    second_time = datetime(2026, 12, 15, 10, 15, tzinfo=UTC)

    first = persist_ukmto_batch(session, _batch([raw], first_time))
    session.commit()
    second = persist_ukmto_batch(session, _batch([raw], second_time))
    session.commit()

    observation_count = session.scalar(
        select(func.count()).select_from(SourceObservation)
    )
    observation = session.scalar(select(SourceObservation))
    run_count = session.scalar(select(func.count()).select_from(CollectionRun))

    assert first["records_inserted"] == 1
    assert second["records_inserted"] == 0
    assert second["records_unchanged"] == 1
    assert observation_count == 1
    assert observation is not None
    assert observation.seen_count == 2
    assert observation.last_seen_at.replace(tzinfo=UTC) == second_time
    assert run_count == 2
    session.close()


def test_changed_payload_is_preserved_as_a_new_observation_version():
    session = _session()
    first_record = {"sitecoreId": "record-3", "incidentNumber": "14", "otherDetails": "Initial"}
    changed_record = {
        "sitecoreId": "record-3",
        "incidentNumber": "14",
        "otherDetails": "Updated narrative",
    }
    fetched_at = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)

    persist_ukmto_batch(session, _batch([first_record], fetched_at))
    session.commit()
    result = persist_ukmto_batch(
        session,
        _batch([changed_record], datetime(2026, 12, 15, 10, 30, tzinfo=UTC)),
    )
    session.commit()

    observations = list(
        session.scalars(
            select(SourceObservation).order_by(SourceObservation.id)
        )
    )

    assert result["records_inserted"] == 1
    assert len(observations) == 2
    assert observations[0].description == "Initial"
    assert observations[1].description == "Updated narrative"
    assert observations[0].source_record_id == observations[1].source_record_id
    session.close()



def test_failed_collection_attempt_is_recorded_with_error():
    session = _session()
    run_id = start_ukmto_collection(session)
    session.commit()

    fail_ukmto_collection(
        session, run_id, TimeoutError("UKMTO request timed out")
    )
    session.commit()

    run = session.get(CollectionRun, run_id)
    assert run is not None
    assert run.status == "failed"
    assert run.completed_at is not None
    assert run.error_message == "TimeoutError: UKMTO request timed out"
    assert run.records_fetched == 0
    assert run.records_inserted == 0
    session.close()
