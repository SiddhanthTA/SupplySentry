"""Strict structural validation and lossless normalisation of marine forecasts."""
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.connectors.open_meteo.client import MarineFetchBatch


class MarineValidationError(ValueError):
    """The API response cannot safely be represented as aligned measurements."""


@dataclass(frozen=True, slots=True)
class MarineMeasurement:
    valid_at: datetime
    variable: str
    value: float | None
    unit: str


@dataclass(frozen=True, slots=True)
class NormalizedMarineForecast:
    source_url: str
    fetched_at: datetime
    requested_latitude: float
    requested_longitude: float
    returned_latitude: float
    returned_longitude: float
    elevation: float | None
    timezone: str | None
    request_parameters: dict[str, Any]
    source_metadata: dict[str, Any]
    measurements: tuple[MarineMeasurement, ...]
    quality: dict[str, Any]
    raw_payload: dict[str, Any]


def _finite_number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise MarineValidationError(f"{field} must be a finite number")
    return float(value)


def _utc_datetime(value: Any) -> datetime:
    if not isinstance(value, str):
        raise MarineValidationError("hourly.time entries must be ISO timestamp strings")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise MarineValidationError(f"Invalid hourly timestamp: {value!r}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def normalize_forecast(batch: MarineFetchBatch) -> NormalizedMarineForecast:
    payload = batch.raw_payload
    hourly = payload.get("hourly")
    units = payload.get("hourly_units")
    if not isinstance(hourly, dict) or not isinstance(units, dict):
        raise MarineValidationError("Response must contain hourly and hourly_units objects")
    raw_times = hourly.get("time")
    if not isinstance(raw_times, list) or not raw_times:
        raise MarineValidationError("hourly.time must be a non-empty array")
    times = [_utc_datetime(item) for item in raw_times]
    if len(set(times)) != len(times):
        raise MarineValidationError("hourly.time contains duplicate timestamps")
    if times != sorted(times):
        raise MarineValidationError("hourly.time must be in ascending order")

    returned_lat = _finite_number(payload.get("latitude"), "returned latitude")
    returned_lon = _finite_number(payload.get("longitude"), "returned longitude")
    if not -90 <= returned_lat <= 90 or not -180 <= returned_lon <= 180:
        raise MarineValidationError("Returned grid coordinates are outside valid ranges")
    elevation_raw = payload.get("elevation")
    elevation = None if elevation_raw is None else _finite_number(elevation_raw, "elevation")

    requested_variables = batch.request_parameters.get("hourly", "")
    variables = requested_variables.split(",") if isinstance(requested_variables, str) else []
    if not variables:
        raise MarineValidationError("Requested variable list is missing")
    measurements: list[MarineMeasurement] = []
    quality: dict[str, Any] = {}
    for variable in variables:
        values = hourly.get(variable)
        unit = units.get(variable)
        if not isinstance(values, list) or len(values) != len(times):
            raise MarineValidationError(f"{variable} must be an array aligned with hourly.time")
        if not isinstance(unit, str) or not unit.strip():
            raise MarineValidationError(f"{variable} is missing its source unit")
        null_count = 0
        for valid_at, raw_value in zip(times, values, strict=True):
            if raw_value is None:
                value = None
                null_count += 1
            else:
                value = _finite_number(raw_value, f"{variable} value")
            measurements.append(MarineMeasurement(valid_at, variable, value, unit))
        quality[variable] = {"total_count": len(values), "null_count": null_count,
                             "numeric_count": len(values) - null_count}

    fetched_at = batch.fetched_at
    if fetched_at.tzinfo is None:
        fetched_at = fetched_at.replace(tzinfo=UTC)
    else:
        fetched_at = fetched_at.astimezone(UTC)
    metadata_keys = ("utc_offset_seconds", "timezone_abbreviation", "generationtime_ms")
    metadata = {key: payload[key] for key in metadata_keys if key in payload}
    timezone = payload.get("timezone")
    if timezone is not None and not isinstance(timezone, str):
        raise MarineValidationError("timezone metadata must be text or null")
    return NormalizedMarineForecast(
        source_url=batch.source_url, fetched_at=fetched_at,
        requested_latitude=batch.requested_latitude,
        requested_longitude=batch.requested_longitude,
        returned_latitude=returned_lat, returned_longitude=returned_lon,
        elevation=elevation, timezone=timezone,
        request_parameters=dict(batch.request_parameters), source_metadata=metadata,
        measurements=tuple(measurements), quality=quality, raw_payload=payload)
