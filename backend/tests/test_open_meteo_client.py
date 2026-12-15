from unittest.mock import Mock
import json
import requests
import pytest
from app.connectors.open_meteo.client import OpenMeteoMarineClient, MarineFetchError, MarineHTTPError, MarineInvalidPayloadError

URL = "https://marine-api.open-meteo.com/v1/marine"


def response(status=200, payload=None, text=None, headers=None):
    r = requests.Response(); r.status_code = status; r.url = URL
    r.headers.update(headers or {})
    if payload is not None: r._content = json.dumps(payload).encode()
    elif text is not None: r._content = text.encode()
    return r


def client_for(result=None, error=None, retries=0, sleeper=None):
    session = Mock(spec=requests.Session); session.headers = requests.structures.CaseInsensitiveDict()
    session.get.side_effect = error if error else [result]
    return OpenMeteoMarineClient(session=session, max_retries=retries, sleep_fn=sleeper or (lambda _: None)), session


def valid_payload():
    return {"latitude": 30.0, "longitude": 125.0, "hourly_units": {"wave_height": "m"},
            "hourly": {"time": ["2026-12-15T00:00"], "wave_height": [1.2]}}


def test_success_returns_raw_payload_and_requested_coordinates():
    c, s = client_for(response(payload=valid_payload()))
    batch = c.fetch_forecast(30, 125, variables=("wave_height",))
    assert batch.raw_payload == valid_payload() and batch.requested_latitude == 30
    assert batch.request_parameters["timezone"] == "UTC"
    s.get.assert_called_once()

@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_non_retryable_http_failures(status):
    c, s = client_for(response(status=status, text="bad"), retries=2)
    with pytest.raises(MarineHTTPError, match=f"HTTP {status}"):
        c.fetch_forecast(30, 125, variables=("wave_height",))
    s.get.assert_called_once()


def test_retries_rate_limit_then_succeeds():
    s = Mock(spec=requests.Session); s.headers = requests.structures.CaseInsensitiveDict()
    s.get.side_effect = [response(429, text="slow", headers={"Retry-After": "2"}), response(payload=valid_payload())]
    waits=[]; c=OpenMeteoMarineClient(session=s,max_retries=1,sleep_fn=waits.append)
    c.fetch_forecast(30,125,variables=("wave_height",))
    assert waits == [2.0] and s.get.call_count == 2


def test_retries_transient_timeout_then_succeeds():
    s=Mock(spec=requests.Session); s.headers=requests.structures.CaseInsensitiveDict()
    s.get.side_effect=[requests.Timeout("timeout"),response(payload=valid_payload())]
    waits=[]; c=OpenMeteoMarineClient(session=s,max_retries=1,sleep_fn=waits.append)
    c.fetch_forecast(30,125,variables=("wave_height",))
    assert waits == [0.5]


def test_exhausted_retries_raise_fetch_error():
    c,_=client_for(error=requests.Timeout("timeout"),retries=1)
    with pytest.raises(MarineFetchError): c.fetch_forecast(30,125,variables=("wave_height",))


def test_invalid_json_and_api_error_payloads_are_rejected():
    c,_=client_for(response(text="not json"))
    with pytest.raises(MarineInvalidPayloadError): c.fetch_forecast(30,125,variables=("wave_height",))
    c,_=client_for(response(payload={"error": True,"reason":"invalid coordinate"}))
    with pytest.raises(MarineInvalidPayloadError): c.fetch_forecast(30,125,variables=("wave_height",))


def test_invalid_request_coordinates_and_forecast_days_are_rejected():
    c,_=client_for(response(payload=valid_payload()))
    with pytest.raises(ValueError): c.fetch_forecast(100,125)
    with pytest.raises(ValueError): c.fetch_forecast(30,125,forecast_days=0)
