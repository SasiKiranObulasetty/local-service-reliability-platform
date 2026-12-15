"""Geolocation utilities: Haversine distance calculation and city/zone coordinate lookup."""

from __future__ import annotations

import json
import math
from functools import lru_cache

from backend.config import get_seed_data_path

EARTH_RADIUS_KM = 6371.0

DEFAULT_ZONES: list[dict[str, object]] = [
    {"city": "Austin", "zone": "Downtown", "latitude": 30.2672, "longitude": -97.7431},
    {"city": "Austin", "zone": "South Congress", "latitude": 30.2489, "longitude": -97.7501},
    {"city": "Austin", "zone": "East Riverside", "latitude": 30.2372, "longitude": -97.7215},
    {"city": "Austin", "zone": "North Tech Corridor", "latitude": 30.4015, "longitude": -97.7253},
    {"city": "Austin", "zone": "Westlake", "latitude": 30.2968, "longitude": -97.8077},
    {"city": "Austin", "zone": "Cedar Park", "latitude": 30.5052, "longitude": -97.8203},
    {"city": "Austin", "zone": "Round Rock", "latitude": 30.5083, "longitude": -97.6789},
]


@lru_cache(maxsize=1)
def load_zones() -> list[dict[str, object]]:
    path = get_seed_data_path()
    if path.exists():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            zones = payload.get("zones")
            if isinstance(zones, list) and zones:
                return zones
        except (OSError, json.JSONDecodeError):
            pass
    return list(DEFAULT_ZONES)


def resolve_coordinates(
    zone: str | None,
    latitude: float | None,
    longitude: float | None,
    fallback_lat: float = 30.2672,
    fallback_lon: float = -97.7431,
) -> tuple[float, float]:
    """Return explicit lat/lon if both provided, otherwise resolve from known zone or fallback."""
    if latitude is not None and longitude is not None:
        return round(float(latitude), 6), round(float(longitude), 6)

    if zone:
        norm = zone.strip().lower()
        for item in load_zones():
            if str(item["zone"]).strip().lower() == norm:
                return float(item["latitude"]), float(item["longitude"])

    return fallback_lat, fallback_lon


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 coordinate pairs."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return round(EARTH_RADIUS_KM * c, 2)
