"""Synchronous client for the discovered UKMTO incident endpoint.

Live testing on 15 December 2026 succeeded with requests (HTTP 200, 235
records). An HTTPX request from the same environment received HTTP 403.
The endpoint remains undocumented; success does not guarantee future access
or establish permission for automated production use.
"""
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import requests

DEFAULT_UKMTO_ENDPOINT = "https://sccd.royalnavy.mod.uk/api/ukmto/all"


class UKMTOFetchError(RuntimeError):
    """Base exception for UKMTO retrieval failures."""


class UKMTOAccessDeniedError(UKMTOFetchError):
    """Raised when the endpoint refuses access, including HTTP 403."""


class UKMTOInvalidPayloadError(UKMTOFetchError):
    """Raised when the endpoint returns JSON outside the expected shape."""


@dataclass(frozen=True, slots=True)
class UKMTOFetchBatch:
    """One successful endpoint response, retained before event interpretation."""
    source_url: str
    fetched_at: datetime
    http_status: int
    records: list[dict[str, Any]]
    raw_payload: list[dict[str, Any]]


class UKMTOClient:
    """Small synchronous client for UKMTO's discovered JSON endpoint."""

    def __init__(
        self,
        endpoint_url: str = DEFAULT_UKMTO_ENDPOINT,
        timeout_seconds: float = 10.0,
        session: requests.Session | None = None,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero")
        self.endpoint_url = endpoint_url
        self.timeout_seconds = timeout_seconds
        self._owns_session = session is None
        self._session = session or requests.Session()
        self._session.headers.update({"Accept": "application/json"})

    def fetch_incidents(self) -> UKMTOFetchBatch:
        """Fetch the current snapshot without retries or access workarounds."""
        try:
            response = self._session.get(
                self.endpoint_url,
                timeout=self.timeout_seconds,
            )
        except requests.RequestException as exc:
            raise UKMTOFetchError(
                f"UKMTO request failed: {exc.__class__.__name__}"
            ) from exc

        if response.status_code == 403:
            raise UKMTOAccessDeniedError(
                "UKMTO endpoint returned HTTP 403. Access was refused."
            )
        if not 200 <= response.status_code < 300:
            raise UKMTOFetchError(
                f"UKMTO endpoint returned HTTP {response.status_code}."
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise UKMTOInvalidPayloadError(
                "UKMTO response was not valid JSON."
            ) from exc

        if not isinstance(payload, list) or any(
            not isinstance(item, dict) for item in payload
        ):
            raise UKMTOInvalidPayloadError(
                "Expected a JSON array containing only incident objects."
            )

        records = list(payload)
        return UKMTOFetchBatch(
            source_url=response.url or self.endpoint_url,
            fetched_at=datetime.now(UTC),
            http_status=response.status_code,
            records=records,
            raw_payload=records,
        )

    def close(self) -> None:
        """Close the session only when this client created it."""
        if self._owns_session:
            self._session.close()

    def __enter__(self) -> "UKMTOClient":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()
