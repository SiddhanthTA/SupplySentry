"""HTTP client for the discovered UKMTO incident endpoint.

The endpoint is undocumented and returned HTTP 403 in a later feasibility
retest. This client therefore reports access failures explicitly and does
not attempt to bypass access controls or silently fall back to another URL.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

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
        http_client: httpx.Client | None = None,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero")
        self.endpoint_url = endpoint_url
        self._owns_client = http_client is None
        self._http = http_client or httpx.Client(
            timeout=httpx.Timeout(timeout_seconds),
            follow_redirects=True,
            headers={"Accept": "application/json"},
        )

    def fetch_incidents(self) -> UKMTOFetchBatch:
        """Fetch the current incident snapshot without retrying or bypassing blocks."""
        try:
            response = self._http.get(self.endpoint_url)
        except httpx.HTTPError as exc:
            raise UKMTOFetchError(f"UKMTO request failed: {exc.__class__.__name__}") from exc

        if response.status_code == 403:
            raise UKMTOAccessDeniedError(
                "UKMTO endpoint returned HTTP 403. Automated access is currently refused."
            )
        if response.status_code < 200 or response.status_code >= 300:
            raise UKMTOFetchError(f"UKMTO endpoint returned HTTP {response.status_code}.")

        try:
            payload = response.json()
        except ValueError as exc:
            raise UKMTOInvalidPayloadError("UKMTO response was not valid JSON.") from exc

        if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
            raise UKMTOInvalidPayloadError(
                "Expected a JSON array containing only incident objects."
            )

        # Keep the decoded response intact. Normalization is a separate step and
        # must never replace or discard the source payload.
        records = list(payload)
        return UKMTOFetchBatch(
            source_url=str(response.url),
            fetched_at=datetime.now(UTC),
            http_status=response.status_code,
            records=records,
            raw_payload=records,
        )

    def close(self) -> None:
        """Close the HTTP session only when this client created it."""
        if self._owns_client:
            self._http.close()

    def __enter__(self) -> "UKMTOClient":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()
