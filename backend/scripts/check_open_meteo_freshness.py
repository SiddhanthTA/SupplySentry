"""Report Open-Meteo snapshot freshness for configured marine sample points.

Run from the backend directory, supplying an explicit freshness threshold:
    python -m scripts.check_open_meteo_freshness --max-age-hours 6
"""
import argparse
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.database.session import SessionLocal
from app.services.open_meteo_freshness import build_freshness_report
from app.services.open_meteo_locations import MARINE_SAMPLE_LOCATIONS

REPORT_DIR = Path(__file__).resolve().parents[1] / "reports" / "open_meteo"


def main() -> None:
    parser = argparse.ArgumentParser(description="Check marine forecast snapshot freshness.")
    parser.add_argument(
        "--max-age-hours",
        type=float,
        required=True,
        help="Maximum acceptable age since last successful observation, in hours.",
    )
    args = parser.parse_args()
    if args.max_age_hours <= 0:
        parser.error("--max-age-hours must be greater than zero")

    now = datetime.now(UTC)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as session:
        report = build_freshness_report(
            session,
            MARINE_SAMPLE_LOCATIONS,
            now=now,
            max_age=timedelta(hours=args.max_age_hours),
        )

    filename = f"marine_freshness_{now.strftime('%Y%m%dT%H%M%SZ')}.json"
    report_path = REPORT_DIR / filename
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("SUPPLYSENTRY | OPEN-METEO MARINE FRESHNESS")
    print("=" * 62)
    print(f"Maximum age: {args.max_age_hours:g} hours")
    for status, count in report["freshness_status_counts"].items():
        print(f"{status}: {count}")
    print()
    for item in report["locations"]:
        print(
            f"{item['location_id']}: {item['freshness_status']} | "
            f"forecast_window={item['forecast_window_status']} | "
            f"age_seconds={item.get('age_seconds', 'n/a')}"
        )
    print()
    print(f"Report: {report_path.resolve()}")


if __name__ == "__main__":
    main()
