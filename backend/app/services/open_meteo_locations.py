"""Representative offshore sample points from Open-Meteo feasibility Batch 4.

These are environmental sampling locations along broad route corridors. They
are not vessel positions, port calls, navigational waypoints, or route geometry.
Coordinates are reused from the committed Batch 4 feasibility experiment.
"""
from app.services.open_meteo_batch_collection import MarineLocation

MARINE_SAMPLE_LOCATIONS = (
    MarineLocation("east_china_sea", "East China Sea", 30.0, 125.0),
    MarineLocation("south_china_sea", "South China Sea", 15.0, 115.0),
    MarineLocation("singapore_east", "Singapore region east", 1.5, 105.5),
    MarineLocation("equatorial_indian_ocean", "Equatorial Indian Ocean", 0.0, 85.0),
    MarineLocation("arabian_sea", "Arabian Sea", 12.0, 65.0),
    MarineLocation("gulf_of_aden", "Gulf of Aden", 12.0, 48.0),
    MarineLocation("red_sea_south", "Southern Red Sea", 14.0, 42.0),
    MarineLocation("red_sea_central", "Central Red Sea", 20.0, 38.0),
    MarineLocation("suez_southern_approach", "Suez southern approach", 27.0, 34.0),
    MarineLocation("eastern_mediterranean", "Eastern Mediterranean", 34.0, 28.0),
    MarineLocation("central_mediterranean", "Central Mediterranean", 35.0, 18.0),
    MarineLocation("western_mediterranean", "Western Mediterranean", 38.0, 5.0),
    MarineLocation("gibraltar_approach", "Gibraltar approach", 36.0, -5.5),
    MarineLocation("east_atlantic", "Eastern Atlantic", 40.0, -15.0),
    MarineLocation("southern_indian_ocean", "Southern Indian Ocean", -20.0, 70.0),
    MarineLocation("southwest_indian_ocean", "Southwest Indian Ocean", -28.0, 45.0),
    MarineLocation("south_of_africa", "South of Africa", -35.0, 20.0),
    MarineLocation("south_atlantic", "South Atlantic", -25.0, 0.0),
    MarineLocation("south_atlantic_north", "Northern South Atlantic", -5.0, -15.0),
    MarineLocation("north_atlantic", "North Atlantic", 20.0, -25.0),
)

# Ordered sample IDs from Batch 4. Shared points are intentionally referenced
# by both corridors but occur only once in MARINE_SAMPLE_LOCATIONS.
SUEZ_CORRIDOR = (
    "east_china_sea",
    "south_china_sea",
    "singapore_east",
    "equatorial_indian_ocean",
    "arabian_sea",
    "gulf_of_aden",
    "red_sea_south",
    "red_sea_central",
    "suez_southern_approach",
    "eastern_mediterranean",
    "central_mediterranean",
    "western_mediterranean",
    "gibraltar_approach",
    "east_atlantic",
)

CAPE_CORRIDOR = (
    "east_china_sea",
    "south_china_sea",
    "singapore_east",
    "equatorial_indian_ocean",
    "southern_indian_ocean",
    "southwest_indian_ocean",
    "south_of_africa",
    "south_atlantic",
    "south_atlantic_north",
    "north_atlantic",
    "gibraltar_approach",
    "east_atlantic",
)


def validate_corridor_configuration() -> None:
    """Fail fast if sample IDs, coordinates, or route references are invalid."""
    ids = [location.location_id for location in MARINE_SAMPLE_LOCATIONS]
    if len(ids) != len(set(ids)):
        raise ValueError("Marine sample location IDs must be unique")

    by_id = {location.location_id: location for location in MARINE_SAMPLE_LOCATIONS}
    for location in MARINE_SAMPLE_LOCATIONS:
        if not location.name.strip():
            raise ValueError(f"{location.location_id} must have a name")
        if not -90 <= location.latitude <= 90:
            raise ValueError(f"{location.location_id} has an invalid latitude")
        if not -180 <= location.longitude <= 180:
            raise ValueError(f"{location.location_id} has an invalid longitude")

    for corridor_name, corridor in (
        ("Suez", SUEZ_CORRIDOR),
        ("Cape", CAPE_CORRIDOR),
    ):
        if not corridor:
            raise ValueError(f"{corridor_name} corridor cannot be empty")
        if len(corridor) != len(set(corridor)):
            raise ValueError(f"{corridor_name} corridor contains duplicate IDs")
        missing = set(corridor) - by_id.keys()
        if missing:
            raise ValueError(
                f"{corridor_name} corridor references unknown locations: {sorted(missing)}"
            )


validate_corridor_configuration()

LOCATION_BY_ID = {location.location_id: location for location in MARINE_SAMPLE_LOCATIONS}
