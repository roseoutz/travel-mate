"""Travel-time estimation from curated seed matrices."""

from __future__ import annotations

from travel_mate.seed.schema import CityCode, TravelTimeSeed

_SAME_AREA_MINUTES = 8
_DEFAULT_AREA_MINUTES = 30


def estimate_area_travel_minutes(
    travel_times: TravelTimeSeed,
    *,
    city: CityCode,
    from_area: str,
    to_area: str,
) -> int:
    """Estimate travel minutes between two area tags in the same city."""

    if from_area == to_area:
        return _SAME_AREA_MINUTES

    city_matrix = travel_times.city_area_minutes.get(city, {})
    from_matrix = city_matrix.get(from_area, {})
    if to_area in from_matrix:
        return from_matrix[to_area]

    reverse_matrix = city_matrix.get(to_area, {})
    if from_area in reverse_matrix:
        return reverse_matrix[from_area]

    return _DEFAULT_AREA_MINUTES


def estimate_inter_city_minutes(
    travel_times: TravelTimeSeed,
    *,
    from_city: CityCode,
    to_city: CityCode,
) -> int:
    """Estimate travel minutes between two supported cities."""

    if from_city == to_city:
        return 0

    from_matrix = travel_times.inter_city_minutes.get(from_city, {})
    if to_city in from_matrix:
        return from_matrix[to_city]

    reverse_matrix = travel_times.inter_city_minutes.get(to_city, {})
    if from_city in reverse_matrix:
        return reverse_matrix[from_city]

    return 180

