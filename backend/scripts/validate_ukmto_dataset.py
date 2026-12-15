"""Validate a historical UKMTO JSON snapshot against the conservative normalizer.

Run from backend/:
    python scripts/validate_ukmto_dataset.py --input path/to/ukmto.json

The input is never modified. A machine-readable report is written separately.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.connectors.ukmto.normalizer import normalize_record

SOURCE_URL = "historical-file://ukmto-snapshot"
CHECKED_FIELDS = (
    "sitecoreId",
    "incidentNumber",
    "utcDateCreated",
    "utcDateOfIncident",
    "incidentTypeName",
    "otherDetails",
    "locationLatitude",
    "locationLongitude",
)


def _present(value: Any) -> bool:
    return value is not None and (not isinstance(value, str) or bool(value.strip()))


def _duplicate_groups(values: dict[str, list[int]]) -> list[dict[str, Any]]:
    return [
        {"value": value, "record_indexes": indexes, "count": len(indexes)}
        for value, indexes in sorted(values.items())
        if len(indexes) > 1
    ]


def build_report(records: list[dict[str, Any]], input_name: str) -> dict[str, Any]:
    fetched_at = datetime.now(UTC)
    normalized = []
    normalization_errors = []
    missing_counts: Counter[str] = Counter()
    invalid_dates: dict[str, list[int]] = defaultdict(list)
    invalid_coordinates: dict[str, list[int]] = defaultdict(list)
    sitecore_ids: dict[str, list[int]] = defaultdict(list)
    incident_numbers: dict[str, list[int]] = defaultdict(list)
    incident_number_to_ids: dict[str, set[str]] = defaultdict(set)
    chronology_anomalies = []
    coordinate_pair_anomalies = []
    raw_preservation_failures = []

    for index, record in enumerate(records):
        for field in CHECKED_FIELDS:
            if not _present(record.get(field)):
                missing_counts[field] += 1

        try:
            observation = normalize_record(
                record,
                source_url=SOURCE_URL,
                fetched_at=fetched_at,
            )
        except Exception as exc:  # Report bad rows without hiding the rest of the dataset.
            normalization_errors.append(
                {"record_index": index, "error_type": type(exc).__name__, "message": str(exc)}
            )
            continue

        normalized.append(observation)
        if observation.raw_record != record:
            raw_preservation_failures.append(index)

        if observation.source_record_id:
            sitecore_ids[observation.source_record_id].append(index)
        if observation.source_reference:
            incident_numbers[observation.source_reference].append(index)
            if observation.source_record_id:
                incident_number_to_ids[observation.source_reference].add(
                    observation.source_record_id
                )

        for field, raw_value, parsed_value in (
            ("utcDateCreated", record.get("utcDateCreated"), observation.source_created_at),
            ("utcDateOfIncident", record.get("utcDateOfIncident"), observation.incident_at),
        ):
            if _present(raw_value) and parsed_value is None:
                invalid_dates[field].append(index)

        for field, raw_value, parsed_value in (
            ("locationLatitude", record.get("locationLatitude"), observation.latitude),
            ("locationLongitude", record.get("locationLongitude"), observation.longitude),
        ):
            if _present(raw_value) and parsed_value is None:
                invalid_coordinates[field].append(index)

        has_lat = observation.latitude is not None
        has_lon = observation.longitude is not None
        if has_lat != has_lon:
            coordinate_pair_anomalies.append(index)

        if (
            observation.source_created_at is not None
            and observation.incident_at is not None
            and observation.incident_at > observation.source_created_at
        ):
            chronology_anomalies.append(index)

    possible_updates = [
        {
            "incident_number": number,
            "sitecore_ids": sorted(ids),
            "record_indexes": incident_numbers[number],
        }
        for number, ids in sorted(incident_number_to_ids.items())
        if len(ids) > 1
    ]

    return {
        "report_version": 1,
        "generated_at_utc": fetched_at.isoformat(),
        "input_file": input_name,
        "source_note": (
            "Historical local snapshot validation only. This report does not establish "
            "live UKMTO access, source freshness, event validity, or company exposure."
        ),
        "summary": {
            "records_in_input": len(records),
            "records_normalized": len(normalized),
            "normalization_errors": len(normalization_errors),
            "raw_records_preserved_exactly": len(normalized) - len(raw_preservation_failures),
            "raw_preservation_failures": len(raw_preservation_failures),
            "records_missing_sitecore_id": missing_counts["sitecoreId"],
            "records_missing_incident_number": missing_counts["incidentNumber"],
            "records_with_invalid_or_unparseable_dates": len(
                set(invalid_dates["utcDateCreated"] + invalid_dates["utcDateOfIncident"])
            ),
            "records_with_invalid_coordinates": len(
                set(invalid_coordinates["locationLatitude"] + invalid_coordinates["locationLongitude"])
            ),
            "records_with_incomplete_coordinate_pair": len(coordinate_pair_anomalies),
            "records_where_incident_date_is_after_created_date": len(chronology_anomalies),
            "duplicate_sitecore_id_groups": len(_duplicate_groups(sitecore_ids)),
            "duplicate_incident_number_groups": len(_duplicate_groups(incident_numbers)),
            "possible_same_incident_reference_multiple_record_ids": len(possible_updates),
        },
        "missing_or_blank_field_counts": {
            field: missing_counts[field] for field in CHECKED_FIELDS
        },
        "invalid_date_record_indexes": dict(invalid_dates),
        "invalid_coordinate_record_indexes": dict(invalid_coordinates),
        "incomplete_coordinate_pair_record_indexes": coordinate_pair_anomalies,
        "chronology_anomaly_record_indexes": chronology_anomalies,
        "duplicate_sitecore_ids": _duplicate_groups(sitecore_ids),
        "duplicate_incident_numbers": _duplicate_groups(incident_numbers),
        "possible_updated_records_sharing_incident_number": possible_updates,
        "normalization_errors": normalization_errors,
        "raw_preservation_failure_record_indexes": raw_preservation_failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate a historical UKMTO JSON snapshot using the project normalizer."
    )
    parser.add_argument("--input", required=True, help="Path to the original UKMTO JSON array.")
    parser.add_argument(
        "--output",
        default="reports/ukmto_historical_validation.json",
        help="Report path (default: reports/ukmto_historical_validation.json).",
    )
    args = parser.parse_args()

    input_path = Path(args.input).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve()

    if not input_path.is_file():
        parser.error(f"Input file does not exist: {input_path}")
    if input_path == output_path:
        parser.error("Output path must differ from the input file; the source is never overwritten.")

    try:
        with input_path.open("r", encoding="utf-8-sig") as file:
            records = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        parser.error(f"Could not read input JSON: {exc}")

    if not isinstance(records, list):
        parser.error("Expected the input JSON top level to be an array.")
    if any(not isinstance(record, dict) for record in records):
        parser.error("Every item in the input array must be a JSON object.")

    report = build_report(records, input_path.name)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(f"Input records: {report['summary']['records_in_input']}")
    print(f"Normalized: {report['summary']['records_normalized']}")
    print(f"Normalization errors: {report['summary']['normalization_errors']}")
    print(f"Duplicate sitecoreId groups: {report['summary']['duplicate_sitecore_id_groups']}")
    print(f"Duplicate incidentNumber groups: {report['summary']['duplicate_incident_number_groups']}")
    print(f"Report written to: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
