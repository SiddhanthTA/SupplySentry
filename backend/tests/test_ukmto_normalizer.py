from datetime import UTC, datetime

from app.connectors.ukmto.normalizer import normalize_record


def test_normalize_record_maps_known_fields_and_keeps_raw_record():
    fetched_at = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
    raw = {
        "sitecoreId": "abc-123",
        "incidentNumber": "42",
        "utcDateCreated": "2026-12-14T08:30:00Z",
        "utcDateOfIncident": "2026-12-13T22:15:00Z",
        "incidentTypeName": "Suspicious Activity",
        "otherDetails": "Original source narrative",
        "locationLatitude": "12.5",
        "locationLongitude": "54.25",
    }

    observation = normalize_record(
        raw,
        source_url="https://sccd.royalnavy.mod.uk/api/ukmto/all",
        fetched_at=fetched_at,
    )

    assert observation.source_name == "UKMTO"
    assert observation.source_record_id == "abc-123"
    assert observation.source_reference == "42"
    assert observation.source_created_at == datetime(2026, 12, 14, 8, 30, tzinfo=UTC)
    assert observation.incident_at == datetime(2026, 12, 13, 22, 15, tzinfo=UTC)
    assert observation.latitude == 12.5
    assert observation.longitude == 54.25
    assert observation.raw_record == raw


def test_invalid_optional_values_remain_null_without_losing_raw_record():
    raw = {
        "sitecoreId": None,
        "utcDateOfIncident": "not-a-date",
        "locationLatitude": "999",
        "locationLongitude": "unknown",
    }
    observation = normalize_record(
        raw,
        source_url="https://sccd.royalnavy.mod.uk/api/ukmto/all",
        fetched_at=datetime(2026, 12, 15, tzinfo=UTC),
    )

    assert observation.source_record_id is None
    assert observation.incident_at is None
    assert observation.latitude is None
    assert observation.longitude is None
    assert observation.raw_record == raw
