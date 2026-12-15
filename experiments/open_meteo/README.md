# Open-Meteo Marine feasibility investigations

These scripts are exploratory feasibility tests, not the production connector. They do not modify application code or write to the project database.

Dependency: \`requests\` (already used by the backend UKMTO connector). Run commands from the repository root with the project virtual environment active.

## Batch 2: Geographic coverage and forecast horizon

Run:

\`\`\`powershell
python experiments/open_meteo/batch2_geographic_horizon.py
\`\`\`

Tests:
1. Request 16 forecast days at ten exploratory coordinates, including Gulf of Suez, Red Sea and Mediterranean samples.
2. Compare 8, 10, 12 and 16 forecast days at East China Sea and Gulf of Suez samples.
3. Repeat 8-day requests at Gulf of Suez, Eastern Mediterranean and Western Mediterranean samples.

All requests ask for eleven hourly marine variables and use UTC plus \`cell_selection=sea\`.

Output: \`experiments/open_meteo/results_batch2/\`, containing raw JSON responses and \`batch2_summary.json\`.

## Batch 3: Missing-data and grid-selection investigation

Run:

\`\`\`powershell
python experiments/open_meteo/batch3_missing_data_investigation.py
\`\`\`

Tests:
1. Re-test the original Gulf of Suez and Western Mediterranean points.
2. Test nearby exploratory points around each of those locations.
3. Include Eastern Mediterranean and Suez southern-approach reference points.
4. Compare the documented \`cell_selection\` modes: \`sea\`, \`nearest\` and \`land\`.
5. Request eight forecast days for all eleven hourly variables at each point/mode combination.

The batch performs 30 sequential requests. A short pause is included between requests. It records HTTP status, response shape, returned grid coordinates, elevation, timestamps, array alignment, per-variable units and non-null/null counts. Raw JSON responses are retained for inspection.

**Important interpretation rules**
- \`sea\` prefers a sea grid cell; \`nearest\` selects the nearest possible grid cell; \`land\` prefers a land grid cell. These are documented API selection modes.
- Land-mode results are diagnostic only. They must not be treated as marine forecasts or used as substitutes for missing sea data.
- A change in returned grid coordinates does not prove that the selected cell is suitable for the intended marine use.
- Null values are counted and preserved, never replaced with zero.
- Requested coordinates and API-returned grid coordinates are recorded separately.
- Coordinates are exploratory samples, not navigational waypoints or vessel positions.
- An HTTP 200 response does not imply complete or operationally useful forecast values.
- The script does not silently substitute another coordinate, infer vessel position, or write to the database.

Output: \`experiments/open_meteo/results_batch3/\`, containing one raw JSON response per valid JSON response and \`batch3_summary.json\`.

## Batch 4: Route-corridor coverage validation

Run:

\`\`\`powershell
python experiments/open_meteo/batch4_route_coverage.py
\`\`\`

Purpose: check whether the marine variables tested so far are available at representative offshore sample points along both intended East Asia-to-Europe corridors:
- Suez corridor: East China Sea, South China Sea, Singapore region, Indian Ocean, Arabian Sea, Gulf of Aden, Red Sea, Suez southern approach, Mediterranean and eastern Atlantic.
- Cape corridor: East China Sea, South China Sea, Singapore region, Indian Ocean, southern Indian Ocean, waters south of Africa, South Atlantic and North Atlantic.

The batch performs 26 sequential requests (14 Suez-corridor samples and 12 Cape-corridor samples). Each request uses an eight-day forecast, UTC and \`cell_selection=sea\`, and requests all eleven hourly variables.

For every sample it records HTTP status, response shape, requested and returned coordinates, elevation, timestamps, array alignment, per-variable units, numeric/null counts and raw JSON. The summary also calculates aggregate completeness per variable for each corridor.

**Important interpretation rules**
- Coordinates are representative offshore samples for feasibility testing. They are not validated vessel tracks, port calls, waypoints or navigational recommendations.
- The Suez Canal itself is not treated as a resolvable open-water forecast point. This test samples the southern approach and nearby broad corridor instead.
- Some samples are shared between the two broad route corridors. This makes the corridor summaries useful for coverage comparison, not independent route-performance measurements.
- \`cell_selection=sea\` is used consistently. The API-returned grid coordinates must still be checked; a requested coordinate is not proof of the returned cell's suitability.
- Null values remain null. A missing variable must not be interpreted as zero or as safe conditions.
- Aggregate completeness is a descriptive measure of returned values, not a forecast-accuracy score or risk score.
- The test does not calculate route geometry, ETA, navigational safety, shipment delay, or commercial-use permission.

Output: \`experiments/open_meteo/results_batch4/\`, containing one raw JSON response per valid JSON response and \`batch4_summary.json\`.

## Shared limitations

These tests establish API response behaviour for the tested locations and collection times only. They do not establish forecast accuracy, long-term availability, navigational safety, vessel delays, or permission for commercial/production use. Re-check current Open-Meteo documentation and applicable terms before operational use.

Official API documentation: https://open-meteo.com/en/docs/marine-weather-api


## Batch 5: Temporal consistency and forecast revisions

Run the same script on multiple collection dates:

```powershell
python experiments/open_meteo/batch5_temporal_consistency.py
```

Purpose: determine whether Open-Meteo returns repeatable data structures and how forecast values for the **same valid timestamps** change between collection sessions. This is a forecast-revision test, not a forecast-accuracy test.

The batch performs four sequential eight-day requests at representative offshore samples:
- East China Sea
- Arabian Sea
- Southern Red Sea
- Southern Indian Ocean

Each request uses UTC, `cell_selection=sea`, and the same eleven hourly marine variables used in earlier batches. The script records collection time, requested coordinates, API-returned grid coordinates, response metadata when present, units, timestamps, values, and null counts.

**Run protocol**
1. Run Batch 5 once and keep the generated output folder.
2. Run the same command again on a later date, ideally at least 24 hours after the first run.
3. Repeat for a third session if practical. Do not delete earlier session files between runs.
4. Inspect `batch5_latest_summary.json` after each run. The first run has no prior session to compare; later runs compare against the latest earlier session found in the output folder.

**Output**
- `results_batch5/session_*.json`: immutable per-run snapshots.
- `results_batch5/batch5_comparison_*.json`: comparison for the current run against the latest prior session.
- `results_batch5/batch5_latest_summary.json`: compact latest-run result.

**Interpretation rules**
- Compare by matching valid timestamp strings, not by array position. Forecast windows advance between collection dates.
- Numeric differences are absolute forecast revisions in each variable's returned unit. The summary reports overlap count, numeric pairs, excluded null/non-numeric pairs, changed pairs, mean absolute revision, and maximum absolute revision.
- A forecast revision is not evidence that either forecast was wrong. Accuracy requires independent observed data, which this experiment does not collect.
- Compare API-returned grid coordinates between sessions. If the grid cell changes, interpret value differences cautiously.
- API metadata is recorded only when returned. Do not assume `generationtime_ms` is a model-run identifier.
- Nulls remain null and are excluded from numeric comparisons.
- These four samples are not continuous route coverage, vessel tracks, or navigational waypoints. The experiment does not infer vessel safety, shipment delays, ETA, or commercial-use permission.
- A single session cannot establish temporal consistency. At least two sessions are needed; three sessions provide a more useful initial check.
