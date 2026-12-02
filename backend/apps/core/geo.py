import math

EARTH_RADIUS_KM = 6371.0088
KM_PER_DEGREE_LATITUDE = 111.32
MIN_COSINE = 0.01


def haversine_km(lat1, lng1, lat2, lng2):
    phi1 = math.radians(float(lat1))
    phi2 = math.radians(float(lat2))
    delta_phi = math.radians(float(lat2) - float(lat1))
    delta_lambda = math.radians(float(lng2) - float(lng1))
    a = math.sin(delta_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def bounding_box(lat, lng, radius_km):
    lat = float(lat)
    lng = float(lng)
    lat_delta = radius_km / KM_PER_DEGREE_LATITUDE
    cosine = max(math.cos(math.radians(lat)), MIN_COSINE)
    lng_delta = radius_km / (KM_PER_DEGREE_LATITUDE * cosine)
    return (
        max(-90.0, lat - lat_delta),
        min(90.0, lat + lat_delta),
        max(-180.0, lng - lng_delta),
        min(180.0, lng + lng_delta),
    )
