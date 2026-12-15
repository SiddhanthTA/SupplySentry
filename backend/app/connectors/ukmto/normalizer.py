"""Conservative mapping from UKMTO records to source observations.

This is not event extraction, verification, or impact analysis. The original
record is retained so downstream stages can inspect the complete provenance.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class UKMTOObservation:
    source_name: str
    source_record_id: str | None
    source_reference: str | None
    source_url: str
    fetched_at: datetime
    source_created_at: datetime | None
    incident_at: datetime | None
    category: str | None
    description: str | None
    latitude: float | None
    longitude: float | None
    raw_record: dict[str, Any]


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _parse_datetime(value: Any) -> datetime | None:
    text = _optional_text(value)
    if text is None:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _parse_coordinate(value: Any, minimum: float, maximum: float) -> float | None:
    if value is None or value == "":
        return None
    try:
        coordinate = float(value)
    except (TypeError, ValueError):
        return None
    if not minimum <= coordinate <= maximum:
        return None
    return coordinate


def normalize_record(
    record: dict[str, Any], *, source_url: str, fetched_at: datetime
) -> UKMTOObservation:
    """Map known UKMTO fields without inferring missing values."""
    if not isinstance(record, dict):
        raise TypeError("record must be a dictionary")

    return UKMTOObservation(
        source_name="UKMTO",
        # sitecoreId identifies a source record; incidentNumber is only a
        # displayed reference and is not assumed to be globally unique.
        source_record_id=_optional_text(record.get("sitecoreId")),
        source_reference=_optional_text(record.get("incidentNumber")),
        source_url=source_url,
        fetched_at=fetched_at,
        source_created_at=_parse_datetime(record.get("utcDateCreated")),
        incident_at=_parse_datetime(record.get("utcDateOfIncident")),
        category=_optional_text(record.get("incidentTypeName")),
        description=_optional_text(record.get("otherDetails")),
        latitude=_parse_coordinate(record.get("locationLatitude"), -90, 90),
        longitude=_parse_coordinate(record.get("locationLongitude"), -180, 180),
        raw_record=dict(record),
    )
