from datetime import UTC, datetime
import pytest
from app.connectors.open_meteo.client import MarineFetchBatch
from app.connectors.open_meteo.normalizer import normalize_forecast, MarineValidationError


def batch(payload):
    return MarineFetchBatch("https://marine-api.open-meteo.com/v1/marine",datetime(2026,12,15,tzinfo=UTC),200,30,125,
        {"hourly":"wave_height,ocean_current_velocity"},payload)


def payload():
    return {"latitude":30.1,"longitude":125.1,"elevation":0,"timezone":"GMT",
        "hourly_units":{"wave_height":"m","ocean_current_velocity":"km/h"},
        "hourly":{"time":["2026-12-15T00:00","2026-12-15T01:00"],"wave_height":[1.2,None],"ocean_current_velocity":[2.0,3.0]}}


def test_normalizes_utc_units_nulls_and_requested_vs_returned_coordinates():
    result=normalize_forecast(batch(payload()))
    assert result.requested_latitude == 30 and result.returned_latitude == 30.1
    assert result.measurements[0].valid_at.tzinfo == UTC
    assert result.measurements[1].value is None and result.measurements[0].unit == "m"
    assert result.quality["wave_height"] == {"total_count":2,"null_count":1,"numeric_count":1}

@pytest.mark.parametrize("mutate", [
    lambda p: p["hourly"].update(wave_height=[1.0]),
    lambda p: p["hourly"].update(wave_height=[float("nan"),2]),
    lambda p: p["hourly"].update(time=["bad-time"]),
    lambda p: p["hourly_units"].pop("wave_height"),
    lambda p: p.update(latitude=999),
    lambda p: p["hourly"].update(time=["2026-12-15T00:00","2026-12-15T00:00"]),
])
def test_invalid_shapes_values_coordinates_and_timestamps_are_rejected(mutate):
    p=payload(); mutate(p)
    with pytest.raises(MarineValidationError): normalize_forecast(batch(p))


def test_nulls_are_allowed_and_not_converted_to_zero():
    p=payload(); p["hourly"]["wave_height"]=[None,None]
    result=normalize_forecast(batch(p))
    assert all(m.value is None for m in result.measurements if m.variable == "wave_height")
