"""Persistence and audit lifecycle for UKMTO source observations."""

import hashlib
import json
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.ukmto.client import UKMTOFetchBatch
from app.connectors.ukmto.normalizer import normalize_record
from app.models import CollectionRun, DataSource, SourceObservation

UKMTO_SOURCE_KEY = "ukmto"
UKMTO_SOURCE_NAME = "UKMTO"
UKMTO_ENDPOINT = "https://sccd.royalnavy.mod.uk/api/ukmto/all"


def _get_or_create_source(session: Session) -> DataSource:
    source = session.scalar(
        select(DataSource).where(DataSource.source_key == UKMTO_SOURCE_KEY)
    )
    if source is None:
        source = DataSource(
            source_key=UKMTO_SOURCE_KEY,
            name=UKMTO_SOURCE_NAME,
            base_url=UKMTO_ENDPOINT,
        )
        session.add(source)
        session.flush()
    return source


def start_ukmto_collection(session: Session) -> int:
    """Create a durable running audit row before making the network request.

    The caller must commit this row before fetching so failures are auditable.
    """
    source = _get_or_create_source(session)
    run = CollectionRun(
        data_source_id=source.id,
        status="running",
        started_at=datetime.now(UTC),
    )
    session.add(run)
    session.flush()
    return run.id


def fail_ukmto_collection(session: Session, run_id: int, error: Exception) -> None:
    """Mark an existing collection run failed without storing a traceback."""
    run = session.get(CollectionRun, run_id)
    if run is None:
        raise ValueError(f"Collection run {run_id} does not exist")
    run.status = "failed"
    run.completed_at = datetime.now(UTC)
    run.error_message = f"{error.__class__.__name__}: {error}"[:4000]
    session.flush()


def _payload_hash(raw_record: dict) -> str:
    """Hash canonical JSON so key ordering does not create false versions."""
    canonical = json.dumps(
        raw_record,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def persist_ukmto_batch(
    session: Session, batch: UKMTOFetchBatch, *, collection_run_id: int | None = None
) -> dict[str, int]:
    """Persist one fetched batch; caller owns the transaction.

    If collection_run_id is supplied, complete that previously committed run.
    Otherwise create a run here for backwards-compatible direct service use.
    """
    source = _get_or_create_source(session)
    if collection_run_id is None:
        run = CollectionRun(
            data_source_id=source.id,
            status="running",
            started_at=batch.fetched_at,
        )
        session.add(run)
        session.flush()
    else:
        run = session.get(CollectionRun, collection_run_id)
        if run is None:
            raise ValueError(f"Collection run {collection_run_id} does not exist")
        if run.data_source_id != source.id or run.status != "running":
            raise ValueError("Collection run must be a running UKMTO collection")
    
    inserted = 0
    unchanged = 0
    seen_in_batch: set[str] = set()

    for raw_record in batch.records:
        observation = normalize_record(
            raw_record,
            source_url=batch.source_url,
            fetched_at=batch.fetched_at,
        )
        digest = _payload_hash(observation.raw_record)
        if digest in seen_in_batch:
            unchanged += 1
            continue
        seen_in_batch.add(digest)

        existing = session.scalar(
            select(SourceObservation).where(
                SourceObservation.data_source_id == source.id,
                SourceObservation.payload_sha256 == digest,
            )
        )
        if existing is not None:
            existing.last_seen_at = batch.fetched_at
            existing.seen_count += 1
            existing.last_collection_run_id = run.id
            unchanged += 1
            continue

        session.add(
            SourceObservation(
                data_source_id=source.id,
                source_record_id=observation.source_record_id,
                source_reference=observation.source_reference,
                source_url=observation.source_url,
                fetched_at=observation.fetched_at,
                source_created_at=observation.source_created_at,
                incident_at=observation.incident_at,
                category=observation.category,
                description=observation.description,
                latitude=observation.latitude,
                longitude=observation.longitude,
                raw_record=observation.raw_record,
                payload_sha256=digest,
                first_seen_at=batch.fetched_at,
                last_seen_at=batch.fetched_at,
                seen_count=1,
                first_collection_run_id=run.id,
                last_collection_run_id=run.id,
            )
        )
        inserted += 1

    run.records_fetched = len(batch.records)
    run.records_inserted = inserted
    run.records_unchanged = unchanged
    run.status = "succeeded"
    run.completed_at = datetime.now(UTC)
    run.error_message = None
    session.flush()

    return {
        "records_fetched": len(batch.records),
        "records_inserted": inserted,
        "records_unchanged": unchanged,
        "collection_run_id": run.id,
    }
