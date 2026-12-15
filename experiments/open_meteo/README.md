# Open-Meteo Marine feasibility investigations

These scripts are exploratory feasibility tests, not the production connector. They do not modify application code or write to the project database.

Dependency: `requests` (already used by the backend UKMTO connector). Run commands from the repository root with the project virtual environment active.

## Batch 2: Geographic coverage and forecast horizon

Run:

```powershell
python experiments/open_meteo/batch2_geographic_horizon.py
```

Tests:
1. Request 16 forecast days at ten exploratory coordinates, including Gulf of Suez, Red Sea and Mediterranean samples.
2. Compare 8, 10, 12 and 16 forecast days at East China Sea and Gulf of Suez samples.
3. Repeat 8-day requests at Gulf of Suez, Eastern Mediterranean and Western Mediterranean samples.

All requests ask for eleven hourly marine variables and use UTC plus `cell_selection=sea`.

Output: `experiments/open_meteo/results_batch2/`, containing raw JSON responses and `batch2_summary.json`.

## Batch 3: Missing-data and grid-selection investigation

Run:

```powershell
python experiments/open_meteo/batch3_missing_data_investigation.py
```

Tests:
1. Re-test the original Gulf of Suez and Western Mediterranean points.
2. Test nearby exploratory points around each of those locations.
3. Include Eastern Mediterranean and Suez southern-approach reference points.
4. Compare the documented `cell_selection` modes: `sea`, `nearest` and `land`.
5. Request eight forecast days for all eleven hourly variables at each point/mode combination.

The batch performs 30 sequential requests. A short pause is included between requests. It records HTTP status, response shape, returned grid coordinates, elevation, timestamps, array alignment, per-variable units and non-null/null counts. Raw JSON responses are retained for inspection.

**Important interpretation rules**
- `sea` prefers a sea grid cell; `nearest` selects the nearest possible grid cell; `land` prefers a land grid cell. These are documented API selection modes.
- Land-mode results are diagnostic only. They must not be treated as marine forecasts or used as substitutes for missing sea data.
- A change in returned grid coordinates does not prove that the selected cell is suitable for the intended marine use.
- Null values are counted and preserved, never replaced with zero.
- Requested coordinates and API-returned grid coordinates are recorded separately.
- Coordinates are exploratory samples, not navigational waypoints or vessel positions.
- An HTTP 200 response does not imply complete or operationally useful forecast values.
- The script does not silently substitute another coordinate, infer vessel position, or write to the database.

Output: `experiments/open_meteo/results_batch3/`, containing one raw JSON response per valid JSON response and `batch3_summary.json`.

## Shared limitations

These tests establish API response behaviour for the tested locations and collection times only. They do not establish forecast accuracy, long-term availability, navigational safety, vessel delays, or permission for commercial/production use. Re-check current Open-Meteo documentation and applicable terms before operational use.

Official API documentation: https://open-meteo.com/en/docs/marine-weather-api
