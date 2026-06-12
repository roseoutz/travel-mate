"""Load curated Travel Mate seed data from package resources."""

from __future__ import annotations

import json
from importlib import resources
from typing import Any

from travel_mate.seed.schema import (
    CityCode,
    CityPlaceSeed,
    SUPPORTED_CITY_CODES,
    SeedCatalog,
    TravelTimeSeed,
)

_DATA_PACKAGE = "travel_mate.data"
_PLACES_PACKAGE = "travel_mate.data.places"


def load_city_seed(city_code: str) -> CityPlaceSeed:
    """Load and validate one supported city place seed."""

    _ensure_supported_city(city_code)
    payload = _read_json_resource(_PLACES_PACKAGE, f"{city_code}.json")
    return CityPlaceSeed.model_validate(payload)


def load_seed_catalog() -> SeedCatalog:
    """Load all MVP-supported city place seeds."""

    return SeedCatalog(
        cities={city_code: load_city_seed(city_code) for city_code in SUPPORTED_CITY_CODES}
    )


def load_travel_time_seed() -> TravelTimeSeed:
    """Load seed travel-time estimates."""

    payload = _read_json_resource(_DATA_PACKAGE, "travel_times.json")
    return TravelTimeSeed.model_validate(payload)


def _ensure_supported_city(city_code: str) -> CityCode:
    if city_code not in SUPPORTED_CITY_CODES:
        supported = ", ".join(SUPPORTED_CITY_CODES)
        raise ValueError(f"Unsupported city seed: {city_code}. Supported: {supported}")
    return city_code  # type: ignore[return-value]


def _read_json_resource(package: str, file_name: str) -> Any:
    resource = resources.files(package).joinpath(file_name)
    with resource.open("r", encoding="utf-8") as handle:
        return json.load(handle)
