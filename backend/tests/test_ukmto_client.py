import httpx
import pytest

from app.connectors.ukmto.client import (
    UKMTOAccessDeniedError,
    UKMTOClient,
    UKMTOInvalidPayloadError,
)


def make_client(handler):
    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(transport=transport)
    return UKMTOClient(http_client=http_client), http_client


def test_fetch_incidents_preserves_raw_records():
    payload = [{"sitecoreId": "abc-123", "incidentNumber": "42"}]
    client, http_client = make_client(
        lambda request: httpx.Response(200, json=payload, request=request)
    )
    try:
        batch = client.fetch_incidents()
        assert batch.http_status == 200
        assert batch.records == payload
        assert batch.raw_payload == payload
        assert batch.source_url == "https://sccd.royalnavy.mod.uk/api/ukmto/all"
        assert batch.fetched_at.tzinfo is not None
    finally:
        http_client.close()


def test_403_is_reported_as_access_denied():
    client, http_client = make_client(
        lambda request: httpx.Response(403, text="Forbidden", request=request)
    )
    try:
        with pytest.raises(UKMTOAccessDeniedError, match="HTTP 403"):
            client.fetch_incidents()
    finally:
        http_client.close()


def test_non_json_response_is_rejected():
    client, http_client = make_client(
        lambda request: httpx.Response(200, text="not-json", request=request)
    )
    try:
        with pytest.raises(UKMTOInvalidPayloadError, match="valid JSON"):
            client.fetch_incidents()
    finally:
        http_client.close()


def test_unexpected_json_shape_is_rejected():
    client, http_client = make_client(
        lambda request: httpx.Response(200, json={"items": []}, request=request)
    )
    try:
        with pytest.raises(UKMTOInvalidPayloadError, match="JSON array"):
            client.fetch_incidents()
    finally:
        http_client.close()
