# Open-Meteo Marine - Batch 2 investigation

## Purpose

This is a feasibility investigation, not the production connector. It tests geographic variation in forecast completeness, forecast horizons, null-value patterns, timestamp/array alignment, and short-term repeatability.

## Run

From the repository root, with the project virtual environment active:

\`\`\`powershell
python experiments/open_meteo/batch2_geographic_horizon.py
\`\`\`

Dependency: \`requests\` (already used by the backend UKMTO connector).

## Test design

1. Request 16 forecast days at ten exploratory coordinates, including Gulf of Suez, Red Sea, Eastern Mediterranean and Western Mediterranean samples.
2. Compare 8, 10, 12 and 16 forecast days at East China Sea and Gulf of Suez samples.
3. Repeat 8-day requests at Gulf of Suez, Eastern Mediterranean and Western Mediterranean samples.

All requests ask for the same eleven hourly marine variables as Batch 1 and use UTC plus \`cell_selection=sea\`.

Coordinates are exploratory sample points, not navigational waypoints. A successful HTTP response does not imply complete values. Nulls are counted and preserved; they are never replaced with zero. Requested coordinates and API-returned grid coordinates are recorded separately.

## Output

Results are written to \`experiments/open_meteo/results_batch2/\`:
- One raw JSON file per test where the response is valid JSON.
- \`batch2_summary.json\` with status, timing, coordinate, timestamp, array-alignment, per-variable completeness and consecutive-null-range details.

The script does not change application code or write to the database.
