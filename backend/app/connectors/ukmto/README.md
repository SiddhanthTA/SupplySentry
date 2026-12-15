# UKMTO connector

This connector targets the discovered endpoint:

https://sccd.royalnavy.mod.uk/api/ukmto/all

## Current retrieval evidence

On 15 December 2026, a live request using Python requests returned HTTP 200,
321,098 response bytes and 235 JSON records. The response SHA-256 was:

584ac50fb9e350e216e0bc1592d1250018da79b8afc1ea8d9138597765bdc5bf

Earlier live retrievals using requests also returned HTTP 200. In a separate
test from the same local environment, an HTTPX request received HTTP 403.
The connector therefore uses requests based on the observed live behaviour.
This does not establish that the endpoint will always permit access or that
its undocumented contract is stable.

The endpoint is undocumented. Automated-use permission, freshness, stability,
completeness and rate limits remain unresolved. A successful technical
request is not approval for automated production collection. Do not spoof
browser headers, bypass access controls or retry aggressively. HTTP 403 is
surfaced as UKMTOAccessDeniedError so a failed fetch is visible.

## Responsibilities

- Retrieve the current JSON snapshot when the endpoint permits access.
- Validate the top-level payload shape.
- Preserve decoded source records and retrieval timestamp.
- Normalize known fields into source observations without interpreting them
  as verified events.
- Persist source observations and collection-run metadata in PostgreSQL.

## Database persistence

The backend defines `data_sources`, `collection_runs` and `source_observations`.
Raw JSON is retained. Identical payloads are deduplicated by a SHA-256 hash;
a changed payload is stored as a new observation version. The service does not
commit the caller's SQLAlchemy transaction.

From the backend directory, apply the schema migration:

```powershell
alembic upgrade head
```

Then perform one explicit live fetch and persist operation:

```powershell
python -m scripts.ingest_ukmto_once
```

The one-shot command is not a scheduler. It only runs when explicitly invoked.
- Polling schedules, retries, rate-limit policy or alerting.
- Event extraction, event verification, evidence correlation or company
  exposure.
- Alternative UKMTO web/PDF collection.

Those belong in subsequent, separately tested steps. Do not use this
connector as proof that UKMTO is approved for automated production use.

## Local tests

From backend/:

```powershell
pytest tests/test_ukmto_client.py tests/test_ukmto_normalizer.py -v
```

Tests mock requests.Session and do not contact UKMTO. They verify request
handling and payload validation, not live endpoint availability.

## Historical snapshot validation

A separate validation utility checks a previously saved JSON snapshot without
contacting UKMTO or modifying the input file.

From backend/:

```powershell
python -m scripts.validate_ukmto_dataset --input path\to\ukmto.json
```

By default, the report is written to
backend/reports/ukmto_historical_validation.json. Override it with
--output path\to\report.json.

The report covers normalization outcomes, missing/blank key fields, invalid
dates and coordinates, incomplete coordinate pairs, date-order anomalies,
duplicate sitecoreId values, duplicate incidentNumber values, possible
multiple source record IDs sharing an incident reference, and exact raw-record
preservation. A shared incident number with multiple source IDs is only a
candidate update relationship, not proof that the records are updates.

This utility does not extract or verify events, assess shipment exposure, or
establish current UKMTO endpoint availability.
