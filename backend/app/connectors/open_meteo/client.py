"""HTTP client for Open-Meteo's marine forecast endpoint.

This module retrieves source responses only. It does not interpret conditions.
"""
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from time import sleep
from typing import Any, Callable

import requests

DEFAULT_MARINE_ENDPOINT = "https://marine-api.open-meteo.com/v1/marine"
DEFAULT_VARIABLES = (
    "wave_height", "wave_direction", "wave_period", "wind_wave_height",
    "wind_wave_period", "swell_wave_height", "swell_wave_period",
    "ocean_current_velocity", "ocean_current_direction",
    "sea_surface_temperature", "sea_level_height_msl",
)


class MarineFetchError(RuntimeError):
    """Base error for marine API retrieval failures."""


class MarineHTTPError(MarineFetchError):
    """An HTTP response indicated that the request failed."""


class MarineInvalidPayloadError(MarineFetchError):
    """The endpoint returned invalid JSON or an API error payload."""


@dataclass(frozen=True, slots=True)
class MarineFetchBatch:
    source_url: str
    fetched_at: datetime
    http_status: int
    requested_latitude: float
    requested_longitude: float
    request_parameters: dict[str, Any]
    raw_payload: dict[str, Any]


class OpenMeteoMarineClient:
    def __init__(self, endpoint_url: str = DEFAULT_MARINE_ENDPOINT,
                 timeout_seconds: float = 30.0, max_retries: int = 2,
                 backoff_seconds: float = 0.5,
                 session: requests.Session | None = None,
                 sleep_fn: Callable[[float], None] = sleep,
                 clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        if timeout_seconds <= 0 or backoff_seconds < 0 or max_retries < 0:
            raise ValueError("timeout must be positive; retries and backoff cannot be negative")
        self.endpoint_url = endpoint_url
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self._owns_session = session is None
        self._session = session or requests.Session()
        self._session.headers.update({"Accept": "application/json", "User-Agent": "SupplySentry/0.1"})
        self._sleep = sleep_fn
        self._clock = clock

    def fetch_forecast(self, latitude: float, longitude: float, *,
                       forecast_days: int = 8,
                       variables: tuple[str, ...] = DEFAULT_VARIABLES,
                       cell_selection: str = "sea") -> MarineFetchBatch:
        if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            raise ValueError("Requested coordinates are outside valid latitude/longitude ranges")
        if not 1 <= forecast_days <= 16:
            raise ValueError("forecast_days must be between 1 and 16")
        if not variables or any(not isinstance(v, str) or not v.strip() for v in variables):
            raise ValueError("At least one valid hourly variable is required")
        params = {"latitude": latitude, "longitude": longitude,
                 "hourly": ",".join(variables), "forecast_days": forecast_days,
                 "timezone": "UTC", "cell_selection": cell_selection}
        response = None
        for attempt in range(self.max_retries + 1):
            try:
                response = self._session.get(self.endpoint_url, params=params,
                                             timeout=self.timeout_seconds)
            except requests.RequestException as exc:
                if attempt >= self.max_retries:
                    raise MarineFetchError(f"Open-Meteo request failed: {type(exc).__name__}") from exc
                self._sleep(self.backoff_seconds * (2 ** attempt))
                continue
            if response.status_code == 429 or 500 <= response.status_code < 600:
                if attempt < self.max_retries:
                    retry_after = response.headers.get("Retry-After")
                    delay = self.backoff_seconds * (2 ** attempt)
                    if retry_after:
                        try:
                            delay = max(delay, float(retry_after))
                        except ValueError:
                            try:
                                retry_date = parsedate_to_datetime(retry_after)
                                delay = max(delay, (retry_date - self._clock()).total_seconds())
                            except (TypeError, ValueError, OverflowError):
                                pass
                    self._sleep(max(0.0, min(delay, 60.0)))
                    continue
            break
        assert response is not None
        if not 200 <= response.status_code < 300:
            raise MarineHTTPError(f"Open-Meteo returned HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise MarineInvalidPayloadError("Open-Meteo response was not valid JSON") from exc
        if not isinstance(payload, dict) or payload.get("error") is True:
            reason = payload.get("reason", "unexpected JSON shape") if isinstance(payload, dict) else "unexpected JSON shape"
            raise MarineInvalidPayloadError(f"Open-Meteo API error: {reason}")
        return MarineFetchBatch(
            source_url=response.url or self.endpoint_url, fetched_at=self._clock(),
            http_status=response.status_code, requested_latitude=float(latitude),
            requested_longitude=float(longitude), request_parameters=dict(params),
            raw_payload=payload)

    def close(self) -> None:
        if self._owns_session:
            self._session.close()

    def __enter__(self) -> "OpenMeteoMarineClient":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()
