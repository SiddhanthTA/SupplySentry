from app.services.open_meteo_locations import (
    CAPE_CORRIDOR,
    LOCATION_BY_ID,
    MARINE_SAMPLE_LOCATIONS,
    SUEZ_CORRIDOR,
    validate_corridor_configuration,
)


def test_corridor_configuration_contains_expected_unique_sample_points():
    assert len(MARINE_SAMPLE_LOCATIONS) == 20
    assert len({point.location_id for point in MARINE_SAMPLE_LOCATIONS}) == 20


def test_corridors_retain_batch4_sample_counts_and_ordered_references():
    assert len(SUEZ_CORRIDOR) == 14
    assert len(CAPE_CORRIDOR) == 12
    assert all(point_id in LOCATION_BY_ID for point_id in SUEZ_CORRIDOR)
    assert all(point_id in LOCATION_BY_ID for point_id in CAPE_CORRIDOR)


def test_shared_corridor_samples_are_reused_not_duplicated():
    shared = set(SUEZ_CORRIDOR) & set(CAPE_CORRIDOR)
    assert shared == {
        "east_china_sea",
        "south_china_sea",
        "singapore_east",
        "equatorial_indian_ocean",
        "gibraltar_approach",
        "east_atlantic",
    }
    assert len(MARINE_SAMPLE_LOCATIONS) == (
        len(SUEZ_CORRIDOR) + len(CAPE_CORRIDOR) - len(shared)
    )


def test_all_sample_coordinates_are_within_geographic_ranges():
    for point in MARINE_SAMPLE_LOCATIONS:
        assert -90 <= point.latitude <= 90
        assert -180 <= point.longitude <= 180


def test_corridor_configuration_validation_succeeds():
    validate_corridor_configuration()
