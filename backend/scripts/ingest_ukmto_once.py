"""Fetch one UKMTO snapshot and persist it to PostgreSQL.

Run from the backend directory:
    python -m scripts.ingest_ukmto_once
"""

from app.connectors.ukmto import UKMTOClient
from app.database.session import SessionLocal
from app.services.ukmto_persistence import persist_ukmto_batch


def main() -> None:
    with UKMTOClient() as client:
        batch = client.fetch_incidents()

    with SessionLocal() as session:
        try:
            result = persist_ukmto_batch(session, batch)
            session.commit()
        except Exception:
            session.rollback()
            raise

    print(f"UKMTO HTTP status: {batch.http_status}")
    print(f"Fetched at: {batch.fetched_at.isoformat()}")
    print(f"Records fetched: {result['records_fetched']}")
    print(f"New observation versions: {result['records_inserted']}")
    print(f"Unchanged observations: {result['records_unchanged']}")
    print(f"Collection run ID: {result['collection_run_id']}")


if __name__ == "__main__":
    main()
