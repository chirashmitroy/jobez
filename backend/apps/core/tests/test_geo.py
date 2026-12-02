import pytest

from apps.core.geo import bounding_box, haversine_km

NAVRANGPURA = (23.0365, 72.5611)
SATELLITE = (23.0300, 72.5170)
VADODARA = (22.3072, 73.1812)


def test_haversine_zero_distance():
    assert haversine_km(*NAVRANGPURA, *NAVRANGPURA) == 0


def test_haversine_short_city_distance():
    assert haversine_km(*NAVRANGPURA, *SATELLITE) == pytest.approx(4.56, abs=0.05)


def test_haversine_between_cities():
    assert haversine_km(*NAVRANGPURA, *VADODARA) == pytest.approx(103.4, abs=0.5)


def test_bounding_box_contains_points_within_radius():
    min_lat, max_lat, min_lng, max_lng = bounding_box(*NAVRANGPURA, 5)

    assert min_lat <= SATELLITE[0] <= max_lat
    assert min_lng <= SATELLITE[1] <= max_lng


def test_bounding_box_excludes_far_points():
    min_lat, max_lat, min_lng, max_lng = bounding_box(*NAVRANGPURA, 50)

    assert not (min_lat <= VADODARA[0] <= max_lat and min_lng <= VADODARA[1] <= max_lng)


def test_bounding_box_edges_are_radius_away():
    min_lat, max_lat, min_lng, max_lng = bounding_box(*NAVRANGPURA, 10)

    assert haversine_km(NAVRANGPURA[0], NAVRANGPURA[1], max_lat, NAVRANGPURA[1]) == pytest.approx(
        10, rel=0.01
    )
    assert haversine_km(NAVRANGPURA[0], NAVRANGPURA[1], NAVRANGPURA[0], max_lng) == pytest.approx(
        10, rel=0.01
    )
