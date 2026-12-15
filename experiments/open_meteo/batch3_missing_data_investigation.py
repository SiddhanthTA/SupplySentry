"""
SupplySentry - Open-Meteo Marine Batch 3: missing-data investigation.

Exploratory feasibility test only. Does not modify application code or the DB.

Run from the repository root:
    python experiments/open_meteo/batch3_missing_data_investigation.py

Outputs:
    experiments/open_meteo/results_batch3/*.json
    experiments/open_meteo/results_batch3/batch3_summary.json

This batch compares the documented cell_selection modes (sea, nearest, land)
at the original missing-data points, nearby exploratory points, and two
reference points. Land mode is diagnostic only and must not be interpreted
as marine conditions.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

BASE_URL = "https://marine-api.open-meteo.com/v1/marine"
ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "results_batch3"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

VARIABLES = [
    "wave_height",
    "wave_direction",
    "wave_period",
    "wind_wave_height",
    "wind_wave_period",
    "swell_wave_height",
    "swell_wave_period",
    "ocean_current_velocity",
    "ocean_current_direction",
    "sea_surface_temperature",
    "sea_level_height_msl",
]

FORECAST_DAYS = 8
CELL_SELECTIONS = ["sea", "nearest", "land"]

# Exploratory points only. These are not navigational waypoints and do not
# represent a validated route corridor or vessel position.
LOCATIONS = [
    # Gulf of Suez: original Batch 2 point plus nearby samples.
    {"name": "gulf_suez_original", "area": "gulf_of_suez", "latitude": 29.5, "longitude": 32.5},
    {"name": "gulf_suez_northwest", "area": "gulf_of_suez", "latitude": 29.6, "longitude": 32.4},
    {"name": "gulf_suez_southeast", "area": "gulf_of_suez", "latitude": 29.4, "longitude": 32.6},
    {"name": "gulf_suez_south", "area": "gulf_of_suez", "latitude": 29.2, "longitude": 32.5},

    # Western Mediterranean: original Batch 2 point plus nearby samples.
    {"name": "western_med_original", "area": "western_mediterranean", "latitude": 35.0, "longitude": 10.0},
    {"name": "western_med_west", "area": "western_mediterranean", "latitude": 35.0, "longitude": 9.7},
    {"name": "western_med_east", "area": "western_mediterranean", "latitude": 35.0, "longitude": 10.3},
    {"name": "western_med_south", "area": "western_mediterranean", "latitude": 34.7, "longitude": 10.0},

    # Positive/reference samples from Batch 2.
    {"name": "eastern_med_reference", "area": "reference", "latitude": 34.0, "longitude": 28.0},
    {"name": "suez_approach_reference", "area": "reference", "latitude": 27.0, "longitude": 34.0},
]

session = requests.Session()
session.headers.update({"User-Agent": "SupplySentry-Academic-Feasibility/1.0"})

summary: dict[str, Any] = {
    "experiment": "Open-Meteo Marine Batch 3 - Missing-data investigation",
    "started_at": datetime.now(timezone.utc).isoformat(),
    "endpoint": BASE_URL,
    "forecast_days": FORECAST_DAYS,
    "cell_selection_modes": CELL_SELECTIONS,
    "variables": VARIABLES,
    "locations": LOCATIONS,
    "test_count_expected": len(LOCATIONS) * len(CELL_SELECTIONS),
    "notes": [
        "Coordinates are exploratory samples, not navigational waypoints.",
        "The three cell_selection modes are compared as documented API options.",
        "Land-mode responses are diagnostic only and are not marine forecasts.",
        "Null values remain null and are counted as missing, never changed to zero.",
        "Requested coordinates and API-returned grid coordinates are recorded separately.",
        "A returned grid cell is not a vessel position.",
        "HTTP success does not imply that marine variables contain usable values.",
        "No nearest-cell substitution is performed by this script.",
    ],
    "tests": [],
}


def numeric_counts(values: Any) -> dict[str, int]:
    if not isinstance(values, list):
        return {"array_length": 0, "non_null_numeric_count": 0, "null_count": 0, "non_numeric_non_null_count": 0}
    numeric = sum(isinstance(value, (int, float)) and not isinstance(value, bool) for value in values)
    nulls = sum(value is None for value in values)
    return {
        "array_length": len(values),
        "non_null_numeric_count": numeric,
        "null_count": nulls,
        "non_numeric_non_null_count": len(values) - numeric - nulls,
    }


def analyze_response(payload: Any, location: dict[str, Any], mode: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "response_shape_valid": False,
        "requested_location": location,
        "cell_selection": mode,
    }
    if not isinstance(payload, dict):
        result["shape_error"] = "Top-level JSON response is not an object."
        return result

    result["api_returned_grid_coordinates"] = {
        "latitude": payload.get("latitude"),
        "longitude": payload.get("longitude"),
    }
    result["elevation"] = payload.get("elevation")
    result["timezone"] = payload.get("timezone")
    hourly = payload.get("hourly")
    if not isinstance(hourly, dict):
        result["shape_error"] = "Missing or invalid hourly object."
        return result

    times = hourly.get("time")
    if not isinstance(times, list):
        result["shape_error"] = "Missing or invalid hourly.time array."
        return result

    result["response_shape_valid"] = True
    result["timestamp_count"] = len(times)
    result["first_timestamp"] = times[0] if times else None
    result["last_timestamp"] = times[-1] if times else None
    result["all_variable_arrays_align_with_time"] = True
    result["hourly_variables"] = {}

    for variable in VARIABLES:
        values = hourly.get(variable)
        counts = numeric_counts(values)
        counts["present"] = isinstance(values, list)
        counts["unit"] = (payload.get("hourly_units") or {}).get(variable)
        counts["aligns_with_time"] = isinstance(values, list) and len(values) == len(times)
        if not counts["aligns_with_time"]:
            result["all_variable_arrays_align_with_time"] = False
        if isinstance(values, list):
            available_indices = [
                index for index, value in enumerate(values)
                if isinstance(value, (int, float)) and not isinstance(value, bool)
            ]
            counts["first_available_time"] = times[available_indices[0]] if available_indices else None
            counts["last_available_time"] = times[available_indices[-1]] if available_indices else None
            counts["first_five_values"] = values[:5]
        result["hourly_variables"][variable] = counts

    return result


def run_test(location: dict[str, Any], mode: str, index: int) -> dict[str, Any]:
    test_name = f"{location['name']}__{mode}"
    params = {
        "latitude": location["latitude"],
        "longitude": location["longitude"],
        "hourly": ",".join(VARIABLES),
        "forecast_days": FORECAST_DAYS,
        "timezone": "UTC",
        "cell_selection": mode,
    }

    record: dict[str, Any] = {
        "test_name": test_name,
        "requested_at": datetime.now(timezone.utc).isoformat(),
        "requested_location": location,
        "requested_forecast_days": FORECAST_DAYS,
        "cell_selection": mode,
    }

    started = time.perf_counter()
    try:
        response = session.get(BASE_URL, params=params, timeout=25)
        record["http_status"] = response.status_code
        record["elapsed_seconds"] = round(time.perf_counter() - started, 3)
        record["response_bytes"] = len(response.content)
        record["final_url"] = response.url
        record["response_content_type"] = response.headers.get("Content-Type")
        try:
            payload = response.json()
            record["json_valid"] = True
            record["analysis"] = analyze_response(payload, location, mode)
            raw_path = OUTPUT_DIR / f"{test_name}.json"
            raw_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            record["raw_response_file"] = raw_path.name
        except ValueError:
            record["json_valid"] = False
            record["response_text_excerpt"] = response.text[:1000]
            record["analysis"] = {"response_shape_valid": False, "shape_error": "Response was not valid JSON."}
    except requests.RequestException as exc:
        record["http_status"] = None
        record["elapsed_seconds"] = round(time.perf_counter() - started, 3)
        record["json_valid"] = False
        record["error"] = f"{type(exc).__name__}: {exc}"
        record["analysis"] = {"response_shape_valid": False, "shape_error": "Request failed before a valid response."}

    summary["tests"].append(record)
    status = record.get("http_status")
    analysis = record.get("analysis", {})
    hourly = analysis.get("hourly_variables", {})
    wave = hourly.get("wave_height", {})
    wave_count = wave.get("non_null_numeric_count", 0)
    print(
        f"[{index:02d}/{summary['test_count_expected']}] {test_name} | "
        f"HTTP {status} | grid={analysis.get('api_returned_grid_coordinates')} | "
        f"wave_height={wave_count}/{FORECAST_DAYS * 24} | "
        f"{record.get('elapsed_seconds', 0):.3f}s"
    )
    return record


def main() -> None:
    print("=" * 72)
    print("SUPPLYSENTRY - OPEN-METEO MARINE BATCH 3")
    print("=" * 72)
    print(f"Locations: {len(LOCATIONS)} | modes: {', '.join(CELL_SELECTIONS)}")
    print(f"Expected requests: {summary['test_count_expected']}")
    print("Land mode is diagnostic only, not a marine forecast.")
    print()

    index = 0
    for location in LOCATIONS:
        for mode in CELL_SELECTIONS:
            index += 1
            run_test(location, mode, index)
            time.sleep(0.2)

    valid_http_json = sum(
        test.get("http_status") == 200 and test.get("json_valid") is True
        for test in summary["tests"]
    )
    valid_shapes = sum(
        test.get("analysis", {}).get("response_shape_valid") is True
        for test in summary["tests"]
    )
    summary["completed_at"] = datetime.now(timezone.utc).isoformat()
    summary["totals"] = {
        "tests_attempted": len(summary["tests"]),
        "http_200_valid_json": valid_http_json,
        "valid_response_shapes": valid_shapes,
        "other_outcomes": len(summary["tests"]) - valid_http_json,
    }

    summary_path = OUTPUT_DIR / "batch3_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print()
    print("=" * 72)
    print("BATCH 3 COMPLETED")
    print("=" * 72)
    print(f"Tests attempted: {len(summary['tests'])}")
    print(f"HTTP 200 + valid JSON: {valid_http_json}")
    print(f"Valid response shapes: {valid_shapes}")
    print(f"Summary: {summary_path}")


if __name__ == "__main__":
    main()
