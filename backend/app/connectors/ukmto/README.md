# UKMTO connector

This connector targets the discovered endpoint:

`https://sccd.royalnavy.mod.uk/api/ukmto/all`

## Important source limitation

The endpoint returned HTTP 200 and structured incident records during the 5 December 2026 feasibility experiment. A later manual retest returned HTTP 403. The endpoint is undocumented, and automated-use permission, freshness, stability and completeness remain unresolved. A successful historical test is not a guarantee of current access.

The client deliberately does not retry aggressively, spoof browser headers, bypass access controls, or silently switch to another endpoint. HTTP 403 is surfaced as `UKMTOAccessDeniedError` so the monitoring workflow can record a failed fetch rather than pretending the source is healthy.

## Responsibilities

- Retrieve the current JSON snapshot when the endpoint permits access.
- Validate the top-level payload shape.
- Preserve the decoded raw records and retrieval timestamp.
- Normalize known fields into source observations without interpreting them as verified events.

## Not implemented here

- Database persistence or fetch-history tables.
- Polling schedules, retries, rate-limit policy or alerting.
- Event extraction, event verification, evidence correlation or company exposure.
- Alternative UKMTO web/PDF collection.

Those belong in subsequent, separately tested steps. Do not use this connector as proof that UKMTO is currently accessible or approved for automated production use.

## Local test

From `backend/`:

```powershell
pytest tests/test_ukmto_client.py tests/test_ukmto_normalizer.py -q
```

Tests use an in-memory HTTP transport. They do not contact UKMTO and do not establish live endpoint availability.
