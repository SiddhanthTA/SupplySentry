"""
SupplySentry - Open-Meteo Marine Batch 2 investigation.

Exploratory testing only. This script does not modify application code or
write to the project database.

Run from the repository root:
    python experiments/open_meteo/batch2_geographic_horizon.py

Outputs:
    experiments/open_meteo/results_batch2/*.json
    experiments/open_meteo/results_batch2/batch2_summary.json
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
OUTPUT_DIR = ROOT / "results_batch2"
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

# Exploratory coordinates only, not navigational waypoints.
LOCATIONS = [
    {"name": "east_china_sea", "latitude": 30.0, "longitude": 125.0},
    {"name": "south_china_sea", "latitude": 15.0, "longitude": 115.0},
    {"name": "indian_ocean", "latitude": 5.0, "longitude": 75.0},
    {"name": "arabian_sea", "latitude": 15.0, "longitude": 60.0},
    {"name": "mediterranean_reference", "latitude": 35.0, "longitude": 20.0},
    {"name": "gulf_of_suez", "latitude": 29.5, "longitude": 32.5},
    {"name": "red_sea", "latitude": 20.0, "longitude": 38.0},
    {"name": "eastern_mediterranean", "latitude": 34.0, "longitude": 28.0},
    {"name": "western_mediterranean", "latitude": 35.0, "longitude": 10.0},
    {"name": "suez_southern_approach", "latitude": 27.0, "longitude": 34.0},
]

HORIZON_LOCATIONS = [
    LOCATIONS[0],  # East China Sea, for comparison with Batch 1
    LOCATIONS[5],  # Gulf of Suez
]

session = requests.Session()
session.headers.update({"User-Agent": "SupplySentry-Academic-Feasibility/1.0"})

summary: dict[str, Any] = {
    "experiment": "Open-Meteo Marine Batch 2",
    "started_at": datetime.now(timezone.utc).isoformat(),
    "endpoint": BASE_URL,
    "variables": VARIABLES,
    "locations": LOCATIONS,
    "notes": [
        "Coordinates are exploratory sample points, not navigational waypoints.",
        "Null values are counted as missing and are never replaced with zero.",
        "Requested coordinates and API-returned grid coordinates are recorded separately.",
        "An HTTP 200 response does not imply that every forecast value is available.",
    ],
    "tests": [],
}


def safe_filename(value: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in value)


def make_params(location: dict[str, Any], forecast_days: int) -> dict[str, Any]:
    return {
        "latitude": location["latitude"],
        "longitude": location["longitude"],
        "hourly": ",".join(VARIABLES),
        "forecast_days": forecast_days,
        "timezone": "UTC",
        "cell_selection": "sea",
    }


def contiguous_null_ranges(times: list[Any], values: list[Any]) -> list[dict[str, Any]]:
    """Return inclusive timestamp ranges for consecutive null values."""
    ranges: list[dict[str, Any]] = []
    start: int | None = None

    for index, value in enumerate(values):
        if value is None and start is None:
            start = index
        elif value is not None and start is not None:
            ranges.append({
                "start_index": start,
                "end_index": index - 1,
                "start_time": times[start] if start < len(times) else None,
                "end_time": times[index - 1] if index - 1 < len(times) else None,
                "count": index - start,
            })
            start = None

    if start is not None:
        end = len(values) - 1
        ranges.append({
            "start_index": start,
            "end_index": end,
            "start_time": times[start] if start < len(times) else None,
            "end_time": times[end] if end < len(times) else None,
            "count": end - start + 1,
        })

    return ranges


def summarize_response(
    payload: Any,
    requested_location: dict[str, Any],
    requested_days: int,
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {
            "response_shape_valid": False,
            "actual_json_type": type(payload).__name__,
        }

    hourly = payload.get("hourly")
    if not isinstance(hourly, dict):
        return {
            "response_shape_valid": False,
            "actual_json_type": "dict",
            "missing_or_invalid_hourly_object": True,
            "api_error": payload.get("reason"),
        }

    times = hourly.get("time")
    if not isinstance(times, list):
        times = []

    variable_results: dict[str, Any] = {}
    array_lengths: dict[str, int] = {}

    for variable in VARIABLES:
        values = hourly.get(variable)
        if not isinstance(values, list):
            variable_results[variable] = {
                "present": False,
                "unit": payload.get("hourly_units", {}).get(variable),
            }
            continue

        array_lengths[variable] = len(values)
        numeric = [
            value for value in values
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        ]
        null_count = sum(value is None for value in values)
        non_numeric_non_null = sum(
            value is not None
            and not (isinstance(value, (int, float)) and not isinstance(value, bool))
            for value in values
        )

        available_indices = [
            index for index, value in enumerate(values)
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        ]

        variable_results[variable] = {
            "present": True,
            "unit": payload.get("hourly_units", {}).get(variable),
            "array_length": len(values),
            "non_null_numeric_count": len(numeric),
            "null_count": null_count,
            "non_numeric_non_null_count": non_numeric_non_null,
            "first_available_time": (
                times[available_indices[0]]
                if available_indices and available_indices[0] < len(times)
                else None
            ),
            "last_available_time": (
                times[available_indices[-1]]
                if available_indices and available_indices[-1] < len(times)
                else None
            ),
            "first_null_time": (
                times[next(i for i, value in enumerate(values) if value is None)]
                if null_count and next(i for i, value in enumerate(values) if value is None) < len(times)
                else None
            ),
            "first_five_values": values[:5],
            "last_five_values": values[-5:],
            "consecutive_null_ranges": contiguous_null_ranges(times, values),
        }

    lengths = {"time": len(times), **array_lengths}
    alignment = all(length == len(times) for length in array_lengths.values())

    return {
        "response_shape_valid": True,
        "requested_location": requested_location,
        "api_returned_grid_coordinates": {
            "latitude": payload.get("latitude"),
            "longitude": payload.get("longitude"),
        },
        "coordinate_difference_degrees": {
            "latitude": (
                payload.get("latitude") - requested_location["latitude"]
                if isinstance(payload.get("latitude"), (int, float)) else None
            ),
            "longitude": (
                payload.get("longitude") - requested_location["longitude"]
                if isinstance(payload.get("longitude"), (int, float)) else None
            ),
        },
        "elevation": payload.get("elevation"),
        "timezone": payload.get("timezone"),
        "utc_offset_seconds": payload.get("utc_offset_seconds"),
        "requested_forecast_days": requested_days,
        "timestamp_count": len(times),
        "first_timestamp": times[0] if times else None,
        "last_timestamp": times[-1] if times else None,
        "timestamp_interval_sample": times[:3],
        "array_lengths": lengths,
        "all_variable_arrays_align_with_time": alignment,
        "hourly_variables": variable_results,
    }


def run_test(
    test_name: str,
    location: dict[str, Any],
    forecast_days: int,
) -> None:
    print(f"\n[{test_name}] {location['name']} | {forecast_days} days")
    requested_at = datetime.now(timezone.utc).isoformat()
    started = time.perf_counter()

    test_result: dict[str, Any] = {
        "test_name": test_name,
        "requested_at": requested_at,
        "requested_location": location,
        "requested_forecast_days": forecast_days,
    }

    try:
        response = session.get(
            BASE_URL,
            params=make_params(location, forecast_days),
            timeout=(10, 45),
        )
        elapsed = round(time.perf_counter() - started, 3)

        test_result.update({
            "http_status": response.status_code,
            "elapsed_seconds": elapsed,
            "response_bytes": len(response.content),
            "final_url": response.url,
            "response_content_type": response.headers.get("Content-Type"),
        })

        try:
            payload = response.json()
        except ValueError:
            test_result.update({
                "json_valid": False,
                "response_text_sample": response.text[:1500],
            })
            print(f"HTTP {response.status_code}; invalid JSON; {elapsed}s")
            summary["tests"].append(test_result)
            return

        test_result["json_valid"] = True

        raw_path = OUTPUT_DIR / f"{safe_filename(test_name)}.json"
        raw_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        test_result["raw_response_file"] = raw_path.name

        if response.ok:
            test_result["analysis"] = summarize_response(
                payload, location, forecast_days
            )
            analysis = test_result["analysis"]
            print(
                f"HTTP {response.status_code}; "
                f"{analysis.get('timestamp_count', 0)} timestamps; "
                f"{elapsed}s"
            )
        else:
            test_result["api_error"] = payload
            print(f"HTTP {response.status_code}; API error; {elapsed}s")

    except requests.RequestException as exc:
        test_result.update({
            "exception": type(exc).__name__,
            "error": str(exc),
            "elapsed_seconds": round(time.perf_counter() - started, 3),
        })
        print(f"Request exception: {exc}")

    summary["tests"].append(test_result)
    time.sleep(0.5)


def main() -> None:
    print("=" * 72)
    print("SUPPLYSENTRY - OPEN-METEO MARINE BATCH 2")
    print("=" * 72)

    # A. Compare 16-day coverage across the original and additional locations.
    print("\nA. GEOGRAPHIC COVERAGE: 16-DAY REQUESTS")
    for location in LOCATIONS:
        run_test(
            f"geography_16d_{location['name']}",
            location,
            16,
        )

    # B. Compare forecast horizons at two geographically different points.
    print("\nB. FORECAST HORIZON COMPARISON")
    for location in HORIZON_LOCATIONS:
        for days in [8, 10, 12, 16]:
            run_test(
                f"horizon_{days}d_{location['name']}",
                location,
                days,
            )

    # C. Repeat critical corridor samples to observe short-term consistency.
    print("\nC. REPEATED REQUESTS AT CRITICAL LOCATIONS")
    for location in [LOCATIONS[5], LOCATIONS[7], LOCATIONS[8]]:
        for repeat_number in [1, 2]:
            run_test(
                f"repeat_{repeat_number}_{location['name']}",
                location,
                8,
            )

    summary["finished_at"] = datetime.now(timezone.utc).isoformat()
    summary["test_count"] = len(summary["tests"])

    summary_path = OUTPUT_DIR / "batch2_summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    successful = sum(
        1 for test in summary["tests"]
        if test.get("http_status") == 200
        and test.get("analysis", {}).get("response_shape_valid")
    )
    failed = len(summary["tests"]) - successful

    print("\n" + "=" * 72)
    print("BATCH 2 COMPLETED")
    print("=" * 72)
    print(f"Total tests: {len(summary['tests'])}")
    print(f"HTTP 200 + valid response shape: {successful}")
    print(f"Other outcomes (including expected API errors): {failed}")
    print(f"Output directory: {OUTPUT_DIR.resolve()}")
    print(f"Summary: {summary_path.resolve()}")


if __name__ == "__main__":
    main()
