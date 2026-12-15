"""
SupplySentry - Open-Meteo Marine Batch 4: route-corridor coverage.

Exploratory feasibility test only. This does not modify application code,
write to the database, or calculate navigational routes.

Run from the repository root:
    python experiments/open_meteo/batch4_route_coverage.py

Outputs:
    experiments/open_meteo/results_batch4/*.json
    experiments/open_meteo/results_batch4/batch4_summary.json

The coordinates are representative offshore samples along broad route
corridors. They are not validated vessel tracks, port calls, waypoints,
or navigational recommendations.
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
OUTPUT_DIR = ROOT / "results_batch4"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

FORECAST_DAYS = 8
REQUEST_TIMEOUT_SECONDS = 20
PAUSE_SECONDS = 0.2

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

# Representative offshore samples, not navigational waypoints.
# Samples are intentionally spread along the broad corridor. The narrow
# Suez Canal itself is not treated as a resolvable open-water forecast point.
ROUTE_POINTS = [
    # East Asia -> Europe via Suez
    {
        "route": "suez",
        "sequence": 1,
        "name": "suez_east_china_sea",
        "latitude": 30.0,
        "longitude": 125.0,
    },
    {
        "route": "suez",
        "sequence": 2,
        "name": "suez_south_china_sea",
        "latitude": 15.0,
        "longitude": 115.0,
    },
    {
        "route": "suez",
        "sequence": 3,
        "name": "suez_singapore_east",
        "latitude": 1.5,
        "longitude": 105.5,
    },
    {
        "route": "suez",
        "sequence": 4,
        "name": "suez_indian_ocean",
        "latitude": 0.0,
        "longitude": 85.0,
    },
    {
        "route": "suez",
        "sequence": 5,
        "name": "suez_arabian_sea",
        "latitude": 12.0,
        "longitude": 65.0,
    },
    {
        "route": "suez",
        "sequence": 6,
        "name": "suez_gulf_of_aden",
        "latitude": 12.0,
        "longitude": 48.0,
    },
    {
        "route": "suez",
        "sequence": 7,
        "name": "suez_red_sea_south",
        "latitude": 14.0,
        "longitude": 42.0,
    },
    {
        "route": "suez",
        "sequence": 8,
        "name": "suez_red_sea_central",
        "latitude": 20.0,
        "longitude": 38.0,
    },
    {
        "route": "suez",
        "sequence": 9,
        "name": "suez_southern_approach",
        "latitude": 27.0,
        "longitude": 34.0,
    },
    {
        "route": "suez",
        "sequence": 10,
        "name": "suez_eastern_mediterranean",
        "latitude": 34.0,
        "longitude": 28.0,
    },
    {
        "route": "suez",
        "sequence": 11,
        "name": "suez_central_mediterranean",
        "latitude": 35.0,
        "longitude": 18.0,
    },
    {
        "route": "suez",
        "sequence": 12,
        "name": "suez_western_mediterranean",
        "latitude": 38.0,
        "longitude": 5.0,
    },
    {
        "route": "suez",
        "sequence": 13,
        "name": "suez_gibraltar_approach",
        "latitude": 36.0,
        "longitude": -5.5,
    },
    {
        "route": "suez",
        "sequence": 14,
        "name": "suez_east_atlantic",
        "latitude": 40.0,
        "longitude": -15.0,
    },

    # East Asia -> Europe via Cape of Good Hope
    {
        "route": "cape",
        "sequence": 1,
        "name": "cape_east_china_sea",
        "latitude": 30.0,
        "longitude": 125.0,
    },
    {
        "route": "cape",
        "sequence": 2,
        "name": "cape_south_china_sea",
        "latitude": 15.0,
        "longitude": 115.0,
    },
    {
        "route": "cape",
        "sequence": 3,
        "name": "cape_singapore_east",
        "latitude": 1.5,
        "longitude": 105.5,
    },
    {
        "route": "cape",
        "sequence": 4,
        "name": "cape_equatorial_indian_ocean",
        "latitude": 0.0,
        "longitude": 85.0,
    },
    {
        "route": "cape",
        "sequence": 5,
        "name": "cape_southern_indian_ocean",
        "latitude": -20.0,
        "longitude": 70.0,
    },
    {
        "route": "cape",
        "sequence": 6,
        "name": "cape_southwest_indian_ocean",
        "latitude": -28.0,
        "longitude": 45.0,
    },
    {
        "route": "cape",
        "sequence": 7,
        "name": "cape_south_of_africa",
        "latitude": -35.0,
        "longitude": 20.0,
    },
    {
        "route": "cape",
        "sequence": 8,
        "name": "cape_south_atlantic",
        "latitude": -25.0,
        "longitude": 0.0,
    },
    {
        "route": "cape",
        "sequence": 9,
        "name": "cape_south_atlantic_north",
        "latitude": -5.0,
        "longitude": -15.0,
    },
    {
        "route": "cape",
        "sequence": 10,
        "name": "cape_north_atlantic",
        "latitude": 20.0,
        "longitude": -25.0,
    },
    {
        "route": "cape",
        "sequence": 11,
        "name": "cape_gibraltar_approach",
        "latitude": 36.0,
        "longitude": -5.5,
    },
    {
        "route": "cape",
        "sequence": 12,
        "name": "cape_east_atlantic",
        "latitude": 40.0,
        "longitude": -15.0,
    },
]

session = requests.Session()
session.headers.update({"User-Agent": "SupplySentry-Academic-Feasibility/1.0"})

summary: dict[str, Any] = {
    "experiment": "Open-Meteo Marine Batch 4 - Route-corridor coverage",
    "started_at": datetime.now(timezone.utc).isoformat(),
    "endpoint": BASE_URL,
    "forecast_days": FORECAST_DAYS,
    "cell_selection": "sea",
    "variables": VARIABLES,
    "expected_request_count": len(ROUTE_POINTS),
    "route_points": ROUTE_POINTS,
    "notes": [
        "Coordinates are representative offshore samples, not validated vessel tracks or navigational waypoints.",
        "The Suez Canal itself is not treated as a resolvable open-water forecast point.",
        "Both routes include shared East Asia and Singapore-region corridor samples.",
        "The script uses cell_selection=sea for all requests.",
        "Requested coordinates and API-returned grid coordinates are recorded separately.",
        "Null values remain null and are never replaced with zero.",
        "A valid HTTP response does not imply that forecast variables contain usable values.",
        "Coverage results apply only to these sampled grid cells and this collection time.",
        "This experiment does not validate forecast accuracy, maritime safety, shipment delay, or commercial-use permission.",
    ],
    "tests": [],
}


def safe_filename(value: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in value)


def analyze_response(
    payload: dict[str, Any], requested: dict[str, Any]
) -> dict[str, Any]:
    hourly = payload.get("hourly")
    hourly_units = payload.get("hourly_units", {})
    if not isinstance(hourly, dict):
        return {"response_shape_valid": False, "shape_error": "Missing hourly object."}

    times = hourly.get("time")
    if not isinstance(times, list):
        return {"response_shape_valid": False, "shape_error": "Missing hourly.time array."}

    variables: dict[str, Any] = {}
    arrays_aligned = True

    for variable in VARIABLES:
        values = hourly.get(variable)
        if not isinstance(values, list):
            variables[variable] = {
                "present": False,
                "array_length": None,
                "non_null_numeric_count": 0,
                "null_count": None,
                "non_numeric_non_null_count": None,
                "aligns_with_time": False,
                "unit": hourly_units.get(variable),
            }
            arrays_aligned = False
            continue

        numeric_count = sum(
            isinstance(value, (int, float)) and not isinstance(value, bool)
            for value in values
        )
        null_count = sum(value is None for value in values)
        non_numeric_count = len(values) - numeric_count - null_count
        aligned = len(values) == len(times)
        arrays_aligned = arrays_aligned and aligned

        variables[variable] = {
            "present": True,
            "array_length": len(values),
            "non_null_numeric_count": numeric_count,
            "null_count": null_count,
            "non_numeric_non_null_count": non_numeric_count,
            "completeness_percent": round(
                (numeric_count / len(times)) * 100, 2
            ) if times else None,
            "aligns_with_time": aligned,
            "unit": hourly_units.get(variable),
            "first_five_values": values[:5],
        }

    return {
        "response_shape_valid": True,
        "requested_location": requested,
        "api_returned_grid_coordinates": {
            "latitude": payload.get("latitude"),
            "longitude": payload.get("longitude"),
        },
        "elevation": payload.get("elevation"),
        "timezone": payload.get("timezone"),
        "timestamp_count": len(times),
        "first_timestamp": times[0] if times else None,
        "last_timestamp": times[-1] if times else None,
        "all_variable_arrays_align_with_time": arrays_aligned,
        "hourly_variables": variables,
    }


def collect_one(location: dict[str, Any]) -> dict[str, Any]:
    params = {
        "latitude": location["latitude"],
        "longitude": location["longitude"],
        "hourly": ",".join(VARIABLES),
        "forecast_days": FORECAST_DAYS,
        "timezone": "UTC",
        "cell_selection": "sea",
    }

    record: dict[str, Any] = {
        "test_name": location["name"],
        "route": location["route"],
        "sequence": location["sequence"],
        "requested_at": datetime.now(timezone.utc).isoformat(),
        "requested_location": location,
        "requested_forecast_days": FORECAST_DAYS,
        "cell_selection": "sea",
    }

    try:
        response = session.get(
            BASE_URL, params=params, timeout=REQUEST_TIMEOUT_SECONDS
        )
        record["http_status"] = response.status_code
        record["elapsed_seconds"] = round(response.elapsed.total_seconds(), 3)
        record["response_bytes"] = len(response.content)
        record["response_content_type"] = response.headers.get("Content-Type")

        try:
            payload = response.json()
            record["json_valid"] = isinstance(payload, dict)
        except ValueError:
            payload = None
            record["json_valid"] = False

        if isinstance(payload, dict):
            raw_path = OUTPUT_DIR / f"{safe_filename(location['name'])}.json"
            raw_path.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            record["raw_response_file"] = raw_path.name

            if response.ok:
                record["analysis"] = analyze_response(payload, location)
            else:
                record["api_error"] = payload.get("reason") or payload.get("error")

        else:
            record["error"] = "Response was not a JSON object."

    except requests.RequestException as exc:
        record["http_status"] = None
        record["json_valid"] = False
        record["error"] = f"{type(exc).__name__}: {exc}"

    return record


def build_route_coverage(records: list[dict[str, Any]]) -> dict[str, Any]:
    output: dict[str, Any] = {}

    for route in ("suez", "cape"):
        route_records = [r for r in records if r.get("route") == route]
        variable_totals: dict[str, Any] = {}

        for variable in VARIABLES:
            expected = 0
            numeric = 0
            nulls = 0
            points_with_any_data = 0
            points_tested = 0

            for record in route_records:
                analysis = record.get("analysis", {})
                variable_result = analysis.get("hourly_variables", {}).get(variable)
                if not variable_result or not variable_result.get("present"):
                    continue

                points_tested += 1
                count = variable_result.get("array_length") or 0
                expected += count
                numeric += variable_result.get("non_null_numeric_count") or 0
                nulls += variable_result.get("null_count") or 0
                if (variable_result.get("non_null_numeric_count") or 0) > 0:
                    points_with_any_data += 1

            variable_totals[variable] = {
                "points_with_valid_arrays": points_tested,
                "points_with_any_numeric_data": points_with_any_data,
                "expected_values": expected,
                "non_null_numeric_values": numeric,
                "null_values": nulls,
                "aggregate_completeness_percent": round(
                    (numeric / expected) * 100, 2
                ) if expected else None,
            }

        valid_http = sum(
            r.get("http_status") == 200 and r.get("json_valid") is True
            for r in route_records
        )
        valid_shapes = sum(
            r.get("analysis", {}).get("response_shape_valid") is True
            for r in route_records
        )

        output[route] = {
            "sample_count": len(route_records),
            "http_200_valid_json_count": valid_http,
            "valid_response_shape_count": valid_shapes,
            "variable_coverage": variable_totals,
        }

    return output


def main() -> None:
    print("=" * 72)
    print("SUPPLYSENTRY - OPEN-METEO MARINE BATCH 4")
    print("=" * 72)
    print(f"Route samples: {len(ROUTE_POINTS)}")
    print(f"Forecast horizon: {FORECAST_DAYS} days")
    print("Cell selection: sea")
    print("Coordinates are exploratory route-corridor samples, not waypoints.")
    print()

    for index, location in enumerate(ROUTE_POINTS, start=1):
        record = collect_one(location)
        summary["tests"].append(record)

        analysis = record.get("analysis", {})
        variables = analysis.get("hourly_variables", {})
        wave = variables.get("wave_height", {})
        wave_numeric = wave.get("non_null_numeric_count", 0)
        wave_total = wave.get("array_length", 0)

        status = record.get("http_status", "ERROR")
        grid = analysis.get("api_returned_grid_coordinates")
        grid_text = grid if grid else "unavailable"

        print(
            f"[{index:02d}/{len(ROUTE_POINTS)}] "
            f"{location['route']} | {location['name']} | "
            f"HTTP {status} | grid={grid_text} | "
            f"wave_height={wave_numeric}/{wave_total}"
        )

        if index < len(ROUTE_POINTS):
            time.sleep(PAUSE_SECONDS)

    summary["completed_at"] = datetime.now(timezone.utc).isoformat()
    summary["successful_http_json_count"] = sum(
        r.get("http_status") == 200 and r.get("json_valid") is True
        for r in summary["tests"]
    )
    summary["valid_response_shape_count"] = sum(
        r.get("analysis", {}).get("response_shape_valid") is True
        for r in summary["tests"]
    )
    summary["route_coverage"] = build_route_coverage(summary["tests"])

    summary_path = OUTPUT_DIR / "batch4_summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print()
    print("=" * 72)
    print("BATCH 4 COMPLETED")
    print("=" * 72)
    print(f"Requests attempted: {len(summary['tests'])}")
    print(f"HTTP 200 + valid JSON: {summary['successful_http_json_count']}")
    print(f"Valid response shapes: {summary['valid_response_shape_count']}")
    print(f"Summary: {summary_path}")


if __name__ == "__main__":
    main()
