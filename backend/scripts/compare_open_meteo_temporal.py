"""Write a temporal comparison report for the latest marine forecast versions.

Run from the backend directory:
    python -m scripts.compare_open_meteo_temporal
"""
import json
from datetime import UTC, datetime
from pathlib import Path

from app.database.session import SessionLocal
from app.services.open_meteo_locations import MARINE_SAMPLE_LOCATIONS
from app.services.open_meteo_temporal_comparison import build_temporal_comparison_report

REPORT_DIR = Path(__file__).resolve().parents[1] / "reports" / "open_meteo"


def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as session:
        report = build_temporal_comparison_report(session, MARINE_SAMPLE_LOCATIONS)

    generated_at = datetime.now(UTC)
    report["generated_at"] = generated_at.isoformat()
    filename = f"marine_temporal_comparison_{generated_at.strftime('%Y%m%dT%H%M%SZ')}.json"
    report_path = REPORT_DIR / filename
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("SUPPLYSENTRY | OPEN-METEO TEMPORAL COMPARISON")
    print("=" * 62)
    print(f"Locations: {report['locations_total']}")
    for status, count in report["comparison_status_counts"].items():
        print(f"{status}: {count}")
    print()
    for item in report["locations"]:
        print(
            f"{item['location_id']}: {item['comparison_status']} | "
            f"distinct_snapshots={item['distinct_snapshots_available']}"
        )
        if item["comparison_status"] == "compared":
            print(f"  timestamp cells: {item['timestamp_cells']}")
            for variable, counts in item["variables"].items():
                print(f"  {variable}: {counts}")
        elif "latest_snapshot" in item:
            print(f"  latest snapshot: {item['latest_snapshot']}")
    print()
    print(f"Report: {report_path.resolve()}")


if __name__ == "__main__":
    main()
