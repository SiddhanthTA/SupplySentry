"""Collect the configured 20 marine sample points and write a JSON report.

Run from the backend directory:
    python -m scripts.collect_open_meteo_corridors
"""
import json
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

from app.connectors.open_meteo.client import OpenMeteoMarineClient
from app.database.session import SessionLocal
from app.services.open_meteo_batch_collection import collect_marine_locations
from app.services.open_meteo_batch_report import build_batch_report
from app.services.open_meteo_locations import MARINE_SAMPLE_LOCATIONS

FORECAST_DAYS = 8
REPORT_DIR = Path(__file__).resolve().parents[1] / "reports" / "open_meteo"
REPORT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    started_at = datetime.now(UTC)
    timer = perf_counter()
    print("SUPPLYSENTRY | OPEN-METEO MARINE CORRIDOR COLLECTION")
    print("=" * 62)
    print(f"Locations: {len(MARINE_SAMPLE_LOCATIONS)}")
    print(f"Forecast horizon: {FORECAST_DAYS} days")
    print("Variables: 11 hourly marine variables")
    print("Mode: sequential requests, independently audited")
    print()

    with OpenMeteoMarineClient() as client, SessionLocal() as session:
        batch_result = collect_marine_locations(
            session, client, MARINE_SAMPLE_LOCATIONS,
            forecast_days=FORECAST_DAYS,
        )
        finished_at = datetime.now(UTC)
        report = build_batch_report(
            session, batch_result, started_at=started_at, finished_at=finished_at,
        )

    filename = f"marine_corridor_batch_{started_at.strftime('%Y%m%dT%H%M%SZ')}.json"
    report_path = REPORT_DIR / filename
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("LOCATION RESULTS")
    print("-" * 62)
    for item in report["locations"]:
        if item["status"] == "failed":
            print(f"{item['location_id']}: FAILED | {item.get('error', 'unknown error')}")
            continue
        verification = item.get("database_verification", {})
        run = item.get("collection_run", {})
        print(
            f"{item['location_id']}: {run.get('status', 'unknown').upper()} | "
            f"snapshot={item.get('snapshot_status')} | "
            f"measurements={item.get('measurements_fetched', 0)} | "
            f"stored={verification.get('total_measurement_rows', 0)} | "
            f"grid={verification.get('returned_grid_coordinates', {})}"
        )

    print()
    print("BATCH SUMMARY")
    print("-" * 62)
    print(f"Status: {report['batch_status']}")
    print(f"Locations: {report['locations_succeeded']}/{report['locations_total']} succeeded")
    print(f"Failed: {report['locations_failed']}")
    print(f"Measurements processed: {report['measurements_processed']}")
    print(f"Persisted measurement rows: {report['persisted_measurement_rows']}")
    print(f"Duration: {report['duration_seconds']} seconds")
    print(f"Runtime: {round(perf_counter() - timer, 3)} seconds")
    print(f"Report: {report_path.resolve()}")
    print()
    print("VARIABLE COMPLETENESS")
    print("-" * 62)
    for variable, counts in report["variable_completeness"].items():
        print(
            f"{variable}: {counts['non_null_values']}/{counts['stored_rows']} "
            f"({counts['completeness_percent']}% complete; "
            f"{counts['null_values']} null)"
        )


if __name__ == "__main__":
    main()
