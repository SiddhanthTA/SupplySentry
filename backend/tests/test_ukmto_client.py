from unittest.mock import Mock

import pytest
import requests

from app.connectors.ukmto.client import (
    UKMTOAccessDeniedError,
    UKMTOClient,
    UKMTOFetchError,
    UKMTOInvalidPayloadError,
)

ENDPOINT = "https://sccd.royalnavy.mod.uk/api/ukmto/all"


def make_response(status_code=200, *, json_data=None, text=None, url=ENDPOINT):
    response = requests.Response()
    response.status_code = status_code
    response.url = url
    if text is not None:
        response._content = text.encode("utf-8")
    if json_data is not None:
        import json
        response._content = json.dumps(json_data).encode("utf-8")
        response.headers["Content-Type"] = "application/json"
    return response


def make_client(response=None, *, request_error=None):
    session = Mock(spec=requests.Session)
    session.headers = requests.structures.CaseInsensitiveDict()
    if request_error is not None:
        session.get.side_effect = request_error
    else:
        session.get.return_value = response
    return UKMTOClient(session=session), session


def test_fetch_incidents_preserves_raw_records_and_request_options():
    payload = [{"sitecoreId": "abc-123", "incidentNumber": "42"}]
    client, session = make_client(make_response(json_data=payload))
    batch = client.fetch_incidents()

    assert batch.http_status == 200
    assert batch.records == payload
    assert batch.raw_payload == payload
    assert batch.source_url == ENDPOINT
    assert batch.fetched_at.tzinfo is not None
    session.get.assert_called_once_with(ENDPOINT, timeout=10.0)
    assert session.headers["Accept"] == "application/json"


def test_403_is_reported_as_access_denied():
    client, _ = make_client(make_response(403, text="Forbidden"))
    with pytest.raises(UKMTOAccessDeniedError, match="HTTP 403"):
        client.fetch_incidents()


@pytest.mark.parametrize("status_code", [404, 429, 500])
def test_other_non_success_statuses_are_rejected(status_code):
    client, _ = make_client(make_response(status_code, text="Error"))
    with pytest.raises(UKMTOFetchError, match=f"HTTP {status_code}"):
        client.fetch_incidents()


def test_request_exception_is_wrapped():
    client, _ = make_client(request_error=requests.Timeout("timed out"))
    with pytest.raises(UKMTOFetchError, match="Timeout"):
        client.fetch_incidents()


def test_non_json_response_is_rejected():
    client, _ = make_client(make_response(text="not-json"))
    with pytest.raises(UKMTOInvalidPayloadError, match="valid JSON"):
        client.fetch_incidents()


@pytest.mark.parametrize("payload", [{"items": []}, [1, "not-an-object"]])
def test_unexpected_json_shape_is_rejected(payload):
    client, _ = make_client(make_response(json_data=payload))
    with pytest.raises(UKMTOInvalidPayloadError, match="JSON array"):
        client.fetch_incidents()


def test_invalid_timeout_is_rejected():
    with pytest.raises(ValueError, match="greater than zero"):
        UKMTOClient(timeout_seconds=0)


def test_injected_session_is_not_closed_by_client():
    client, session = make_client(make_response(json_data=[]))
    client.close()
    session.close.assert_not_called()
