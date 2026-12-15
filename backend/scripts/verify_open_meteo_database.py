"""Audit stored marine snapshots against their retained source payloads.

Run from the backend directory:
    python -m scripts.verify_open_meteo_database
"""
import json
from datetime import UTC, datetime
from pathlib import Path

from app.database.session import SessionLocal
from app.services.open_meteo_database_integrity import build_database_integrity_report
from app.services.open_meteo_locations import MARINE_SAMPLE_LOCATIONS

REPORT_DIR = Path(__file__).resolve().parents[1] / "reports" / "open_meteo"


def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as session:
        report = build_database_integrity_report(session, MARINE_SAMPLE_LOCATIONS)

    generated_at = datetime.now(UTC)
    report["generated_at"] = generated_at.isoformat()
    filename = f"marine_database_integrity_{generated_at.strftime('%Y%m%dT%H%M%SZ')}.json"
    report_path = REPORT_DIR / filename
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("SUPPLYSENTRY | OPEN-METEO DATABASE INTEGRITY")
    print("=" * 62)
    print(f"Overall status: {report['status'].upper()}")
    print(f"Locations passed: {report['locations_passed']}/{report['locations_total']}")
    print(f"Locations failed: {report['locations_failed']}")
    print(f"Locations missing: {report['locations_missing']}")
    print(
        "Duplicate measurement groups database-wide: "
        f"{report['duplicate_measurement_groups_database_wide']}"
    )
    print()
    for item in report["locations"]:
        print(f"{item['location_id']}: {item['status'].upper()}")
        if item["status"] == "missing":
            print(f"  issues: {item['issues']}")
            continue
        print(
            f"  snapshot={item['snapshot_id']} | "
            f"expected_rows={item['expected_measurement_rows']} | "
            f"stored_rows={item['stored_measurement_rows']} | "
            f"missing={item['missing_measurement_cells']} | "
            f"unexpected={item['unexpected_measurement_cells']}"
        )
        if item["issues"]:
            print(f"  issues: {item['issues']}")
        for variable, counts in item["variables"].items():
            print(
                f"  {variable}: {counts['stored_rows']}/"
                f"{counts['expected_rows']} rows | "
                f"{counts['non_null_values']} non-null | "
                f"{counts['null_values']} null"
            )
    print()
    print(f"Report: {report_path.resolve()}")


if __name__ == "__main__":
    main()
