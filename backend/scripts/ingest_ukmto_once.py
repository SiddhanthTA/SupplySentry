"""Fetch one UKMTO snapshot and persist it to PostgreSQL.

Run from the backend directory:
    python -m scripts.ingest_ukmto_once
"""

from app.connectors.ukmto import UKMTOClient
from app.database.session import SessionLocal
from app.services.ukmto_persistence import (
    fail_ukmto_collection,
    persist_ukmto_batch,
    start_ukmto_collection,
)


def main() -> None:
    # Commit the running audit row before contacting the external source.
    with SessionLocal() as session:
        run_id = start_ukmto_collection(session)
        session.commit()

    try:
        with UKMTOClient() as client:
            batch = client.fetch_incidents()
    except Exception as exc:
        # Record the failed attempt in a separate transaction.
        with SessionLocal() as session:
            fail_ukmto_collection(session, run_id, exc)
            session.commit()
        raise

    with SessionLocal() as session:
        try:
            result = persist_ukmto_batch(
                session, batch, collection_run_id=run_id
            )
            session.commit()
        except Exception:
            session.rollback()
            # The fetch succeeded but persistence failed. Mark the run failed
            # in a fresh transaction so the audit row is not left "running".
            fail_ukmto_collection(session, run_id, RuntimeError("Persistence failed"))
            session.commit()
            raise

    print(f"UKMTO HTTP status: {batch.http_status}")
    print(f"Fetched at: {batch.fetched_at.isoformat()}")
    print(f"Records fetched: {result['records_fetched']}")
    print(f"New observation versions: {result['records_inserted']}")
    print(f"Unchanged observations: {result['records_unchanged']}")
    print(f"Collection run ID: {result['collection_run_id']}")


if __name__ == "__main__":
    main()
