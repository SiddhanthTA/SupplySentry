"""
SupplySentry - Open-Meteo Marine Batch 5: temporal consistency.

Run this same script on separate collection dates (ideally at least 24 hours
apart). Each run creates a uniquely named session snapshot and compares it
with earlier snapshots. It never overwrites prior session files.

This is an exploratory forecast-revision test, not forecast verification.
It does not modify application code or write to the project database.

Run from the repository root:
    python experiments/open_meteo/batch5_temporal_consistency.py

Outputs:
    experiments/open_meteo/results_batch5/session_*.json
    experiments/open_meteo/results_batch5/batch5_comparison_*.json
    experiments/open_meteo/results_batch5/batch5_latest_summary.json
"""

from __future__ import annotations

import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

BASE_URL = "https://marine-api.open-meteo.com/v1/marine"
ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "results_batch5"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

FORECAST_DAYS = 8
REQUEST_TIMEOUT_SECONDS = 30
PAUSE_SECONDS = 0.5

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

# Four representative offshore samples. These are not waypoints or tracks.
LOCATIONS = [
    {"name": "east_china_sea", "latitude": 30.0, "longitude": 125.0},
    {"name": "arabian_sea", "latitude": 12.0, "longitude": 65.0},
    {"name": "red_sea_south", "latitude": 14.0, "longitude": 42.0},
    {"name": "southern_indian_ocean", "latitude": -20.0, "longitude": 70.0},
]

session = requests.Session()
session.headers.update({"User-Agent": "SupplySentry-Academic-Feasibility/1.0"})


def numeric(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def load_prior_sessions() -> list[dict[str, Any]]:
    snapshots: list[dict[str, Any]] = []
    for path in sorted(OUTPUT_DIR.glob("session_*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("locations"), list):
                snapshots.append(data)
        except (OSError, json.JSONDecodeError):
            print(f"WARNING: Skipping unreadable prior session: {path.name}")
    return snapshots


def collect_location(location: dict[str, Any]) -> dict[str, Any]:
    requested_at = datetime.now(timezone.utc).isoformat()
    params = {
        "latitude": location["latitude"],
        "longitude": location["longitude"],
        "hourly": ",".join(VARIABLES),
        "forecast_days": FORECAST_DAYS,
        "timezone": "UTC",
        "cell_selection": "sea",
    }
    result: dict[str, Any] = {
        "location": location,
        "requested_at": requested_at,
        "request_parameters": {
            "forecast_days": FORECAST_DAYS,
            "timezone": "UTC",
            "cell_selection": "sea",
            "variables": VARIABLES,
        },
    }

    try:
        response = session.get(BASE_URL, params=params, timeout=REQUEST_TIMEOUT_SECONDS)
        result.update({
            "http_status": response.status_code,
            "elapsed_seconds": round(response.elapsed.total_seconds(), 3),
            "response_bytes": len(response.content),
            "content_type": response.headers.get("Content-Type"),
        })
        try:
            payload = response.json()
        except ValueError:
            result["json_valid"] = False
            result["response_text_sample"] = response.text[:1000]
            return result

        result["json_valid"] = isinstance(payload, dict)
        if not isinstance(payload, dict):
            return result

        result["api_metadata"] = {
            key: payload.get(key)
            for key in (
                "latitude", "longitude", "elevation", "timezone",
                "utc_offset_seconds", "timezone_abbreviation",
                "generationtime_ms",
            )
            if key in payload
        }
        result["hourly_units"] = payload.get("hourly_units", {})
        hourly = payload.get("hourly")
        if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list):
            result["response_shape_valid"] = False
            result["api_error"] = payload.get("reason") or payload.get("error")
            return result

        times = hourly["time"]
        variables: dict[str, Any] = {}
        aligned = True
        for variable in VARIABLES:
            values = hourly.get(variable)
            if not isinstance(values, list):
                variables[variable] = {"present": False, "values_by_time": {}}
                aligned = False
                continue
            is_aligned = len(values) == len(times)
            aligned = aligned and is_aligned
            paired = min(len(times), len(values))
            variables[variable] = {
                "present": True,
                "array_length": len(values),
                "numeric_count": sum(numeric(v) for v in values),
                "null_count": sum(v is None for v in values),
                "non_numeric_non_null_count": sum(v is not None and not numeric(v) for v in values),
                "aligns_with_time": is_aligned,
                # Store timestamp/value pairs so comparisons use valid time, not array index.
                "values_by_time": {
                    times[i]: values[i]
                    for i in range(paired)
                },
            }

        result.update({
            "response_shape_valid": True,
            "api_returned_grid_coordinates": {
                "latitude": payload.get("latitude"),
                "longitude": payload.get("longitude"),
            },
            "timestamp_count": len(times),
            "first_valid_time": times[0] if times else None,
            "last_valid_time": times[-1] if times else None,
            "all_variable_arrays_align_with_time": aligned,
            "variables": variables,
        })
        return result

    except requests.RequestException as exc:
        result.update({
            "http_status": None,
            "json_valid": False,
            "error": f"{type(exc).__name__}: {exc}",
        })
        return result


def compare_sessions(
    current: dict[str, Any],
    prior_sessions: list[dict[str, Any]],
) -> dict[str, Any]:
    prior = prior_sessions[-1] if prior_sessions else None
    comparison: dict[str, Any] = {
        "comparison_type": "forecast revision across collection sessions",
        "current_session_id": current["session_id"],
        "prior_session_id": prior.get("session_id") if prior else None,
        "prior_session_collected_at": prior.get("collected_at") if prior else None,
        "current_session_collected_at": current["collected_at"],
        "minimum_recommended_gap_hours": 24,
        "actual_gap_hours": None,
        "locations": {},
        "limitations": [
            "Differences are forecast revisions for overlapping valid timestamps, not forecast errors.",
            "No independent observed marine data is used to verify forecast accuracy.",
            "API metadata is recorded only when returned; generation time is not assumed to be a model-run identifier.",
            "Comparisons are meaningful only when the requested and API-returned grid cells remain comparable.",
            "Null and non-numeric values are excluded from numeric difference calculations and counted separately.",
        ],
    }

    if prior:
        try:
            before = datetime.fromisoformat(prior["collected_at"].replace("Z", "+00:00"))
            after = datetime.fromisoformat(current["collected_at"].replace("Z", "+00:00"))
            comparison["actual_gap_hours"] = round((after - before).total_seconds() / 3600, 2)
        except (KeyError, ValueError, TypeError):
            pass

    prior_by_name = {
        item.get("location", {}).get("name"): item
        for item in (prior or {}).get("locations", [])
    }

    for current_item in current["locations"]:
        name = current_item.get("location", {}).get("name", "unknown")
        old_item = prior_by_name.get(name)
        location_result: dict[str, Any] = {
            "current_http_status": current_item.get("http_status"),
            "current_response_shape_valid": current_item.get("response_shape_valid", False),
            "prior_session_available": old_item is not None,
            "variables": {},
        }

        if old_item is None:
            location_result["note"] = "No prior session exists for this location."
            comparison["locations"][name] = location_result
            continue

        location_result["prior_http_status"] = old_item.get("http_status")
        location_result["prior_response_shape_valid"] = old_item.get("response_shape_valid", False)
        location_result["requested_coordinates_unchanged"] = (
            old_item.get("location") == current_item.get("location")
        )
        location_result["returned_grid_coordinates_unchanged"] = (
            old_item.get("api_returned_grid_coordinates")
            == current_item.get("api_returned_grid_coordinates")
        )

        old_vars = old_item.get("variables", {})
        new_vars = current_item.get("variables", {})
        for variable in VARIABLES:
            old_map = old_vars.get(variable, {}).get("values_by_time", {})
            new_map = new_vars.get(variable, {}).get("values_by_time", {})
            if not isinstance(old_map, dict) or not isinstance(new_map, dict):
                old_map, new_map = {}, {}

            overlap = sorted(set(old_map) & set(new_map))
            numeric_pairs = [
                (float(old_map[t]), float(new_map[t]))
                for t in overlap
                if numeric(old_map[t]) and numeric(new_map[t])
            ]
            differences = [abs(new - old) for old, new in numeric_pairs]
            changed = sum(diff > 1e-9 for diff in differences)
            location_result["variables"][variable] = {
                "overlapping_valid_timestamps": len(overlap),
                "numeric_pairs_compared": len(numeric_pairs),
                "pairs_excluded_due_to_null_or_non_numeric": len(overlap) - len(numeric_pairs),
                "changed_numeric_pairs": changed,
                "mean_absolute_forecast_revision": round(sum(differences) / len(differences), 6) if differences else None,
                "maximum_absolute_forecast_revision": round(max(differences), 6) if differences else None,
                "unit": current_item.get("hourly_units", {}).get(variable),
            }

        comparison["locations"][name] = location_result

    return comparison


def main() -> None:
    collected_at = datetime.now(timezone.utc)
    session_id = collected_at.strftime("%Y%m%dT%H%M%S%fZ")
    prior_sessions = load_prior_sessions()

    print("=" * 76)
    print("SUPPLYSENTRY - OPEN-METEO MARINE BATCH 5")
    print("=" * 76)
    print(f"Session: {session_id}")
    print(f"Locations: {len(LOCATIONS)} | Forecast horizon: {FORECAST_DAYS} days")
    print("Run again on a later date to compare forecast revisions.")
    print("This does not verify forecast accuracy or navigational safety.")
    print()

    current: dict[str, Any] = {
        "experiment": "Open-Meteo Marine Batch 5 - Temporal consistency",
        "session_id": session_id,
        "collected_at": collected_at.isoformat(),
        "endpoint": BASE_URL,
        "forecast_days": FORECAST_DAYS,
        "cell_selection": "sea",
        "timezone": "UTC",
        "variables": VARIABLES,
        "locations": [],
        "notes": [
            "Each run creates a unique snapshot; prior snapshots are not overwritten.",
            "Compare only identical valid timestamps across collection sessions.",
            "Forecast revisions are not forecast errors; no observed ground truth is collected.",
            "Coordinates are exploratory offshore samples, not vessel positions or navigational waypoints.",
            "Nulls remain null and are excluded from numeric difference calculations.",
        ],
    }

    for index, location in enumerate(LOCATIONS, start=1):
        item = collect_location(location)
        current["locations"].append(item)
        variables = item.get("variables", {})
        wave = variables.get("wave_height", {})
        wave_count = wave.get("numeric_count", 0)
        wave_total = wave.get("array_length", 0)
        print(
            f"[{index}/{len(LOCATIONS)}] {location['name']} | "
            f"HTTP {item.get('http_status', 'ERROR')} | "
            f"shape={item.get('response_shape_valid', False)} | "
            f"wave_height={wave_count}/{wave_total}"
        )
        if index < len(LOCATIONS):
            time.sleep(PAUSE_SECONDS)

    current["completed_at"] = datetime.now(timezone.utc).isoformat()
    snapshot_path = OUTPUT_DIR / f"session_{session_id}.json"
    snapshot_path.write_text(
        json.dumps(current, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    comparison = compare_sessions(current, prior_sessions)
    comparison_path = OUTPUT_DIR / f"batch5_comparison_{session_id}.json"
    comparison_path.write_text(
        json.dumps(comparison, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    latest_summary = {
        "experiment": current["experiment"],
        "session_id": session_id,
        "collected_at": current["collected_at"],
        "prior_session_count": len(prior_sessions),
        "successful_http_200_json_count": sum(
            item.get("http_status") == 200 and item.get("json_valid") is True
            for item in current["locations"]
        ),
        "valid_response_shape_count": sum(
            item.get("response_shape_valid") is True
            for item in current["locations"]
        ),
        "locations_tested": len(current["locations"]),
        "comparison_file": comparison_path.name,
        "snapshot_file": snapshot_path.name,
        "comparison": comparison,
    }
    latest_path = OUTPUT_DIR / "batch5_latest_summary.json"
    latest_path.write_text(
        json.dumps(latest_summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print()
    print("=" * 76)
    print("BATCH 5 SESSION COMPLETED")
    print("=" * 76)
    print(f"HTTP 200 + JSON: {latest_summary['successful_http_200_json_count']}/{len(LOCATIONS)}")
    print(f"Valid response shapes: {latest_summary['valid_response_shape_count']}/{len(LOCATIONS)}")
    print(f"Snapshot: {snapshot_path}")
    print(f"Comparison: {comparison_path}")
    if prior_sessions:
        print(f"Compared with prior session: {comparison.get('prior_session_id')}")
        print(f"Collection gap (hours): {comparison.get('actual_gap_hours')}")
    else:
        print("No prior session found. Run this script again at least 24 hours later.")
    print(f"Latest summary: {latest_path}")


if __name__ == "__main__":
    main()
